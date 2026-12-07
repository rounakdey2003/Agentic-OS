from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
import certifi
from pymongo import MongoClient

from app.core.config import settings
from app.core.logging import logger

_mongo_client: MongoClient | None = None
_mongo_uri_cached: str = ""


def get_mongo_client() -> MongoClient | None:
    global _mongo_client, _mongo_uri_cached
    uri = settings.MONGODB_URI
    if not uri:
        return None
    if _mongo_client is not None and _mongo_uri_cached == uri:
        return _mongo_client
    try:
        _mongo_client = MongoClient(
            uri,
            tlsCAFile=certifi.where(),
            serverSelectionTimeoutMS=4000,
            connectTimeoutMS=4000,
        )
        _mongo_uri_cached = uri
        return _mongo_client
    except Exception as exc:
        logger.warning(f"MongoDB client initialization failed: {exc}")
        return None


def get_mongo_db():
    client = get_mongo_client()
    if client is None:
        return None
    return client[settings.MONGODB_DB_NAME]


def ping_mongodb() -> dict[str, Any]:
    if not settings.is_mongodb_configured():
        return {
            "configured": False,
            "connected": False,
            "database": settings.MONGODB_DB_NAME,
            "message": "MONGODB_URI is not configured.",
        }
    client = get_mongo_client()
    if client is None:
        return {
            "configured": True,
            "connected": False,
            "database": settings.MONGODB_DB_NAME,
            "message": "MongoDB client could not be initialized.",
        }
    try:
        client.admin.command("ping")
        return {
            "configured": True,
            "connected": True,
            "database": settings.MONGODB_DB_NAME,
            "message": "Connected to MongoDB Atlas.",
        }
    except Exception as exc:
        return {
            "configured": True,
            "connected": False,
            "database": settings.MONGODB_DB_NAME,
            "message": f"MongoDB Atlas ping failed: {exc}",
        }


def mirror_to_mongo(collection_name: str, doc_id: str, payload: dict[str, Any]) -> None:
    """Persist a telemetry, workflow, audit, or knowledge document to MongoDB Atlas when configured."""
    if not settings.is_mongodb_configured():
        return
    db = get_mongo_db()
    if db is None:
        return
    try:
        doc = {
            **payload,
            "id": doc_id,
            "_id": doc_id,
            "mirrored_at": datetime.now(timezone.utc).isoformat(),
        }
        db[collection_name].replace_one({"_id": doc_id}, doc, upsert=True)
    except Exception as exc:
        logger.warning(f"MongoDB mirror write skipped ({collection_name}/{doc_id}): {exc}")

