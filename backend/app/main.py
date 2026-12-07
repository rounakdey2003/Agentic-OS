from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.v1 import auth, commands_workflows, commercial_api, dashboard_reports, enterprise_modules_api, evaluations_api, operations_api, platform_api
from app.core.bootstrap import ensure_permissions_catalog
from app.core.config import settings
from app.core.database import Base, SessionLocal, engine, ensure_sqlite_column_migrations, get_db, init_pgvector_if_postgres
from app.core.llm import get_llm_status
from app.core.logging import logger
from app.core.mongo import ping_mongodb
from app.events.bus import event_bus
from app.monitoring.metrics import render_prometheus_metrics
import app.models  # noqa: F401


_runtime_initialized = False


def ensure_runtime_initialized() -> None:
    global _runtime_initialized
    if _runtime_initialized:
        return
    try:
        try:
            init_pgvector_if_postgres()
        except Exception as pg_exc:
            logger.warning(f"Skipping pgvector extension setup: {pg_exc}")
        Base.metadata.create_all(bind=engine)
        ensure_sqlite_column_migrations()
        db = SessionLocal()
        try:
            ensure_permissions_catalog(db)
        finally:
            db.close()
        _runtime_initialized = True
    except Exception as exc:
        logger.error(f"Startup initialization warning: {exc}")


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        event_bus.bind_loop(asyncio.get_running_loop())
    except RuntimeError:
        pass
    ensure_runtime_initialized()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Autonomous multi-agent business operations and orchestration platform.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

API_V1 = settings.API_V1_PREFIX
app.include_router(auth.router, prefix=API_V1)
app.include_router(commands_workflows.router, prefix=API_V1)
app.include_router(dashboard_reports.router, prefix=API_V1)
app.include_router(operations_api.router, prefix=API_V1)
app.include_router(commercial_api.router, prefix=API_V1)
app.include_router(platform_api.router, prefix=API_V1)
app.include_router(enterprise_modules_api.router, prefix=API_V1)
app.include_router(evaluations_api.router, prefix=API_V1)


@app.get("/api/health", tags=["Health"])
def health_check():
    db_ok = False
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            db_ok = True
    except Exception:
        db_ok = False

    llm_info = get_llm_status()
    mongo_status = ping_mongodb()
    return {
        "status": "healthy" if db_ok else "degraded",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "database_connected": db_ok,
        "database_dialect": engine.dialect.name,
        "mongodb": mongo_status,
        "llm_provider": llm_info.provider,
        "llm_model": llm_info.model,
        "llm_configured": llm_info.configured,
        "execution_mode": llm_info.mode,
    }


@app.get("/metrics", tags=["Monitoring"])
def prometheus_metrics(db: Session = Depends(get_db)):
    body = render_prometheus_metrics(db)
    return Response(content=body, media_type="text/plain; version=0.0.4")

