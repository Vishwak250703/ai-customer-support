"""
Order lookup.

An order is only shown if the order number AND the email address match (or, on WhatsApp, the
sender's phone number, which Meta has verified). v1 showed any order to anyone who typed ORD-1001.

For a real client, replace the database queries here with calls to Shopify, WooCommerce or an ERP.
Nothing else needs to change.
"""
from __future__ import annotations

import hmac
from datetime import date, datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models.db_models import Order
from app.shop import get_shop


def _digits(phone: str) -> str:
    return "".join(c for c in phone or "" if c.isdigit()).lstrip("0")


class OrderService:
    def get(self, db: Session, order_number: str) -> dict | None:
        """No identity check: only for admins and for orders that are already verified."""
        order = db.query(Order).filter_by(order_number=order_number.upper()).first()
        return self.serialize(order) if order else None

    def find_verified(self, db: Session, order_number: str, email: str) -> dict | None:
        order = db.query(Order).filter_by(order_number=order_number.upper()).first()
        expected = (order.customer_email if order else "").lower().encode()
        if order and expected and hmac.compare_digest(expected, email.strip().lower().encode()):
            return self.serialize(order)
        return None

    def find_by_verified_phone(self, db: Session, phone: str, order_number: str | None = None) -> dict | None:
        """The given order, or the customer's latest one. The full number must match."""
        wanted = _digits(phone)
        if len(wanted) < 8:
            return None
        query = db.query(Order).filter(Order.customer_phone != "")
        if order_number:
            query = query.filter_by(order_number=order_number)
        for order in query.order_by(Order.created_at.desc()):
            if _digits(order.customer_phone) == wanted:
                return self.serialize(order)
        return None

    @staticmethod
    def serialize(o: Order) -> dict:
        return {
            "order_number": o.order_number, "status": o.status, "customer_name": o.customer_name,
            "customer_email": o.customer_email, "items": o.items or [], "total_amount": o.total_amount,
            "currency": o.currency, "tracking_number": o.tracking_number or "", "carrier": o.carrier or "",
            "estimated_delivery": o.estimated_delivery or "",
            "placed_on": o.created_at.strftime("%Y-%m-%d") if o.created_at else "", "notes": o.notes or "",
        }

    def seed_demo_orders(self, db: Session, orders: list) -> int:
        """Dates are relative to today, so the demo never looks outdated. Real orders stay untouched."""
        now, today = datetime.now(timezone.utc), get_shop().hours.now().date()
        for item in orders:
            data = dict(item)
            placed, eta = data.pop("placed_days_ago"), data.pop("eta_days")
            order = db.query(Order).filter_by(order_number=data["order_number"]).first()
            if order and not order.is_sample:
                continue
            if not order:
                order = Order(order_number=data["order_number"], is_sample=True)
                db.add(order)
            for key, value in data.items():
                setattr(order, key, value)
            order.created_at = now - timedelta(days=placed, hours=2)
            order.estimated_delivery = ""
            if eta is not None:
                delivery = _workday(today + timedelta(days=eta), eta)
                order.estimated_delivery = delivery.isoformat()
                # Moved back over Easter, a parcel must not arrive before it was ordered
                order.created_at = min(order.created_at, now + timedelta(days=(delivery - today).days - 1))
        db.commit()
        return len(orders)


def _workday(day: date, direction: int) -> date:
    """The nearest day with parcel delivery: no weekends, no public holidays."""
    hours = get_shop().hours
    step = timedelta(days=1 if direction >= 0 else -1)
    while day.weekday() >= 5 or hours.is_holiday(day):
        day += step
    return day


order_service = OrderService()
