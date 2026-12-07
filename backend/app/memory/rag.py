from __future__ import annotations

import hashlib
import math
import re
from typing import Any

from sqlalchemy.orm import Session

from app.models.knowledge import CompanyPolicy, KnowledgeChunk, KnowledgeDocument, StandardOperatingProcedure

VECTOR_DIM = 64


def compute_local_embedding(text: str, dim: int = VECTOR_DIM) -> list[float]:
    """
    Deterministic normalized bag-of-ngrams + token hash embedding for portable
    semantic retrieval across both pgvector (PostgreSQL) and SQLite local dev.
    """
    vec = [0.0] * dim
    tokens = re.findall(r"[a-z0-9]+", (text or "").lower())
    if not tokens:
        return vec
    for tok in tokens:
        h = hashlib.sha256(tok.encode("utf-8")).digest()
        idx = int.from_bytes(h[:2], "big") % dim
        sign = 1.0 if (h[2] % 2 == 0) else -1.0
        vec[idx] += sign
        if len(tok) >= 4:
            bi = tok[:4]
            h2 = hashlib.sha256(bi.encode("utf-8")).digest()
            idx2 = int.from_bytes(h2[:2], "big") % dim
            vec[idx2] += 0.5 * (1.0 if (h2[2] % 2 == 0) else -1.0)
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [round(v / norm, 6) for v in vec]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


def chunk_text(text: str, max_chars: int = 480) -> list[str]:
    paragraphs = [p.strip() for p in (text or "").split("\n") if p.strip()]
    chunks: list[str] = []
    buf = ""
    for para in paragraphs:
        if len(buf) + len(para) + 1 <= max_chars:
            buf = f"{buf}\n{para}".strip()
        else:
            if buf:
                chunks.append(buf)
            buf = para
    if buf:
        chunks.append(buf)
    return chunks or [text[:max_chars]]


def index_knowledge_document(db: Session, doc: KnowledgeDocument) -> list[KnowledgeChunk]:
    db.query(KnowledgeChunk).filter(KnowledgeChunk.document_id == doc.id).delete()
    pieces = chunk_text(doc.content)
    created: list[KnowledgeChunk] = []
    q_payload: list[dict[str, Any]] = []
    for idx, piece in enumerate(pieces):
        vec = compute_local_embedding(f"{doc.title} {doc.category} {piece}")
        chunk = KnowledgeChunk(
            organization_id=doc.organization_id,
            document_id=doc.id,
            chunk_index=idx,
            content=piece,
            embedding_vector=vec,
        )
        db.add(chunk)
        created.append(chunk)
        q_payload.append({"chunk_index": idx, "content": piece, "vector": vec})
    db.flush()
    try:
        from app.memory.qdrant_adapter import qdrant_adapter

        qdrant_adapter.upsert_chunks(
            organization_id=doc.organization_id,
            document_id=doc.id,
            title=doc.title,
            department=getattr(doc, "department", "All") or "All",
            chunks=q_payload,
        )
    except Exception:
        pass
    return created


def semantic_search_knowledge(
    db: Session,
    organization_id: str,
    query: str,
    top_k: int = 5,
    department: str | None = None,
    user_roles: list[str] | None = None,
) -> list[dict[str, Any]]:
    q_vec = compute_local_embedding(query)
    q_tokens = set(re.findall(r"[a-z0-9]+", (query or "").lower()))

    q = (
        db.query(KnowledgeChunk, KnowledgeDocument)
        .join(KnowledgeDocument, KnowledgeChunk.document_id == KnowledgeDocument.id)
        .filter(
            KnowledgeChunk.organization_id == organization_id,
            KnowledgeDocument.deleted_at.is_(None),
        )
    )
    if department and department.lower() != "all":
        q = q.filter((KnowledgeDocument.department == department) | (KnowledgeDocument.department == "All"))

    chunks = q.all()
    role_set = set(user_roles or [])

    scored: list[tuple[float, KnowledgeChunk, KnowledgeDocument]] = []
    for chunk, doc in chunks:
        doc_roles = set(getattr(doc, "access_roles", None) or ["Admin", "Operations Manager", "Finance Controller", "Viewer"])
        if role_set and "Admin" not in role_set and not (role_set & doc_roles):
            continue
        vec_score = cosine_similarity(q_vec, chunk.embedding_vector or [])
        c_tokens = set(re.findall(r"[a-z0-9]+", f"{doc.title} {chunk.content}".lower()))
        lexical = len(q_tokens & c_tokens) / max(1, len(q_tokens))
        score = round(0.55 * vec_score + 0.45 * lexical, 4)
        scored.append((score, chunk, doc))

    scored.sort(key=lambda item: item[0], reverse=True)
    results: list[dict[str, Any]] = []
    for score, chunk, doc in scored[:top_k]:
        results.append(
            {
                "document_id": doc.id,
                "title": doc.title,
                "category": doc.category,
                "department": getattr(doc, "department", "All"),
                "source": doc.source,
                "version": getattr(doc, "version", 1),
                "chunk_index": chunk.chunk_index,
                "content": chunk.content,
                "score": score,
            }
        )
    return results


def retrieve_relevant_policies_and_sops(
    db: Session,
    organization_id: str,
    query: str,
) -> dict[str, Any]:
    docs = semantic_search_knowledge(db, organization_id, query, top_k=4)
    policies = (
        db.query(CompanyPolicy)
        .filter(
            CompanyPolicy.organization_id == organization_id,
            CompanyPolicy.deleted_at.is_(None),
            CompanyPolicy.is_active.is_(True),
        )
        .all()
    )
    sops = (
        db.query(StandardOperatingProcedure)
        .filter(
            StandardOperatingProcedure.organization_id == organization_id,
            StandardOperatingProcedure.deleted_at.is_(None),
        )
        .all()
    )
    return {
        "knowledge_hits": docs,
        "policies": [
            {
                "policy_code": p.policy_code,
                "name": p.name,
                "department": p.department,
                "threshold_amount": p.threshold_amount,
                "requires_human_approval": p.requires_human_approval,
                "rule_description": p.rule_description,
            }
            for p in policies
        ],
        "sops": [
            {
                "sop_code": s.sop_code,
                "title": s.title,
                "department": s.department,
                "steps": s.steps,
            }
            for s in sops
        ],
    }

