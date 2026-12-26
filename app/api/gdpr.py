"""GDPR endpoints, admin only."""
import json
from typing import List

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.auth import Principal, require
from app.database import get_db
from app.models.schemas import AuditLogOut, DataDeletionRequestOut, GDPRRequest
from app.services.gdpr_service import gdpr_service, mask

router = APIRouter(prefix="/gdpr", tags=["gdpr"])
admin = require("admin")


@router.post("/export")
def export_customer_data(body: GDPRRequest, db: Session = Depends(get_db), user: Principal = Depends(admin)):
    data = gdpr_service.export_customer_data(body.identifier, body.identifier_type, db)
    gdpr_service.log_audit(db, user.email, "gdpr.export", body.identifier_type, mask(body.identifier),
                           f"{len(data['conversations'])} conversations, {len(data['orders'])} orders")
    return Response(json.dumps(data, indent=2, ensure_ascii=False), media_type="application/json",
                    headers={"Content-Disposition": 'attachment; filename="gdpr_export.json"'})


@router.post("/delete")
def delete_customer_data(body: GDPRRequest, db: Session = Depends(get_db), user: Principal = Depends(admin)):
    result = gdpr_service.anonymize_customer(body.identifier, body.identifier_type, user.email, db)
    gdpr_service.log_audit(db, user.email, "gdpr.delete", body.identifier_type, mask(body.identifier),
                           ", ".join(f"{v} {k.split('_')[0]}" for k, v in result.items()))
    return {"status": "completed", **result}


@router.get("/audit-log", response_model=List[AuditLogOut], dependencies=[Depends(admin)])
def get_audit_log(limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    return gdpr_service.get_audit_log(db, limit, offset)


@router.get("/deletion-requests", response_model=List[DataDeletionRequestOut], dependencies=[Depends(admin)])
def get_deletion_requests(db: Session = Depends(get_db)):
    return gdpr_service.get_deletion_requests(db)
