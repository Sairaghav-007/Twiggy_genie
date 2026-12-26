"""Order lifecycle status simulator.

Lifecycle: PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED
(Cancellable only while PLACED or ACCEPTED.)
"""

from sqlalchemy.orm import Session

from app.models import Order, OrderStatusHistory, utcnow

ORDER_LIFECYCLE = [
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
]

CANCELLABLE_STATUSES = {"PLACED", "ACCEPTED"}

STATUS_NOTES = {
    "PLACED": "Order placed and waiting for restaurant confirmation.",
    "ACCEPTED": "Restaurant accepted your order.",
    "PREPARING": "Kitchen is freshly preparing your dishes.",
    "OUT_FOR_DELIVERY": "Delivery partner has picked up your order and is on the way.",
    "DELIVERED": "Order delivered. Enjoy your meal!",
    "CANCELLED": "Order cancelled by customer.",
}


def next_status(current: str) -> str | None:
    if current not in ORDER_LIFECYCLE:
        return None
    idx = ORDER_LIFECYCLE.index(current)
    if idx + 1 >= len(ORDER_LIFECYCLE):
        return None
    return ORDER_LIFECYCLE[idx + 1]


def advance_order_status(db: Session, order: Order) -> tuple[Order, bool]:
    """Advance an order one step forward in its lifecycle. Returns (order, changed)."""
    nxt = next_status(order.status)
    if nxt is None:
        return order, False
    order.status = nxt
    order.updated_at = utcnow()
    db.add(
        OrderStatusHistory(
            order_id=order.id,
            status=nxt,
            note=STATUS_NOTES.get(nxt, f"Status updated to {nxt}"),
        )
    )
    db.commit()
    db.refresh(order)
    return order, True
