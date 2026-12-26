from pathlib import Path

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.utils.logger import get_logger

log = get_logger(__name__)


def _make_engine(url: str):
    if url.startswith("postgres://"):      # Render/Heroku style URL
        url = url.replace("postgres://", "postgresql://", 1)
    if not url.startswith("sqlite"):
        return create_engine(url, pool_pre_ping=True)

    kwargs: dict = {"connect_args": {"check_same_thread": False, "timeout": 15}}
    if ":memory:" in url:
        kwargs["poolclass"] = StaticPool    # tests: one shared in-memory database
    else:
        Path(url.replace("sqlite:///", "", 1)).parent.mkdir(parents=True, exist_ok=True)
    eng = create_engine(url, **kwargs)

    @event.listens_for(eng, "connect")
    def _pragmas(conn, _record):
        cur = conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    return eng


engine = _make_engine(settings.DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    from app.models import db_models  # noqa: F401  registers the tables

    Base.metadata.create_all(bind=engine)
    _add_missing_columns(engine)


def _add_missing_columns(eng) -> None:
    """Additive migration: lets a v1 database start under v2. Never drops or changes columns.

    Enough while the schema only grows. The first rename or type change needs Alembic.
    """
    inspector = inspect(eng)
    with eng.begin() as conn:
        for table in Base.metadata.sorted_tables:
            existing = {c["name"] for c in inspector.get_columns(table.name)}
            for col in table.columns:
                if col.name not in existing:
                    ddl = col.type.compile(eng.dialect)
                    conn.execute(text(f'ALTER TABLE {table.name} ADD COLUMN "{col.name}" {ddl}'))
                    log.info("Added column %s.%s", table.name, col.name)
