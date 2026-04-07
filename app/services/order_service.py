"""
Order lookup service — used by Claude tool calling.
Provides get_order_status() which Claude can call when customers ask about orders.
"""
from __future__ import annotations
from sqlalchemy.orm import Session
from app.models.db_models import Order
from app.utils.logger import get_logger

log = get_logger(__name__)


class OrderService:

    def get_by_order_number(self, db: Session, order_number: str) -> dict | None:
        order = db.query(Order).filter_by(order_number=order_number.upper()).first()
        if not order:
            return None
        return self._serialize(order)

    def get_by_email(self, db: Session, email: str) -> list[dict]:
        orders = db.query(Order).filter_by(customer_email=email.lower()).all()
        return [self._serialize(o) for o in orders]

    def get_by_phone(self, db: Session, phone: str) -> list[dict]:
        # Normalize phone — strip spaces/dashes
        clean = "".join(c for c in phone if c.isdigit() or c == "+")
        orders = db.query(Order).filter(Order.customer_phone.contains(clean[-7:])).all()
        return [self._serialize(o) for o in orders]

    @staticmethod
    def _serialize(o: Order) -> dict:
        return {
            "order_number": o.order_number,
            "status": o.status,
            "customer_name": o.customer_name,
            "items": o.items or [],
            "total_amount": o.total_amount,
            "currency": o.currency,
            "tracking_number": o.tracking_number or "Not available",
            "carrier": o.carrier or "Not available",
            "estimated_delivery": o.estimated_delivery or "Not available",
            "placed_on": o.created_at.strftime("%Y-%m-%d") if o.created_at else "",
            "notes": o.notes or "",
        }

    def seed_demo_orders(self, db: Session) -> None:
        """Seed demo orders if none exist."""
        if db.query(Order).count() > 0:
            return
        from datetime import datetime, timezone, timedelta
        now = datetime.now(timezone.utc)
        demo = [
            Order(
                order_number="ORD-1001",
                customer_email="john@example.com",
                customer_phone="+1234567890",
                customer_name="John Smith",
                status="shipped",
                items=[
                    {"name": "Wireless Headphones", "qty": 1, "price": 79.99},
                    {"name": "Phone Case", "qty": 2, "price": 12.99},
                ],
                total_amount=105.97,
                currency="USD",
                tracking_number="1Z999AA10123456784",
                carrier="UPS",
                estimated_delivery=(now + timedelta(days=2)).strftime("%Y-%m-%d"),
                created_at=now - timedelta(days=3),
            ),
            Order(
                order_number="ORD-1002",
                customer_email="jane@example.com",
                customer_phone="+9876543210",
                customer_name="Jane Doe",
                status="delivered",
                items=[{"name": "Laptop Stand", "qty": 1, "price": 49.99}],
                total_amount=49.99,
                currency="USD",
                tracking_number="9400111899223397099690",
                carrier="USPS",
                estimated_delivery=(now - timedelta(days=1)).strftime("%Y-%m-%d"),
                created_at=now - timedelta(days=7),
            ),
            Order(
                order_number="ORD-1003",
                customer_email="alice@example.com",
                customer_phone="+1122334455",
                customer_name="Alice Johnson",
                status="processing",
                items=[
                    {"name": "Mechanical Keyboard", "qty": 1, "price": 129.99},
                    {"name": "Mouse Pad XL", "qty": 1, "price": 24.99},
                ],
                total_amount=154.98,
                currency="USD",
                tracking_number="",
                carrier="",
                estimated_delivery=(now + timedelta(days=5)).strftime("%Y-%m-%d"),
                created_at=now - timedelta(hours=6),
            ),
            Order(
                order_number="ORD-1004",
                customer_email="bob@example.com",
                customer_phone="+5544332211",
                customer_name="Bob Wilson",
                status="cancelled",
                items=[{"name": "USB Hub", "qty": 1, "price": 39.99}],
                total_amount=39.99,
                currency="USD",
                notes="Cancelled by customer request",
                created_at=now - timedelta(days=2),
            ),
        ]
        db.add_all(demo)
        db.commit()
        log.info("Seeded %d demo orders", len(demo))


order_service = OrderService()
