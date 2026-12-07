from collections.abc import Generator
from contextlib import contextmanager
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings


class Base(DeclarativeBase):
    """Base SQLAlchemy declarative class for all Agentic OS ORM models."""


def _build_engine(database_url: str):
    is_sqlite = database_url.startswith("sqlite")
    kwargs: dict = {"future": True}
    if is_sqlite:
        connect_args = {"check_same_thread": False}
        if database_url in {"sqlite://", "sqlite:///:memory:"}:
            kwargs["poolclass"] = StaticPool
        kwargs["connect_args"] = connect_args
    else:
        kwargs["pool_pre_ping"] = True
        kwargs["pool_size"] = 10
        kwargs["max_overflow"] = 20

    eng = create_engine(database_url, **kwargs)
    if is_sqlite:
        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
    return eng


engine = _build_engine(settings.DATABASE_URL)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


def configure_database(database_url: str) -> None:
    """Reconfigure engine and SessionLocal (primarily for isolated tests)."""
    global engine, SessionLocal
    engine = _build_engine(database_url)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


def init_pgvector_if_postgres() -> None:
    """Enable pgvector extension automatically when running on PostgreSQL."""
    if not settings.DATABASE_URL.startswith("sqlite"):
        with engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))


def ensure_sqlite_column_migrations() -> None:
    """Ensure newly added columns exist on existing local SQLite databases without data loss."""
    if not engine.dialect.name.startswith("sqlite"):
        return
    alters = [
        ("agents", "department", "VARCHAR(80) DEFAULT 'Operations'"),
        ("agents", "capabilities", "JSON DEFAULT '[]'"),
        ("agents", "model_provider", "VARCHAR(60) DEFAULT 'auto'"),
        ("agents", "model_name", "VARCHAR(100) DEFAULT 'gpt-4o-mini'"),
        ("agents", "routing_tier", "VARCHAR(40) DEFAULT 'balanced'"),
        ("agents", "system_instructions", "TEXT DEFAULT ''"),
        ("agents", "memory_access", "JSON DEFAULT '[\"working\",\"episodic\",\"semantic\"]'"),
        ("agents", "is_active", "BOOLEAN DEFAULT 1"),
        ("knowledge_documents", "department", "VARCHAR(80) DEFAULT 'All'"),
        ("knowledge_documents", "file_name", "VARCHAR(200) DEFAULT ''"),
        ("knowledge_documents", "file_type", "VARCHAR(20) DEFAULT 'txt'"),
        ("knowledge_documents", "version", "INTEGER DEFAULT 1"),
        ("knowledge_documents", "processing_status", "VARCHAR(40) DEFAULT 'indexed'"),
        ("knowledge_documents", "access_roles", "JSON DEFAULT '[\"Admin\",\"Operations Manager\",\"Finance Controller\",\"Viewer\"]'"),
        ("knowledge_documents", "object_key", "VARCHAR(240) DEFAULT ''"),
    ]
    with engine.begin() as conn:
        for table, col, ddl in alters:
            rows = conn.execute(text(f"PRAGMA table_info({table})")).fetchall()
            existing_cols = {r[1] for r in rows}
            if rows and col not in existing_cols:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}"))


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

