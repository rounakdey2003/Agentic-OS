from __future__ import annotations

import uuid
from typing import Any
import httpx

from app.core.config import settings
from app.core.logging import logger
from app.memory.rag import VECTOR_DIM


class QdrantVectorAdapter:
    """
    Lightweight Qdrant HTTP REST adapter for semantic memory.
    Uses QDRANT_URL when running; gracefully degrades to PostgreSQL/local vector search otherwise.
    """

    COLLECTION = "agentic_os_knowledge"

    def is_configured(self) -> bool:
        return bool(settings.QDRANT_URL)

    def _headers(self) -> dict[str, str]:
        h = {"Content-Type": "application/json"}
        if settings.QDRANT_API_KEY:
            h["api-key"] = settings.QDRANT_API_KEY
        return h

    def health_check(self) -> dict[str, Any]:
        if not self.is_configured():
            return {"configured": False, "connected": False, "mode": "local_db_vector_fallback"}
        try:
            r = httpx.get(f"{settings.QDRANT_URL.rstrip('/')}/collections", headers=self._headers(), timeout=2.0)
            return {"configured": True, "connected": r.status_code < 400, "mode": "qdrant_http"}
        except Exception as exc:
            return {"configured": True, "connected": False, "mode": "local_db_vector_fallback", "error": str(exc)}

    def ensure_collection(self) -> bool:
        if not self.is_configured():
            return False
        base = settings.QDRANT_URL.rstrip("/")
        try:
            r = httpx.get(f"{base}/collections/{self.COLLECTION}", headers=self._headers(), timeout=2.0)
            if r.status_code == 200:
                return True
            httpx.put(
                f"{base}/collections/{self.COLLECTION}",
                headers=self._headers(),
                json={"vectors": {"size": VECTOR_DIM, "distance": "Cosine"}},
                timeout=3.0,
            )
            return True
        except Exception as exc:
            logger.warning(f"Qdrant collection setup skipped: {exc}")
            return False

    def upsert_chunks(self, organization_id: str, document_id: str, title: str, department: str, chunks: list[dict[str, Any]]) -> bool:
        if not self.ensure_collection():
            return False
        points = [
            {
                "id": str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{document_id}:{c['chunk_index']}")),
                "vector": c["vector"],
                "payload": {
                    "organization_id": organization_id,
                    "document_id": document_id,
                    "title": title,
                    "department": department,
                    "chunk_index": c["chunk_index"],
                    "content": c["content"],
                },
            }
            for c in chunks
        ]
        try:
            r = httpx.put(
                f"{settings.QDRANT_URL.rstrip('/')}/collections/{self.COLLECTION}/points",
                headers=self._headers(),
                json={"points": points},
                timeout=3.0,
            )
            return r.status_code < 400
        except Exception:
            return False


qdrant_adapter = QdrantVectorAdapter()

