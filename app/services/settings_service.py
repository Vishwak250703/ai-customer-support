"""
Live settings service.
DB values (AppSetting table) override environment config at runtime —
no restart needed when an admin changes a setting.
"""
from typing import Any
from sqlalchemy.orm import Session
from app.utils.logger import get_logger

log = get_logger(__name__)


class SettingsService:
    def __init__(self):
        self._overrides: dict = {}

    # ── Startup ───────────────────────────────────────────────────────────────

    def load_from_db(self, db: Session) -> None:
        """Called once at startup — pull saved overrides from AppSetting table."""
        from app.models.db_models import AppSetting
        try:
            rows = db.query(AppSetting).all()
            for row in rows:
                self._overrides[row.key] = row.value
                self._sync_runtime(row.key, row.value)
            log.info("Loaded %d setting overrides from DB", len(rows))
        except Exception as e:
            log.warning("Could not load settings from DB: %s", e)

    # ── Read ──────────────────────────────────────────────────────────────────

    def get(self, key: str, default: Any = None) -> Any:
        """Return DB override for key, or default if not overridden."""
        return self._overrides.get(key, default)

    def get_all_effective(self) -> dict:
        """Return all editable settings with DB overrides applied over env defaults."""
        from app.config import settings as cfg
        return {
            "business_name": self._overrides.get("business_name", cfg.BUSINESS_NAME),
            "business_hours_start": int(self._overrides.get("business_hours_start", cfg.BUSINESS_HOURS_START)),
            "business_hours_end": int(self._overrides.get("business_hours_end", cfg.BUSINESS_HOURS_END)),
            "business_timezone": self._overrides.get("business_timezone", cfg.BUSINESS_TIMEZONE),
            "confidence_threshold": float(self._overrides.get("confidence_threshold", cfg.CONFIDENCE_THRESHOLD)),
            "ai_model": self._overrides.get("ai_model", cfg.AI_MODEL),
            "fast_ai_model": self._overrides.get("fast_ai_model", cfg.FAST_AI_MODEL),
            "whatsapp_phone_id": self._overrides.get("whatsapp_phone_id", cfg.WHATSAPP_PHONE_ID or ""),
            "whatsapp_verify_token": self._overrides.get("whatsapp_verify_token", cfg.WHATSAPP_VERIFY_TOKEN or ""),
            "alert_email": self._overrides.get("alert_email", cfg.ALERT_EMAIL or ""),
            "rate_limit_per_minute": int(self._overrides.get("rate_limit_per_minute", cfg.RATE_LIMIT_PER_MINUTE)),
            # Helpdesk (tokens are write-only — never returned)
            "helpdesk_provider": self._overrides.get("helpdesk_provider", cfg.HELPDESK_PROVIDER or ""),
            "zendesk_subdomain": self._overrides.get("zendesk_subdomain", cfg.ZENDESK_SUBDOMAIN or ""),
            "zendesk_email": self._overrides.get("zendesk_email", cfg.ZENDESK_EMAIL or ""),
            "freshdesk_domain": self._overrides.get("freshdesk_domain", cfg.FRESHDESK_DOMAIN or ""),
        }

    # ── Write ─────────────────────────────────────────────────────────────────

    def update(self, db: Session, key: str, value: str) -> None:
        """Persist setting to DB and apply immediately to live singletons."""
        from app.models.db_models import AppSetting
        row = db.query(AppSetting).filter_by(key=key).first()
        if row:
            row.value = value
        else:
            db.add(AppSetting(key=key, value=value))
        db.commit()
        self._overrides[key] = value
        self._sync_runtime(key, value)
        log.info("Setting updated live: %s", key)

    # ── Runtime sync ──────────────────────────────────────────────────────────

    def _sync_runtime(self, key: str, value: str) -> None:
        """Apply a setting change to in-memory singletons so it takes effect immediately."""
        try:
            if key == "business_hours_start":
                from app.utils.business_hours import business_hours
                business_hours.start = int(value)

            elif key == "business_hours_end":
                from app.utils.business_hours import business_hours
                business_hours.end = int(value)

            elif key == "business_timezone":
                from app.utils.business_hours import business_hours
                import pytz
                business_hours.tz = pytz.timezone(value)

            elif key == "whatsapp_token":
                from app.services.whatsapp_service import whatsapp_service
                whatsapp_service.token = value

            elif key == "whatsapp_phone_id":
                from app.services.whatsapp_service import whatsapp_service
                whatsapp_service.phone_id = value

            elif key in ("helpdesk_provider", "zendesk_subdomain", "zendesk_email",
                         "zendesk_api_token", "freshdesk_domain", "freshdesk_api_key"):
                # Sync to app config so helpdesk_service picks them up immediately
                from app.config import settings as cfg
                attr_map = {
                    "helpdesk_provider": "HELPDESK_PROVIDER",
                    "zendesk_subdomain": "ZENDESK_SUBDOMAIN",
                    "zendesk_email": "ZENDESK_EMAIL",
                    "zendesk_api_token": "ZENDESK_API_TOKEN",
                    "freshdesk_domain": "FRESHDESK_DOMAIN",
                    "freshdesk_api_key": "FRESHDESK_API_KEY",
                }
                setattr(cfg, attr_map[key], value)

        except Exception as e:
            log.warning("Failed to sync runtime for key '%s': %s", key, e)


# Singleton
settings_service = SettingsService()
