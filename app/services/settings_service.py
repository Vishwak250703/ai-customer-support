"""
Settings an admin can change at runtime. Stored in the database, applied immediately.
Secrets (API keys, tokens) are deliberately not here: they belong in environment variables.
"""
from sqlalchemy.orm import Session

from app.config import settings
from app.models.db_models import AppSetting
from app.shop import get_shop
from app.utils.logger import get_logger

log = get_logger(__name__)


class SettingsService:
    def __init__(self) -> None:
        self._overrides: dict = {}

    def load_from_db(self, db: Session) -> None:
        self._overrides = {row.key: row.value for row in db.query(AppSetting)}
        self._apply()

    def get(self, key: str, default=None):
        return self._overrides.get(key, default)

    def effective(self) -> dict:
        shop = get_shop()
        return {
            "business_name": shop.name,
            "business_hours_start": shop.hours.open,
            "business_hours_end": shop.hours.close,
            "business_timezone": shop.hours.timezone,
            "alert_email": self.get("alert_email") or settings.ALERT_EMAIL,
            "rate_limit_per_minute": int(self.get("rate_limit_per_minute", settings.RATE_LIMIT_PER_MINUTE)),
        }

    def update(self, db: Session, values: dict) -> None:
        for key, value in values.items():
            db.merge(AppSetting(key=key, value=str(value)))
            self._overrides[key] = str(value)
        db.commit()
        self._apply()
        log.info("Settings updated: %s", ", ".join(values))

    def _apply(self) -> None:
        shop, o = get_shop(), self._overrides
        shop.name = o.get("business_name", shop.name)
        shop.hours.open = int(o.get("business_hours_start", shop.hours.open))
        shop.hours.close = int(o.get("business_hours_end", shop.hours.close))
        shop.hours.timezone = o.get("business_timezone", shop.hours.timezone)


settings_service = SettingsService()
