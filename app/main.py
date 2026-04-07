"""
FastAPI application entry point.
Serves both the API and the built React frontend.
"""
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from app.config import settings
from app.database import init_db
from app.api.router import api_router
from app.utils.logger import get_logger

# ── Sentry (optional) ─────────────────────────────────────────────────────────
if settings.SENTRY_DSN:
    import sentry_sdk
    from sentry_sdk.integrations.fastapi import FastApiIntegration
    from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration
    sentry_sdk.init(
        dsn=settings.SENTRY_DSN,
        integrations=[FastApiIntegration(), SqlalchemyIntegration()],
        traces_sample_rate=0.2,
        environment="production" if not settings.DEBUG else "development",
    )

log = get_logger(__name__)

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "static")


# ── Lifespan ──────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("Starting %s v%s", settings.APP_NAME, settings.APP_VERSION)
    os.makedirs("./data", exist_ok=True)
    os.makedirs("./data/vector_store", exist_ok=True)

    # 1. Init database (create tables)
    init_db()

    # 2. Seed default data
    _seed_admin()
    _seed_sample_faqs()
    _seed_demo_orders()

    # 3. Load DB setting overrides into live settings_service
    #    (must happen AFTER init_db so tables exist)
    _load_settings()

    log.info("Application ready on port 7860")
    yield
    log.info("Application shutdown")


# ── App factory ───────────────────────────────────────────────────────────────

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    lifespan=lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


# ── Health check ──────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    return {"status": "ok", "app": settings.APP_NAME, "version": settings.APP_VERSION}


# ── Serve React SPA ───────────────────────────────────────────────────────────

if os.path.isdir(STATIC_DIR):
    app.mount("/assets", StaticFiles(directory=os.path.join(STATIC_DIR, "assets")), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str, request: Request):
        if full_path.startswith("api/"):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        index_path = os.path.join(STATIC_DIR, "index.html")
        if os.path.isfile(index_path):
            return FileResponse(index_path)
        return JSONResponse({"detail": "Frontend not built"}, status_code=404)


# ── Startup helpers ───────────────────────────────────────────────────────────

def _load_settings() -> None:
    """Pull saved AppSetting overrides from DB into the live settings_service."""
    from app.database import SessionLocal
    from app.services.settings_service import settings_service
    db = SessionLocal()
    try:
        settings_service.load_from_db(db)
    finally:
        db.close()


def _seed_admin() -> None:
    from app.database import SessionLocal
    from app.models.db_models import AdminUser
    from app.api.auth import hash_password

    db = SessionLocal()
    try:
        if not db.query(AdminUser).filter_by(email=settings.ADMIN_EMAIL).first():
            user = AdminUser(
                email=settings.ADMIN_EMAIL,
                password_hash=hash_password(settings.ADMIN_PASSWORD),
                full_name="Admin",
                role="admin",
            )
            db.add(user)
            db.commit()
            log.info("Admin user created: %s", settings.ADMIN_EMAIL)
    finally:
        db.close()


def _seed_demo_orders() -> None:
    from app.database import SessionLocal
    from app.services.order_service import order_service
    db = SessionLocal()
    try:
        order_service.seed_demo_orders(db)
    finally:
        db.close()


def _seed_sample_faqs() -> None:
    """Load sample FAQs from data/sample_faqs.json on first run."""
    import json
    from app.database import SessionLocal
    from app.models.db_models import KBFAQ
    from app.services.rag_service import rag_service

    db = SessionLocal()
    try:
        if db.query(KBFAQ).count() > 0:
            return

        faq_file = os.path.join(os.path.dirname(__file__), "..", "data", "sample_faqs.json")
        if not os.path.isfile(faq_file):
            return

        with open(faq_file) as f:
            faqs = json.load(f)

        for item in faqs:
            faq = KBFAQ(
                question=item["question"],
                answer=item["answer"],
                category=item.get("category", "general"),
            )
            db.add(faq)
            db.flush()
            rag_service.add_faq(faq.question, faq.answer, faq.id)

        db.commit()
        log.info("Seeded %d sample FAQs", len(faqs))
    except Exception as e:
        log.warning("FAQ seeding skipped: %s", e)
    finally:
        db.close()
