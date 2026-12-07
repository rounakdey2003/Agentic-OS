from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any
from sqlalchemy.orm import Session

from app.business.audit_service import record_audit_log
from app.events.bus import event_bus
from app.models.platform import EnterpriseEvent, WorkflowDefinition


SOURCE_CLASSIFICATION_MAP = {
    "user_request": "operational",
    "db_change": "operational",
    "new_order": "logistics",
    "purchase_order": "procurement",
    "invoice_upload": "financial",
    "delivery_update": "logistics",
    "employee_task": "workforce",
    "scheduled_trigger": "operational",
    "external_api": "integration",
    "webhook": "integration",
}


def classify_event(source: str, event_type: str, payload: dict[str, Any]) -> str:
    lower = f"{source} {event_type} {json.dumps(payload, default=str)}".lower()
    if any(k in lower for k in ("injection", "pii", "unauthorized", "security", "breach", "policy_violation")):
        return "security"
    if any(k in lower for k in ("invoice", "payment", "receipt", "expense", "budget")):
        return "financial"
    if any(k in lower for k in ("purchase", "vendor", "supplier", "po_", "procurement")):
        return "procurement"
    if any(k in lower for k in ("stock", "inventory", "warehouse", "sku")):
        return "inventory"
    if any(k in lower for k in ("delivery", "shipment", "route", "fleet", "vehicle", "order")):
        return "logistics"
    if any(k in lower for k in ("employee", "workforce", "shift", "leave")):
        return "workforce"
    if any(k in lower for k in ("customer", "lead", "ticket", "crm")):
        return "crm"
    return SOURCE_CLASSIFICATION_MAP.get(source, "operational")


def _compute_event_key(organization_id: str, source: str, event_type: str, payload: dict[str, Any], explicit_key: str | None) -> str:
    if explicit_key and explicit_key.strip():
        return explicit_key.strip()[:140]
    raw = json.dumps({"org": organization_id, "source": source, "type": event_type, "payload": payload}, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:40]


def ingest_enterprise_event(
    db: Session,
    organization_id: str,
    source: str,
    event_type: str,
    payload: dict[str, Any] | None = None,
    event_key: str | None = None,
    auto_route: bool = True,
) -> dict[str, Any]:
    """
    Register, deduplicate, classify, persist, and optionally route an enterprise event.
    """
    payload = payload or {}
    dedup_key = _compute_event_key(organization_id, source, event_type, payload, event_key)

    existing = (
        db.query(EnterpriseEvent)
        .filter(
            EnterpriseEvent.organization_id == organization_id,
            EnterpriseEvent.event_key == dedup_key,
            EnterpriseEvent.status.in_(["received", "routed", "processed"]),
        )
        .first()
    )
    if existing:
        return {
            "event": _serialize_event(existing),
            "deduplicated": True,
            "routed_workflow_id": existing.routed_workflow_id,
        }

    classification = classify_event(source, event_type, payload)
    ev = EnterpriseEvent(
        organization_id=organization_id,
        event_key=dedup_key,
        source=source,
        event_type=event_type,
        classification=classification,
        payload_json=payload,
        status="received",
    )
    db.add(ev)
    db.flush()

    routed_wf_id: str | None = None
    if auto_route:
        try:
            routed_wf_id = _route_event_to_handler(db, ev)
            ev.routed_workflow_id = routed_wf_id
            ev.status = "processed" if routed_wf_id else "routed"
            ev.processed_at = datetime.now(timezone.utc)
        except Exception as exc:
            ev.status = "failed"
            ev.error_message = str(exc)

    record_audit_log(
        db,
        organization_id=organization_id,
        actor_type="system",
        actor_id="event_trigger_bus",
        action=f"event.{ev.status}",
        resource_type="enterprise_event",
        resource_id=ev.id,
        workflow_id=routed_wf_id,
        details={"source": source, "event_type": event_type, "classification": classification},
    )
    db.flush()

    event_bus.publish(
        organization_id,
        f"bus.{event_type}",
        {
            "event_id": ev.id,
            "source": source,
            "classification": classification,
            "status": ev.status,
            "routed_workflow_id": routed_wf_id,
        },
    )
    return {
        "event": _serialize_event(ev),
        "deduplicated": False,
        "routed_workflow_id": routed_wf_id,
    }


def _route_event_to_handler(db: Session, ev: EnterpriseEvent) -> str | None:
    """Route event to matching WorkflowDefinition or OS Planner Kernel when instruction/trigger matches."""
    payload = ev.payload_json or {}
    if payload.get("auto_execute_instruction"):
        from app.orchestration.engine import create_and_plan_workflow

        wf = create_and_plan_workflow(
            db=db,
            organization_id=ev.organization_id,
            user_id=None,
            instruction=str(payload["auto_execute_instruction"]),
            priority=str(payload.get("priority", "high")),
            auto_approve=bool(payload.get("auto_approve", False)),
        )
        return wf.id

    # Check if an active WorkflowDefinition subscribes to this trigger/event_type
    defs = (
        db.query(WorkflowDefinition)
        .filter(
            WorkflowDefinition.organization_id == ev.organization_id,
            WorkflowDefinition.deleted_at.is_(None),
            WorkflowDefinition.is_active.is_(True),
            WorkflowDefinition.trigger_type == "event",
        )
        .all()
    )
    for wf_def in defs:
        for node in wf_def.nodes_json or []:
            cfg = (node.get("data") or {}).get("config") or {}
            if cfg.get("source") == ev.source or cfg.get("event_type") == ev.event_type:
                from app.orchestration.studio_executor import execute_workflow_definition

                run_res = execute_workflow_definition(db, ev.organization_id, wf_def.id, trigger_payload=payload)
                return run_res.get("workflow_id")
    return None


def retry_enterprise_event(db: Session, organization_id: str, event_id: str) -> dict[str, Any]:
    ev = (
        db.query(EnterpriseEvent)
        .filter(EnterpriseEvent.id == event_id, EnterpriseEvent.organization_id == organization_id)
        .first()
    )
    if not ev:
        raise ValueError("Event not found.")
    if ev.retry_count >= ev.max_retries:
        raise ValueError(f"Event exceeded max retries ({ev.max_retries}).")
    ev.retry_count += 1
    ev.status = "retrying"
    ev.error_message = None
    db.flush()
    try:
        wf_id = _route_event_to_handler(db, ev)
        ev.routed_workflow_id = wf_id
        ev.status = "processed" if wf_id else "routed"
        ev.processed_at = datetime.now(timezone.utc)
    except Exception as exc:
        ev.status = "failed"
        ev.error_message = str(exc)
    db.flush()
    return _serialize_event(ev)


def _serialize_event(ev: EnterpriseEvent) -> dict[str, Any]:
    return {
        "id": ev.id,
        "event_key": ev.event_key,
        "source": ev.source,
        "event_type": ev.event_type,
        "classification": ev.classification,
        "payload": ev.payload_json,
        "status": ev.status,
        "retry_count": ev.retry_count,
        "max_retries": ev.max_retries,
        "routed_workflow_id": ev.routed_workflow_id,
        "error_message": ev.error_message,
        "processed_at": ev.processed_at.isoformat() if ev.processed_at else None,
        "created_at": ev.created_at.isoformat(),
    }

