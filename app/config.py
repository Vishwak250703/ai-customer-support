"""
Every environment setting in one place.

Shop content (name, FAQ, hours, colours) does NOT live here. It lives in shops/<SHOP_ID>/,
so a new client is a new folder, not a code change.
"""
import secrets
from pathlib import Path
from typing import List, Optional

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode
from typing_extensions import Annotated

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    # ── App ───────────────────────────────────────────────────────────────────
    APP_VERSION: str = "2.0.0"
    ENVIRONMENT: str = "development"      # "production" enforces a strong admin password
    DEBUG: bool = False
    SECRET_KEY: str = secrets.token_urlsafe(32)
    PUBLIC_URL: str = ""                  # used for dashboard links in Slack/email alerts
    ALLOWED_ORIGINS: Annotated[List[str], NoDecode] = ["*"]   # websites that may embed the widget
    # Antivirus or company proxies re-sign HTTPS on some machines. "true" trusts the OS store.
    USE_TRUSTSTORE: bool = False

    # ── Shop ──────────────────────────────────────────────────────────────────
    SHOP_ID: str = "bruehgarten"
    # Seeds sample conversations, opens a read-only dashboard and the "what your team sees" preview
    DEMO_MODE: bool = True

    # ── Database ──────────────────────────────────────────────────────────────
    DATABASE_URL: str = "sqlite:///./data/helpdesk.db"

    # ── LLM ───────────────────────────────────────────────────────────────────
    LLM_PROVIDER: str = "auto"            # auto | groq | anthropic | openai_compatible | none
    LLM_MODEL: str = ""                   # empty = provider default
    LLM_FALLBACK_MODELS: Annotated[Optional[List[str]], NoDecode] = None
    GROQ_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""
    # Any OpenAI-compatible API, e.g. an EU-hosted model
    LLM_BASE_URL: str = ""
    LLM_API_KEY: str = ""
    LLM_TIMEOUT_S: float = 20.0
    LLM_MAX_TOKENS: int = 700
    LLM_DAILY_LIMIT: int = 250            # hard cap for the whole app; then FAQ-only answers

    # ── Retrieval ─────────────────────────────────────────────────────────────
    RETRIEVAL_MODE: str = "lexical"       # lexical | hybrid (needs requirements-dense.txt)
    EMBEDDING_MODEL: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    TOP_K: int = 5

    # ── Limits ────────────────────────────────────────────────────────────────
    MAX_MESSAGE_CHARS: int = 1000
    RATE_LIMIT_PER_MINUTE: int = 15       # per visitor IP
    RATE_LIMIT_PER_DAY: int = 200         # per visitor IP
    MAX_MESSAGES_PER_SESSION: int = 60
    # Header that carries the real visitor IP behind a proxy (e.g. cf-connecting-ip on Render)
    CLIENT_IP_HEADER: str = ""
    REDIS_URL: Optional[str] = None       # shares rate limits between several instances

    # ── Admin ─────────────────────────────────────────────────────────────────
    ADMIN_EMAIL: str = "admin@example.com"
    ADMIN_PASSWORD: str = ""
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 12

    # ── Handoff channels (each one is active as soon as it is configured) ─────
    SLACK_WEBHOOK_URL: str = ""
    ALERT_EMAIL: str = ""
    # Option A: HTTP email API. Works on hosts that block SMTP ports (Render free, HF Spaces).
    RESEND_API_KEY: str = ""
    EMAIL_FROM: str = ""
    # Option B: SMTP
    SMTP_HOST: Optional[str] = None
    SMTP_PORT: int = 587
    SMTP_USER: Optional[str] = None
    SMTP_PASS: Optional[str] = None
    # Option C: helpdesk ticket
    HELPDESK_PROVIDER: Optional[str] = None   # zendesk | freshdesk
    ZENDESK_SUBDOMAIN: Optional[str] = None
    ZENDESK_EMAIL: Optional[str] = None
    ZENDESK_API_TOKEN: Optional[str] = None
    FRESHDESK_DOMAIN: Optional[str] = None
    FRESHDESK_API_KEY: Optional[str] = None

    # ── WhatsApp (Meta Cloud API) ─────────────────────────────────────────────
    WHATSAPP_TOKEN: Optional[str] = None
    WHATSAPP_VERIFY_TOKEN: Optional[str] = None
    WHATSAPP_PHONE_ID: Optional[str] = None
    WHATSAPP_APP_SECRET: Optional[str] = None

    # ── Privacy ───────────────────────────────────────────────────────────────
    DATA_RETENTION_DAYS: int = 90
    SENTRY_DSN: Optional[str] = None

    model_config = {"env_file": ".env", "case_sensitive": True, "extra": "ignore"}

    @field_validator("ALLOWED_ORIGINS", "LLM_FALLBACK_MODELS", mode="before")
    @classmethod
    def _split_commas(cls, v):
        if isinstance(v, str):
            return [part.strip() for part in v.strip("[]").replace('"', "").split(",") if part.strip()]
        return v

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.lower() == "production"


settings = Settings()

# Must run before the first HTTPS client is created
if settings.USE_TRUSTSTORE:
    import truststore

    truststore.inject_into_ssl()
