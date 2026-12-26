"""Reusable Commerce service layer used by BOTH FastAPI REST API and MCP Server."""

from datetime import timedelta
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.models import (
    Cart,
    CartItem,
    Dish,
    Order,
    OrderConfirmation,
    OrderItem,
    OrderStatusHistory,
    Restaurant,
    User,
    utcnow,
)
from app.security import generate_confirmation_id, generate_order_id
from app.services.eta import calculate_eta
from app.services.safety import (
    compute_cart_hash,
    evaluate_dish_safety,
    normalize_allergens,
    normalize_diet,
    sanitize_restaurant_description,
)
from app.services.simulator import CANCELLABLE_STATUSES, STATUS_NOTES, advance_order_status


class CommerceError(Exception):
    """Domain error with HTTP status code and machine-readable code."""

    def __init__(self, message: str, status_code: int = 400, code: str = "commerce_error"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


DELIVERY_FEE_INR = 39.0
TAX_RATE = 0.05  # 5% GST


def _ensure_utc(dt):
    if dt is not None and dt.tzinfo is None:
        from datetime import timezone
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _get_or_create_cart(db: Session, user: User) -> Cart:
    cart = (
        db.execute(
            select(Cart)
            .where(Cart.user_id == user.id)
            .options(joinedload(Cart.items).joinedload(CartItem.dish), joinedload(Cart.restaurant))
        )
        .unique()
        .scalar_one_or_none()
    )
    if cart is None:
        cart = Cart(user_id=user.id, version=1)
        db.add(cart)
        db.commit()
        db.refresh(cart)
    return cart


def _invalidate_open_confirmations(db: Session, user_id: int) -> None:
    confs = db.execute(
        select(OrderConfirmation).where(
            OrderConfirmation.user_id == user_id,
            OrderConfirmation.used_at.is_(None),
            OrderConfirmation.invalidated.is_(False),
        )
    ).scalars().all()
    for c in confs:
        c.invalidated = True


def _serialize_restaurant(
    r: Restaurant,
    user: User,
    matching_dish_count: Optional[int] = None,
    avg_prep: int = 18,
) -> dict:
    sanitized, flagged = sanitize_restaurant_description(r.description)
    distance_km, eta = calculate_eta(
        prep_minutes=avg_prep,
        rest_lat=r.lat,
        rest_lng=r.lng,
        user_city=user.city,
        user_lat=user.lat,
        user_lng=user.lng,
    )
    return {
        "id": r.id,
        "name": r.name,
        "city": r.city,
        "cuisine": r.cuisine,
        "description": sanitized,
        "description_sanitized": sanitized,
        "has_untrusted_text": flagged,
        "lat": r.lat,
        "lng": r.lng,
        "rating": r.rating,
        "open_hours": r.open_hours,
        "is_open": r.is_open,
        "price_band": r.price_band,
        "distance_km": distance_km,
        "eta_minutes": eta,
        "matching_dish_count": matching_dish_count,
    }


def search_restaurants(
    db: Session,
    user: User,
    query: Optional[str] = None,
    cuisine: Optional[str] = None,
    diet: Optional[str] = None,
    city: Optional[str] = None,
    price_band: Optional[int] = None,
    max_price: Optional[float] = None,
    min_rating: Optional[float] = None,
    max_eta: Optional[int] = None,
    only_open: bool = False,
    limit: int = 15,
) -> list[dict]:
    stmt = select(Restaurant)
    target_city = (city or "").strip() or (user.city or "").strip()
    if target_city and target_city.lower() not in ("all", "any", "*"):
        stmt = stmt.where(func.lower(Restaurant.city) == target_city.lower())
    if cuisine and cuisine.strip().lower() not in ("all", "any"):
        stmt = stmt.where(func.lower(Restaurant.cuisine).contains(cuisine.strip().lower()))
    if price_band is not None:
        stmt = stmt.where(Restaurant.price_band <= int(price_band))
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= float(min_rating))
    if only_open:
        stmt = stmt.where(Restaurant.is_open.is_(True))

    restaurants = db.execute(stmt.order_by(Restaurant.rating.desc())).scalars().all()
    if query and query.strip():
        q = query.strip().lower()
        # Match against restaurant name/cuisine/city OR dish names inside restaurant
        dish_rest_ids = set(
            db.execute(
                select(Dish.restaurant_id).where(func.lower(Dish.name).contains(q)).distinct()
            ).scalars().all()
        )
        restaurants = [
            r for r in restaurants
            if q in r.name.lower() or q in r.cuisine.lower() or r.id in dish_rest_ids
        ]

    effective_diet = normalize_diet(diet) if diet else normalize_diet(user.diet)
    results: list[dict] = []
    for r in restaurants:
        dishes = db.execute(select(Dish).where(Dish.restaurant_id == r.id)).scalars().all()
        avg_prep = int(round(sum(d.prep_minutes for d in dishes) / len(dishes))) if dishes else 18

        safe_dishes = []
        for d in dishes:
            ok_diet = True
            if effective_diet == "jain":
                ok_diet = d.jain_friendly and d.veg_type == "veg"
            elif effective_diet == "veg":
                ok_diet = d.veg_type == "veg"
            elif effective_diet == "egg":
                ok_diet = d.veg_type in ("veg", "egg")
            if not ok_diet:
                continue
            if user.allergens:
                d_all = set(normalize_allergens(d.allergens))
                if d_all.intersection(normalize_allergens(user.allergens)):
                    continue
            if max_price is not None and d.price > max_price:
                continue
            safe_dishes.append(d)

        if max_price is not None and not safe_dishes:
            continue

        serialized = _serialize_restaurant(
            r, user, matching_dish_count=len(safe_dishes), avg_prep=avg_prep
        )
        if max_eta is not None and serialized["eta_minutes"] > max_eta:
            continue
        results.append(serialized)

    # Sort open first, then rating desc, then ETA asc
    results.sort(key=lambda x: (not x["is_open"], -x["rating"], x["eta_minutes"] or 999))
    return results[: max(1, min(limit, 50))]


def get_menu(
    db: Session,
    user: User,
    restaurant_id: str,
    query: Optional[str] = None,
    safe_only: bool = False,
    max_price: Optional[float] = None,
    max_spice: Optional[int] = None,
) -> dict:
    r = db.get(Restaurant, restaurant_id)
    if not r:
        raise CommerceError(f"Restaurant '{restaurant_id}' not found.", status_code=404, code="restaurant_not_found")

    dishes = db.execute(
        select(Dish).where(Dish.restaurant_id == restaurant_id).order_by(Dish.rating.desc(), Dish.price.asc())
    ).scalars().all()
    avg_prep = int(round(sum(d.prep_minutes for d in dishes) / len(dishes))) if dishes else 18

    q_lower = query.strip().lower() if query else None
    dish_list = []
    for d in dishes:
        if q_lower and q_lower not in d.name.lower():
            continue
        if max_price is not None and d.price > max_price:
            continue
        if max_spice is not None and d.spice_level > max_spice:
            continue
        safe, reasons = evaluate_dish_safety(d, user)
        if safe_only and not safe:
            continue
        _, eta = calculate_eta(
            prep_minutes=d.prep_minutes,
            rest_lat=r.lat,
            rest_lng=r.lng,
            user_city=user.city,
            user_lat=user.lat,
            user_lng=user.lng,
        )
        dish_list.append(
            {
                "id": d.id,
                "restaurant_id": d.restaurant_id,
                "name": d.name,
                "veg_type": d.veg_type,
                "jain_friendly": d.jain_friendly,
                "spice_level": d.spice_level,
                "allergens": d.allergens or [],
                "price": d.price,
                "prep_minutes": d.prep_minutes,
                "rating": d.rating,
                "safe_for_user": safe,
                "safety_reasons": reasons,
                "eta_minutes": eta,
            }
        )

    return {
        "restaurant": _serialize_restaurant(r, user, matching_dish_count=len(dish_list), avg_prep=avg_prep),
        "dishes": dish_list,
    }


def _build_cart_response(cart: Cart, user: User) -> dict:
    settings = get_settings()
    if not cart.items:
        return {
            "restaurant_id": None,
            "restaurant_name": None,
            "restaurant_is_open": None,
            "items": [],
            "item_count": 0,
            "subtotal": 0.0,
            "delivery_fee": 0.0,
            "tax": 0.0,
            "total_amount": 0.0,
            "eta_minutes": None,
            "cart_version": cart.version,
            "requires_high_value_confirm": False,
        }

    rest = cart.restaurant
    items_out = []
    subtotal = 0.0
    item_count = 0
    max_prep = 0
    for item in cart.items:
        d = item.dish
        line_total = round(d.price * item.quantity, 2)
        subtotal += line_total
        item_count += item.quantity
        max_prep = max(max_prep, d.prep_minutes)
        items_out.append(
            {
                "dish_id": d.id,
                "dish_name": d.name,
                "restaurant_id": d.restaurant_id,
                "veg_type": d.veg_type,
                "jain_friendly": d.jain_friendly,
                "spice_level": d.spice_level,
                "allergens": d.allergens or [],
                "unit_price": d.price,
                "quantity": item.quantity,
                "line_total": line_total,
                "prep_minutes": d.prep_minutes,
            }
        )

    subtotal = round(subtotal, 2)
    delivery_fee = DELIVERY_FEE_INR
    tax = round(subtotal * TAX_RATE, 2)
    total_amount = round(subtotal + delivery_fee + tax, 2)

    eta = None
    if rest:
        _, eta = calculate_eta(
            prep_minutes=max_prep,
            rest_lat=rest.lat,
            rest_lng=rest.lng,
            user_city=user.city,
            user_lat=user.lat,
            user_lng=user.lng,
        )

    return {
        "restaurant_id": rest.id if rest else cart.restaurant_id,
        "restaurant_name": rest.name if rest else None,
        "restaurant_is_open": rest.is_open if rest else None,
        "items": items_out,
        "item_count": item_count,
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "tax": tax,
        "total_amount": total_amount,
        "eta_minutes": eta,
        "cart_version": cart.version,
        "requires_high_value_confirm": total_amount > settings.high_value_threshold_inr,
    }


def view_cart(db: Session, user: User) -> dict:
    cart = _get_or_create_cart(db, user)
    return _build_cart_response(cart, user)


def add_to_cart(db: Session, user: User, dish_id: str, quantity: int = 1) -> dict:
    if quantity < 1 or quantity > 50:
        raise CommerceError("Quantity must be between 1 and 50.", status_code=400, code="invalid_quantity")

    dish = db.execute(
        select(Dish).where(Dish.id == dish_id).options(joinedload(Dish.restaurant))
    ).scalar_one_or_none()
    if not dish:
        raise CommerceError(f"Dish '{dish_id}' not found.", status_code=404, code="dish_not_found")

    restaurant = dish.restaurant
    if not restaurant or not restaurant.is_open:
        raise CommerceError(
            f"Restaurant '{restaurant.name if restaurant else dish.restaurant_id}' is currently closed and cannot accept orders.",
            status_code=400,
            code="restaurant_closed",
        )

    # M5: Strict backend diet + allergen enforcement
    safe, reasons = evaluate_dish_safety(dish, user)
    if not safe:
        raise CommerceError(
            "Safety restriction violation: " + " ".join(reasons),
            status_code=400,
            code="safety_violation",
        )

    cart = _get_or_create_cart(db, user)

    # Single-restaurant cart rule: switch clears old restaurant cart
    if cart.restaurant_id and cart.restaurant_id != dish.restaurant_id and cart.items:
        cart.items.clear()
        db.flush()

    cart.restaurant_id = dish.restaurant_id
    existing = next((i for i in cart.items if i.dish_id == dish_id), None)
    if existing:
        existing.quantity = min(50, existing.quantity + quantity)
    else:
        db.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=quantity))

    # Invalidate any active confirmations on cart modification
    cart.version += 1
    cart.updated_at = utcnow()
    _invalidate_open_confirmations(db, user.id)
    db.commit()

    cart = _get_or_create_cart(db, user)
    return _build_cart_response(cart, user)


def update_cart_item(db: Session, user: User, dish_id: str, quantity: int) -> dict:
    cart = _get_or_create_cart(db, user)
    existing = next((i for i in cart.items if i.dish_id == dish_id), None)
    if not existing:
        raise CommerceError(f"Dish '{dish_id}' is not in your cart.", status_code=404, code="item_not_in_cart")

    if quantity <= 0:
        db.delete(existing)
    else:
        if quantity > 50:
            raise CommerceError("Quantity cannot exceed 50.", status_code=400, code="invalid_quantity")
        existing.quantity = quantity

    db.flush()
    remaining = db.execute(select(CartItem).where(CartItem.cart_id == cart.id)).scalars().all()
    if not remaining:
        cart.restaurant_id = None

    cart.version += 1
    cart.updated_at = utcnow()
    _invalidate_open_confirmations(db, user.id)
    db.commit()

    cart = _get_or_create_cart(db, user)
    return _build_cart_response(cart, user)


def remove_cart_item(db: Session, user: User, dish_id: str) -> dict:
    return update_cart_item(db, user, dish_id, 0)


def clear_cart(db: Session, user: User) -> dict:
    cart = _get_or_create_cart(db, user)
    for item in list(cart.items):
        db.delete(item)
    cart.restaurant_id = None
    cart.version += 1
    cart.updated_at = utcnow()
    _invalidate_open_confirmations(db, user.id)
    db.commit()
    cart = _get_or_create_cart(db, user)
    return _build_cart_response(cart, user)


def _validate_cart_for_checkout(cart: Cart, user: User) -> list[str]:
    if not cart.items:
        raise CommerceError("Your cart is empty. Add at least one dish first.", status_code=400, code="empty_cart")
    if not cart.restaurant or not cart.restaurant.is_open:
        raise CommerceError(
            f"Restaurant '{cart.restaurant.name if cart.restaurant else ''}' is closed and cannot accept orders.",
            status_code=400,
            code="restaurant_closed",
        )
    warnings: list[str] = []
    # Re-validate EVERY dish against user diet & allergens
    for item in cart.items:
        safe, reasons = evaluate_dish_safety(item.dish, user)
        if not safe:
            raise CommerceError(
                "Order blocked by safety check: " + " ".join(reasons),
                status_code=400,
                code="safety_violation",
            )
    return warnings


def preview_order(db: Session, user: User) -> dict:
    settings = get_settings()
    cart = _get_or_create_cart(db, user)
    warnings = _validate_cart_for_checkout(cart, user)
    summary = _build_cart_response(cart, user)

    if summary["requires_high_value_confirm"]:
        warnings.append(
            f"High-value order: total ₹{summary['total_amount']:.2f} exceeds ₹{settings.high_value_threshold_inr:.0f}. "
            "Additional explicit confirmation is required."
        )
    if user.budget and summary["total_amount"] > user.budget:
        warnings.append(
            f"Note: order total ₹{summary['total_amount']:.2f} is above your profile budget of ₹{user.budget:.0f}."
        )

    # Invalidate older unconsumed confirmations so only the latest preview is valid
    _invalidate_open_confirmations(db, user.id)

    conf_id = generate_confirmation_id()
    expires_at = utcnow() + timedelta(seconds=settings.confirmation_ttl_seconds)
    conf = OrderConfirmation(
        id=conf_id,
        user_id=user.id,
        cart_version=cart.version,
        cart_hash=compute_cart_hash(cart),
        total_amount=summary["total_amount"],
        requires_high_value_confirm=summary["requires_high_value_confirm"],
        expires_at=expires_at,
        invalidated=False,
    )
    db.add(conf)
    db.commit()

    return {
        "confirmation_id": conf_id,
        "expires_at": expires_at.isoformat(),
        "cart_version": cart.version,
        "restaurant_id": summary["restaurant_id"],
        "restaurant_name": summary["restaurant_name"],
        "delivery_address": user.address,
        "items": summary["items"],
        "subtotal": summary["subtotal"],
        "delivery_fee": summary["delivery_fee"],
        "tax": summary["tax"],
        "total_amount": summary["total_amount"],
        "eta_minutes": summary["eta_minutes"],
        "requires_high_value_confirm": summary["requires_high_value_confirm"],
        "high_value_threshold": settings.high_value_threshold_inr,
        "warnings": warnings,
    }


def _serialize_order(order: Order) -> dict:
    return {
        "id": order.id,
        "user_id": order.user_id,
        "restaurant_id": order.restaurant_id,
        "restaurant_name": order.restaurant.name if order.restaurant else order.restaurant_id,
        "status": order.status,
        "delivery_address": order.delivery_address,
        "subtotal": order.subtotal,
        "delivery_fee": order.delivery_fee,
        "tax": order.tax,
        "total_amount": order.total_amount,
        "eta_minutes": order.eta_minutes,
        "created_at": order.created_at,
        "updated_at": order.updated_at,
        "items": [
            {
                "dish_id": i.dish_id,
                "dish_name": i.dish_name,
                "unit_price": i.unit_price,
                "quantity": i.quantity,
                "line_total": i.line_total,
            }
            for i in order.items
        ],
        "history": [
            {
                "status": h.status,
                "note": h.note,
                "created_at": h.created_at,
            }
            for h in order.history
        ],
    }


def place_order(
    db: Session,
    user: User,
    confirmation_id: str,
    high_value_confirmed: bool = False,
    delivery_address: Optional[str] = None,
) -> dict:
    if not confirmation_id or len(confirmation_id.strip()) < 10:
        raise CommerceError(
            "Valid confirmation_id from preview_order is required before placing an order.",
            status_code=400,
            code="missing_confirmation",
        )

    conf = db.get(OrderConfirmation, confirmation_id.strip())
    if not conf:
        raise CommerceError("Invalid confirmation_id.", status_code=400, code="invalid_confirmation")
    if conf.user_id != user.id:
        raise CommerceError("Confirmation ID does not belong to this user.", status_code=403, code="forbidden_confirmation")
    if conf.used_at is not None:
        raise CommerceError("Confirmation ID has already been used.", status_code=400, code="confirmation_reused")
    if conf.invalidated:
        raise CommerceError(
            "Confirmation ID was invalidated because your cart changed. Please preview your order again.",
            status_code=400,
            code="confirmation_invalidated",
        )
    if utcnow() > _ensure_utc(conf.expires_at):
        raise CommerceError(
            "Confirmation ID has expired. Please preview your order again.",
            status_code=400,
            code="confirmation_expired",
        )

    cart = _get_or_create_cart(db, user)
    _validate_cart_for_checkout(cart, user)

    current_hash = compute_cart_hash(cart)
    if conf.cart_version != cart.version or conf.cart_hash != current_hash:
        conf.invalidated = True
        db.commit()
        raise CommerceError(
            "Cart was modified after preview. Please run preview_order again.",
            status_code=400,
            code="cart_modified",
        )

    if conf.requires_high_value_confirm and not high_value_confirmed:
        raise CommerceError(
            f"Order total ₹{conf.total_amount:.2f} exceeds ₹{get_settings().high_value_threshold_inr:.0f}. "
            "Set high_value_confirmed=true after obtaining explicit second confirmation from the user.",
            status_code=400,
            code="high_value_confirmation_required",
        )

    summary = _build_cart_response(cart, user)
    # Mark confirmation consumed (single-use)
    conf.used_at = utcnow()

    order_id = generate_order_id()
    final_address = (delivery_address or user.address or "Default Address").strip()
    order = Order(
        id=order_id,
        user_id=user.id,
        restaurant_id=summary["restaurant_id"],
        status="PLACED",
        delivery_address=final_address,
        subtotal=summary["subtotal"],
        delivery_fee=summary["delivery_fee"],
        tax=summary["tax"],
        total_amount=summary["total_amount"],
        eta_minutes=summary["eta_minutes"] or 25,
        confirmation_id=conf.id,
    )
    db.add(order)
    db.flush()

    for item in summary["items"]:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=item["dish_id"],
                dish_name=item["dish_name"],
                unit_price=item["unit_price"],
                quantity=item["quantity"],
                line_total=item["line_total"],
            )
        )

    db.add(
        OrderStatusHistory(
            order_id=order.id,
            status="PLACED",
            note=STATUS_NOTES["PLACED"],
        )
    )

    # Clear cart after placing order
    for ci in list(cart.items):
        db.delete(ci)
    cart.restaurant_id = None
    cart.version += 1
    cart.updated_at = utcnow()

    db.commit()

    loaded = (
        db.execute(
            select(Order)
            .where(Order.id == order.id)
            .options(joinedload(Order.items), joinedload(Order.history), joinedload(Order.restaurant))
        )
        .unique()
        .scalar_one()
    )
    return _serialize_order(loaded)


def list_orders(db: Session, user: User) -> list[dict]:
    orders = (
        db.execute(
            select(Order)
            .where(Order.user_id == user.id)
            .options(joinedload(Order.items), joinedload(Order.history), joinedload(Order.restaurant))
            .order_by(Order.created_at.desc())
        )
        .unique()
        .scalars()
        .all()
    )
    return [_serialize_order(o) for o in orders]


def _get_user_order(db: Session, user: User, order_id: str) -> Order:
    order = (
        db.execute(
            select(Order)
            .where(Order.id == order_id)
            .options(joinedload(Order.items), joinedload(Order.history), joinedload(Order.restaurant))
        )
        .unique()
        .scalar_one_or_none()
    )
    if not order:
        raise CommerceError(f"Order '{order_id}' not found.", status_code=404, code="order_not_found")
    if order.user_id != user.id:
        raise CommerceError("You do not have access to this order.", status_code=403, code="forbidden_order")
    return order


def track_order(db: Session, user: User, order_id: str) -> dict:
    order = _get_user_order(db, user, order_id)
    return _serialize_order(order)


def cancel_order(db: Session, user: User, order_id: str) -> dict:
    order = _get_user_order(db, user, order_id)
    if order.status not in CANCELLABLE_STATUSES:
        raise CommerceError(
            f"Order '{order_id}' cannot be cancelled because it is already {order.status}.",
            status_code=400,
            code="cannot_cancel",
        )
    order.status = "CANCELLED"
    order.updated_at = utcnow()
    db.add(
        OrderStatusHistory(
            order_id=order.id,
            status="CANCELLED",
            note=STATUS_NOTES["CANCELLED"],
        )
    )
    db.commit()
    order = _get_user_order(db, user, order_id)
    return _serialize_order(order)


def advance_order(db: Session, user: User, order_id: str) -> dict:
    order = _get_user_order(db, user, order_id)
    if order.status == "CANCELLED":
        raise CommerceError("Cannot advance a cancelled order.", status_code=400, code="order_cancelled")
    order, _ = advance_order_status(db, order)
    order = _get_user_order(db, user, order_id)
    return _serialize_order(order)
