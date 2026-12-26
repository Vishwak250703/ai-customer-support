"""Orders API for staff. The chat uses order_service directly, with an identity check."""
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session

from app.api.auth import require
from app.database import get_db
from app.models.db_models import Order
from app.services.order_service import order_service

router = APIRouter(prefix="/orders", tags=["orders"])
Status = Literal["processing", "shipped", "delayed", "delivered", "cancelled", "refunded"]


class OrderCreate(BaseModel):
    order_number: str
    customer_email: EmailStr
    customer_name: str = ""
    customer_phone: str = ""
    status: Status = "processing"
    items: list = []
    total_amount: float = 0.0
    currency: str = "EUR"
    tracking_number: str = ""
    carrier: str = ""
    estimated_delivery: str = ""
    notes: str = ""


class OrderUpdate(BaseModel):
    status: Optional[Status] = None
    tracking_number: Optional[str] = None
    carrier: Optional[str] = None
    estimated_delivery: Optional[str] = None
    notes: Optional[str] = None


@router.get("", dependencies=[Depends(require("agent"))])
def list_orders(status: Optional[str] = None, search: Optional[str] = None, limit: int = Query(50, ge=1, le=200),
                offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    q = db.query(Order)
    if status:
        q = q.filter(Order.status == status)
    if search:
        term = f"%{search}%"
        q = q.filter(Order.order_number.ilike(term) | Order.customer_email.ilike(term) | Order.customer_name.ilike(term))
    return [order_service.serialize(o) for o in q.order_by(Order.created_at.desc()).offset(offset).limit(limit)]


@router.get("/{order_number}", dependencies=[Depends(require("agent"))])
def get_order(order_number: str, db: Session = Depends(get_db)):
    order = order_service.get(db, order_number)
    if not order:
        raise HTTPException(404, "Order not found")
    return order


@router.post("", status_code=201, dependencies=[Depends(require("admin"))])
def create_order(body: OrderCreate, db: Session = Depends(get_db)):
    number = body.order_number.upper()
    if db.query(Order).filter_by(order_number=number).first():
        raise HTTPException(400, "Order number already exists")
    db.add(Order(**{**body.model_dump(), "order_number": number}))
    db.commit()
    return order_service.get(db, number)


@router.patch("/{order_number}", dependencies=[Depends(require("admin"))])
def update_order(order_number: str, body: OrderUpdate, db: Session = Depends(get_db)):
    order = db.query(Order).filter_by(order_number=order_number.upper()).first()
    if not order:
        raise HTTPException(404, "Order not found")
    for key, value in body.model_dump(exclude_none=True).items():
        setattr(order, key, value)
    db.commit()
    return order_service.serialize(order)
