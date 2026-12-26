"""Commerce REST endpoints (restaurants, menus, cart, orders, simulator) (M2)."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas import (
    AddToCartRequest,
    CartResponse,
    MenuResponse,
    OrderOut,
    OrderPreviewResponse,
    PlaceOrderRequest,
    RestaurantOut,
    UpdateCartItemRequest,
)
from app.security import get_current_user
from app.services import commerce
from app.services.commerce import CommerceError

router = APIRouter(prefix="/api", tags=["commerce"])


def _handle_error(exc: CommerceError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail={"message": exc.message, "code": exc.code})


@router.get("/restaurants", response_model=list[RestaurantOut])
def list_restaurants(
    query: Optional[str] = Query(default=None),
    cuisine: Optional[str] = Query(default=None),
    diet: Optional[str] = Query(default=None),
    city: Optional[str] = Query(default=None),
    price_band: Optional[int] = Query(default=None, ge=1, le=4),
    max_price: Optional[float] = Query(default=None, gt=0),
    min_rating: Optional[float] = Query(default=None, ge=0, le=5),
    max_eta: Optional[int] = Query(default=None, gt=0),
    only_open: bool = Query(default=False),
    limit: int = Query(default=20, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return commerce.search_restaurants(
        db=db,
        user=current_user,
        query=query,
        cuisine=cuisine,
        diet=diet,
        city=city,
        price_band=price_band,
        max_price=max_price,
        min_rating=min_rating,
        max_eta=max_eta,
        only_open=only_open,
        limit=limit,
    )


@router.get("/restaurants/{restaurant_id}/menu", response_model=MenuResponse)
def get_restaurant_menu(
    restaurant_id: str,
    query: Optional[str] = Query(default=None),
    safe_only: bool = Query(default=False),
    max_price: Optional[float] = Query(default=None, gt=0),
    max_spice: Optional[int] = Query(default=None, ge=0, le=5),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return commerce.get_menu(
            db=db,
            user=current_user,
            restaurant_id=restaurant_id,
            query=query,
            safe_only=safe_only,
            max_price=max_price,
            max_spice=max_spice,
        )
    except CommerceError as exc:
        raise _handle_error(exc) from exc


@router.get("/cart", response_model=CartResponse)
def get_cart(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return commerce.view_cart(db, current_user)


@router.post("/cart/items", response_model=CartResponse)
def add_item_to_cart(
    payload: AddToCartRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return commerce.add_to_cart(db, current_user, payload.dish_id, payload.quantity)
    except CommerceError as exc:
        raise _handle_error(exc) from exc


@router.put("/cart/items/{dish_id}", response_model=CartResponse)
def update_item_in_cart(
    dish_id: str,
    payload: UpdateCartItemRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return commerce.update_cart_item(db, current_user, dish_id, payload.quantity)
    except CommerceError as exc:
        raise _handle_error(exc) from exc


@router.delete("/cart/items/{dish_id}", response_model=CartResponse)
def delete_item_from_cart(
    dish_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return commerce.remove_cart_item(db, current_user, dish_id)
    except CommerceError as exc:
        raise _handle_error(exc) from exc


@router.delete("/cart", response_model=CartResponse)
def clear_user_cart(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return commerce.clear_cart(db, current_user)


@router.post("/orders/preview", response_model=OrderPreviewResponse)
def preview_user_order(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return commerce.preview_order(db, current_user)
    except CommerceError as exc:
        raise _handle_error(exc) from exc


@router.post("/orders", response_model=OrderOut, status_code=201)
def place_user_order(
    payload: PlaceOrderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return commerce.place_order(
            db=db,
            user=current_user,
            confirmation_id=payload.confirmation_id,
            high_value_confirmed=payload.high_value_confirmed,
            delivery_address=payload.delivery_address,
        )
    except CommerceError as exc:
        raise _handle_error(exc) from exc


@router.get("/orders", response_model=list[OrderOut])
def list_user_orders(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return commerce.list_orders(db, current_user)


@router.get("/orders/{order_id}", response_model=OrderOut)
def get_order(order_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return commerce.track_order(db, current_user, order_id)
    except CommerceError as exc:
        raise _handle_error(exc) from exc


@router.post("/orders/{order_id}/cancel", response_model=OrderOut)
def cancel_user_order(order_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return commerce.cancel_order(db, current_user, order_id)
    except CommerceError as exc:
        raise _handle_error(exc) from exc


@router.post("/orders/{order_id}/advance", response_model=OrderOut)
def advance_user_order(order_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return commerce.advance_order(db, current_user, order_id)
    except CommerceError as exc:
        raise _handle_error(exc) from exc
