"""
Orders API — admin can view, create, update orders.
Claude tool calling uses order_service directly (not this API).
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import Optional
from pydantic import BaseModel

from app.database import get_db
from app.models.db_models import Order
from app.services.order_service import order_service
from app.api.auth import get_current_user, require_admin
from app.utils.logger import get_logger

log = get_logger(__name__)
router = APIRouter(prefix="/orders", tags=["orders"])


class OrderCreate(BaseModel):
    order_number: str
    customer_email: str
    customer_name: str = ""
    customer_phone: str = ""
    status: str = "processing"
    items: list = []
    total_amount: float = 0.0
    currency: str = "USD"
    tracking_number: str = ""
    carrier: str = ""
    estimated_delivery: str = ""
    notes: str = ""


class OrderUpdate(BaseModel):
    status: Optional[str] = None
    tracking_number: Optional[str] = None
    carrier: Optional[str] = None
    estimated_delivery: Optional[str] = None
    notes: Optional[str] = None


@router.get("")
def list_orders(
    status: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = Query(50, le=200),
    offset: int = 0,
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    q = db.query(Order)
    if status:
        q = q.filter(Order.status == status)
    if search:
        term = f"%{search}%"
        q = q.filter(
            Order.order_number.ilike(term)
            | Order.customer_email.ilike(term)
            | Order.customer_name.ilike(term)
        )
    orders = q.order_by(Order.created_at.desc()).offset(offset).limit(limit).all()
    return [order_service._serialize(o) for o in orders]


@router.get("/{order_number}")
def get_order(
    order_number: str,
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    result = order_service.get_by_order_number(db, order_number)
    if not result:
        raise HTTPException(404, "Order not found")
    return result


@router.post("", status_code=201)
def create_order(
    body: OrderCreate,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    if db.query(Order).filter_by(order_number=body.order_number.upper()).first():
        raise HTTPException(400, "Order number already exists")
    order = Order(**{**body.model_dump(), "order_number": body.order_number.upper()})
    db.add(order)
    db.commit()
    db.refresh(order)
    return order_service._serialize(order)


@router.patch("/{order_number}")
def update_order(
    order_number: str,
    body: OrderUpdate,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    order = db.query(Order).filter_by(order_number=order_number.upper()).first()
    if not order:
        raise HTTPException(404, "Order not found")
    for key, val in body.model_dump(exclude_none=True).items():
        setattr(order, key, val)
    db.commit()
    db.refresh(order)
    return order_service._serialize(order)
