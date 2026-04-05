"""
Settings endpoints — read/write app configuration persisted in DB.
Changes take effect immediately (no restart required).
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.schemas import SettingsOut, SettingsUpdate
from app.services.settings_service import settings_service
from app.api.auth import get_current_user, require_admin

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", response_model=SettingsOut)
def get_settings(_=Depends(get_current_user)):
    """Return current effective settings (env defaults + any DB overrides)."""
    return settings_service.get_all_effective()


@router.put("", response_model=SettingsOut)
def update_settings(
    body: SettingsUpdate,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    """Persist setting overrides to DB and apply them live."""
    updates = body.model_dump(exclude_none=True)
    for key, value in updates.items():
        settings_service.update(db, key, str(value))
    return settings_service.get_all_effective()
