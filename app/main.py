"""App entry point: API, chat widget, demo shop page and the React dashboard."""
import asyncio
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app import database
from app.api.auth import hash_password
from app.api.router import api_router
from app.config import ROOT, settings
from app.core.engine import engine
from app.core.retrieval import knowledge
from app.models.db_models import AdminUser
from app.services import demo_seed, kb_service
from app.services.gdpr_service import gdpr_service
from app.services.order_service import order_service
from app.services.settings_service import settings_service
from app.shop import get_shop
from app.utils.logger import get_logger

log = get_logger(__name__)
WEB_DIR = Path(__file__).parent / "web"
DASHBOARD_DIR = ROOT / "static"
WEAK_PASSWORDS = {"", "admin", "admin123", "changeme", "changeme123", "password"}

if settings.SENTRY_DSN:
    import sentry_sdk

    sentry_sdk.init(dsn=settings.SENTRY_DSN, traces_sample_rate=0.1, environment=settings.ENVIRONMENT, send_default_pii=False)


@asynccontextmanager
async def lifespan(_: FastAPI):
    database.init_db()
    with database.SessionLocal() as db:
        _seed_admin(db)
        settings_service.load_from_db(db)
        kb_service.seed_faqs(db)
        kb_service.reindex(db)
        if settings.DEMO_MODE:
            order_service.seed_demo_orders(db, get_shop().load_json("orders.json"))
            demo_seed.seed_conversations(db)
    cleanup = asyncio.create_task(_daily_cleanup())
    log.info("Ready: %s, LLM %s %s", get_shop().name, engine.llm.provider, engine.llm.models)
    if not engine.llm.enabled:
        log.warning("No LLM key set: questions are answered directly from the FAQ")
    yield
    cleanup.cancel()


app = FastAPI(title="AI Customer Support", version=settings.APP_VERSION, docs_url="/api/docs", redoc_url=None, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=settings.ALLOWED_ORIGINS, allow_credentials=False,   # tokens, no cookies
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.url.path.startswith("/admin"):
        response.headers["Content-Security-Policy"] = "frame-ancestors 'self' https://huggingface.co"
    return response


app.include_router(api_router)


@app.get("/health")
def health():
    """Checks what must work: the database and the knowledge base. The LLM may be down."""
    try:
        with database.SessionLocal() as db:
            db.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(503, "Database unavailable") from None
    return {"status": "ok", "version": settings.APP_VERSION, "knowledge_entries": len(knowledge), "llm": engine.llm.provider}


@app.get("/widget.js", include_in_schema=False)
def widget():
    return FileResponse(WEB_DIR / "widget.js", media_type="text/javascript",
                        headers={"Cache-Control": "public, max-age=300", "Access-Control-Allow-Origin": "*"})


app.mount("/web", StaticFiles(directory=WEB_DIR), name="web")


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(WEB_DIR / "demo.html") if settings.DEMO_MODE else RedirectResponse("/admin")


if DASHBOARD_DIR.is_dir():
    app.mount("/assets", StaticFiles(directory=DASHBOARD_DIR / "assets"), name="assets")


@app.get("/admin", include_in_schema=False)
@app.get("/admin/{path:path}", include_in_schema=False)
def dashboard(path: str = ""):
    index = DASHBOARD_DIR / "index.html"
    if not index.is_file():
        raise HTTPException(404, "Dashboard not built. Run: cd frontend && npm ci && npm run build")
    return FileResponse(index, headers={"Cache-Control": "no-cache"})


# ── Startup helpers ───────────────────────────────────────────────────────────

def _seed_admin(db) -> None:
    if db.query(AdminUser).filter_by(email=settings.ADMIN_EMAIL).first():
        return
    password = settings.ADMIN_PASSWORD
    if password.lower() in WEAK_PASSWORDS or (settings.is_production and len(password) < 10):
        password = secrets.token_urlsafe(12)
        log.warning("ADMIN_PASSWORD is missing or weak. Generated for %s: %s", settings.ADMIN_EMAIL, password)
    db.add(AdminUser(email=settings.ADMIN_EMAIL, password_hash=hash_password(password), full_name="Admin", role="admin"))
    db.commit()


async def _daily_cleanup() -> None:
    while True:
        try:
            await asyncio.to_thread(_delete_expired)
        except Exception:
            log.exception("Retention job failed")
        await asyncio.sleep(24 * 3600)


def _delete_expired() -> None:
    with database.SessionLocal() as db:
        gdpr_service.delete_expired(db, settings.DATA_RETENTION_DAYS)
