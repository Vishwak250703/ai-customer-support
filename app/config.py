from pydantic_settings import BaseSettings
from typing import Optional, List
import secrets


class Settings(BaseSettings):
    # ── App ──────────────────────────────────────────────────────────────────
    APP_NAME: str = "AI Customer Support"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    API_V1_STR: str = "/api/v1"
    SECRET_KEY: str = secrets.token_urlsafe(32)

    # ── Database ─────────────────────────────────────────────────────────────
    DATABASE_URL: str = "sqlite:///./data/support.db"

    # ── Anthropic / AI ────────────────────────────────────────────────────────
    ANTHROPIC_API_KEY: str = ""
    AI_MODEL: str = "claude-sonnet-4-6"
    FAST_AI_MODEL: str = "claude-haiku-4-5-20251001"

    # ── RAG / Embeddings ──────────────────────────────────────────────────────
    VECTOR_STORE_PATH: str = "./data/vector_store"
    EMBEDDING_MODEL: str = "BAAI/bge-small-en-v1.5"
    TOP_K_RESULTS: int = 3

    # ── AI behaviour ──────────────────────────────────────────────────────────
    CONFIDENCE_THRESHOLD: float = 0.70
    MAX_HISTORY_TURNS: int = 10

    # ── Business ──────────────────────────────────────────────────────────────
    BUSINESS_NAME: str = "My Business"
    BUSINESS_HOURS_START: int = 9
    BUSINESS_HOURS_END: int = 17
    BUSINESS_TIMEZONE: str = "UTC"

    # ── Admin ─────────────────────────────────────────────────────────────────
    ADMIN_EMAIL: str = "admin@example.com"
    ADMIN_PASSWORD: str = "admin123"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 h

    # ── Redis ─────────────────────────────────────────────────────────────────
    REDIS_URL: Optional[str] = None          # redis://localhost:6379 or Upstash URL

    # ── WhatsApp ──────────────────────────────────────────────────────────────
    WHATSAPP_TOKEN: Optional[str] = None
    WHATSAPP_VERIFY_TOKEN: Optional[str] = None
    WHATSAPP_PHONE_ID: Optional[str] = None
    WHATSAPP_APP_SECRET: Optional[str] = None  # Meta app secret for webhook sig verification

    # ── Email alerts ──────────────────────────────────────────────────────────
    SMTP_HOST: Optional[str] = None
    SMTP_PORT: int = 587
    SMTP_USER: Optional[str] = None
    SMTP_PASS: Optional[str] = None
    ALERT_EMAIL: Optional[str] = None

    # ── Rate limiting ─────────────────────────────────────────────────────────
    RATE_LIMIT_PER_MINUTE: int = 30

    # ── CORS ──────────────────────────────────────────────────────────────────
    ALLOWED_ORIGINS: List[str] = ["*"]

    # ── Langfuse observability (optional) ────────────────────────────────────
    LANGFUSE_PUBLIC_KEY: Optional[str] = None
    LANGFUSE_SECRET_KEY: Optional[str] = None

    # ── Sentry error tracking (optional) ─────────────────────────────────────
    SENTRY_DSN: Optional[str] = None

    # ── Helpdesk integration (optional) ──────────────────────────────────────
    HELPDESK_PROVIDER: Optional[str] = None        # zendesk | freshdesk
    ZENDESK_SUBDOMAIN: Optional[str] = None        # e.g. "mycompany" → mycompany.zendesk.com
    ZENDESK_EMAIL: Optional[str] = None
    ZENDESK_API_TOKEN: Optional[str] = None
    FRESHDESK_DOMAIN: Optional[str] = None         # e.g. "mycompany" → mycompany.freshdesk.com
    FRESHDESK_API_KEY: Optional[str] = None

    # ── GDPR ──────────────────────────────────────────────────────────────────
    DATA_RETENTION_DAYS: int = 365

    model_config = {"env_file": ".env", "case_sensitive": True, "extra": "ignore"}


settings = Settings()
