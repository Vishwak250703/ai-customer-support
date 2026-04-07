"""
GDPR compliance endpoints — customer data export, anonymisation, audit log.
All endpoints require admin role.
"""
import json
from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.orm import Session
from typing import List

from app.database import get_db
from app.models.schemas import (
    AuditLogOut, DataDeletionRequestOut,
    GDPRDeleteRequest, GDPRExportRequest,
)
from app.api.auth import require_admin
from app.services.gdpr_service import gdpr_service

router = APIRouter(prefix="/gdpr", tags=["gdpr"])


@router.post("/export")
def export_customer_data(
    body: GDPRExportRequest,
    db: Session = Depends(get_db),
    user=Depends(require_admin),
):
    """
    Export all data for a customer as a downloadable JSON file.
    identifier_type: phone | session_id | email
    """
    data = gdpr_service.export_customer_data(body.identifier, body.identifier_type, db)

    # Audit the export action
    gdpr_service.log_audit(
        db,
        admin_id=user.email,
        action="gdpr.export",
        resource_type=body.identifier_type,
        resource_id=body.identifier,
        detail=f"Exported {len(data['conversations'])} conversations, {len(data['messages'])} messages",
    )

    filename = f"gdpr_export_{body.identifier_type}_{body.identifier[:20]}.json"
    content = json.dumps(data, indent=2, ensure_ascii=False)
    return StreamingResponse(
        iter([content]),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/delete")
def delete_customer_data(
    body: GDPRDeleteRequest,
    db: Session = Depends(get_db),
    user=Depends(require_admin),
):
    """
    Anonymise all PII for a customer (right to be forgotten).
    This is irreversible — conversations and messages are anonymised in-place.
    identifier_type: phone | session_id | email
    """
    result = gdpr_service.anonymize_customer(
        body.identifier, body.identifier_type, user.email, db
    )

    gdpr_service.log_audit(
        db,
        admin_id=user.email,
        action="gdpr.delete",
        resource_type=body.identifier_type,
        resource_id=body.identifier,
        detail=(
            f"Anonymised {result['conversations_anonymized']} conversations, "
            f"{result['messages_anonymized']} messages, "
            f"{result['orders_anonymized']} orders"
        ),
    )

    return {
        "status": "completed",
        "identifier": body.identifier,
        "identifier_type": body.identifier_type,
        **result,
    }


@router.get("/audit-log", response_model=List[AuditLogOut])
def get_audit_log(
    limit: int = Query(100, le=500),
    offset: int = 0,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    """Return admin audit log entries (most recent first)."""
    return gdpr_service.get_audit_log(db, limit=limit, offset=offset)


@router.get("/deletion-requests", response_model=List[DataDeletionRequestOut])
def get_deletion_requests(
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    """Return all data deletion requests."""
    return gdpr_service.get_deletion_requests(db)
