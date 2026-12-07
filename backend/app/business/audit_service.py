from __future__ import annotations

from typing import Any
from sqlalchemy.orm import Session

from app.core.mongo import mirror_to_mongo
from app.events.bus import event_bus
from app.models.ai import AuditLog


def record_audit_log(
    db: Session,
    organization_id: str,
    actor_type: str,
    actor_id: str,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    workflow_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    entry = AuditLog(
        organization_id=organization_id,
        actor_type=actor_type,
        actor_id=actor_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        workflow_id=workflow_id,
        details_json=details or {},
    )
    db.add(entry)
    db.flush()
    mirror_to_mongo(
        "audit_logs",
        entry.id,
        {
            "organization_id": organization_id,
            "actor_type": actor_type,
            "actor_id": actor_id,
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "workflow_id": workflow_id,
            "details": details or {},
        },
    )
    event_bus.publish(
        organization_id,
        "audit.created",
        {
            "id": entry.id,
            "actor_type": actor_type,
            "actor_id": actor_id,
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "workflow_id": workflow_id,
        },
    )
    return entry

