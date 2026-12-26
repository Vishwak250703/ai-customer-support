from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.auth import require
from app.database import get_db
from app.models.schemas import SettingsUpdate
from app.services.settings_service import settings_service

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", dependencies=[Depends(require("agent"))])
def get_settings():
    return settings_service.effective()


@router.put("", dependencies=[Depends(require("admin"))])
def update_settings(body: SettingsUpdate, db: Session = Depends(get_db)):
    settings_service.update(db, body.model_dump(exclude_none=True))
    return settings_service.effective()
