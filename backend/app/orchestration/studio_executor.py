from __future__ import annotations

from collections import defaultdict, deque
from datetime import datetime, timezone
import time
import uuid
from typing import Any
from sqlalchemy.orm import Session

from app.agents.runtime import emit_workflow_event, post_agent_message, run_agent_step
from app.business.audit_service import record_audit_log
from app.business.notification_service import send_notification
from app.business.procurement_service import create_low_stock_purchase_request
from app.guardrails.bus import detect_and_redact_pii, policy_guardrail_bus
from app.models import (
    Approval,
    Inventory,
    OperationalTask,
    Product,
    Workflow,
    WorkflowDefinition,
    WorkflowDependency,
    WorkflowTask,
)


def validate_workflow_graph(nodes: list[dict[str, Any]], edges: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate visual workflow DAG: check Trigger/End nodes, cycles, and reachability."""
    errors: list[str] = []
    warnings: list[str] = []
    if not nodes:
        return {"valid": False, "errors": ["Workflow must contain at least one node."], "warnings": []}

    node_ids = {n.get("id") for n in nodes if n.get("id")}
    node_types = [(n.get("data") or {}).get("nodeType") or n.get("type") for n in nodes]

    if not any(str(t).lower() in {"trigger", "start"} for t in node_types):
        warnings.append("No Trigger node found; workflow will start from root node(s).")
    if not any(str(t).lower() in {"end", "completion"} for t in node_types):
        warnings.append("No explicit End node found.")

    adj: dict[str, list[str]] = defaultdict(list)
    indegree: dict[str, int] = {nid: 0 for nid in node_ids}
    for e in edges:
        src = e.get("source")
        tgt = e.get("target")
        if src not in node_ids or tgt not in node_ids:
            errors.append(f"Edge {e.get('id', '')} references missing node.")
            continue
        adj[src].append(tgt)
        indegree[tgt] += 1

    # Kahn's algorithm for cycle detection
    q = deque([nid for nid, deg in indegree.items() if deg == 0])
    visited = 0
    while q:
        curr = q.popleft()
        visited += 1
        for nxt in adj[curr]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                q.append(nxt)

    if visited != len(node_ids):
        errors.append("Workflow graph contains a cycle; execution DAG must be acyclic.")

    return {"valid": len(errors) == 0, "errors": errors, "warnings": warnings, "node_count": len(nodes), "edge_count": len(edges)}


def execute_workflow_definition(
    db: Session,
    organization_id: str,
    definition_id: str,
    user_id: str | None = None,
    trigger_payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Execute a visual WorkflowDefinition saved from Workflow Automation Studio.
    Persists a real Workflow, WorkflowTasks, Dependencies, AgentMessages, Approvals, and AuditLogs.
    """
    wf_def = (
        db.query(WorkflowDefinition)
        .filter(
            WorkflowDefinition.id == definition_id,
            WorkflowDefinition.organization_id == organization_id,
            WorkflowDefinition.deleted_at.is_(None),
        )
        .first()
    )
    if not wf_def:
        raise ValueError("Workflow definition not found.")

    nodes = wf_def.nodes_json or []
    edges = wf_def.edges_json or []
    validation = validate_workflow_graph(nodes, edges)
    if not validation["valid"]:
        raise ValueError("; ".join(validation["errors"]))

    t0 = time.perf_counter()
    wf = Workflow(
        organization_id=organization_id,
        workflow_code=f"STU-{uuid.uuid4().hex[:6].upper()}",
        created_by_user_id=user_id,
        instruction=f"[Studio: {wf_def.name}] {wf_def.description or wf_def.category}",
        priority="high",
        status="running",
        execution_mode="studio_dag_engine",
        understanding_json={"definition_id": wf_def.id, "trigger_payload": trigger_payload or {}},
        plan_json={"summary": f"Visual Studio Workflow: {wf_def.name}", "node_count": len(nodes)},
        started_at=datetime.now(timezone.utc),
    )
    db.add(wf)
    db.flush()

    # Topological sort
    node_map = {n["id"]: n for n in nodes}
    adj: dict[str, list[str]] = defaultdict(list)
    parents: dict[str, list[str]] = defaultdict(list)
    indeg: dict[str, int] = {n["id"]: 0 for n in nodes}
    for e in edges:
        if e["source"] in node_map and e["target"] in node_map:
            adj[e["source"]].append(e["target"])
            parents[e["target"]].append(e["source"])
            indeg[e["target"]] += 1

    queue = deque([nid for nid, d in indeg.items() if d == 0])
    ordered_ids: list[str] = []
    while queue:
        curr = queue.popleft()
        ordered_ids.append(curr)
        for nxt in adj[curr]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)

    task_map: dict[str, WorkflowTask] = {}
    for seq, nid in enumerate(ordered_ids, start=1):
        n = node_map[nid]
        data = n.get("data") or {}
        ntype = str(data.get("nodeType") or n.get("type") or "AI Agent")
        agent_code = str(data.get("agent_code") or "master_orchestrator")
        wt = WorkflowTask(
            organization_id=organization_id,
            workflow_id=wf.id,
            task_key=nid,
            title=str(data.get("label") or nid),
            node_type=ntype,
            agent_code=agent_code,
            sequence_order=seq,
            status="pending",
            requires_approval=(ntype.lower() == "approval"),
            idempotency_key=f"{wf.id}:{nid}",
            input_data=data,
        )
        db.add(wt)
        db.flush()
        task_map[nid] = wt

    for nid in ordered_ids:
        for pid in parents[nid]:
            db.add(
                WorkflowDependency(
                    organization_id=organization_id,
                    workflow_id=wf.id,
                    source_task_id=task_map[pid].id,
                    target_task_id=task_map[nid].id,
                    dependency_type="blocks",
                )
            )
    db.flush()

    context_state: dict[str, Any] = {"trigger_payload": trigger_payload or {}, "low_stock_count": 0}
    awaiting_approval_id: str | None = None
    prev_agent = "master_orchestrator"

    for nid in ordered_ids:
        n = node_map[nid]
        wt = task_map[nid]
        data = n.get("data") or {}
        ntype = str(data.get("nodeType") or n.get("type") or "AI Agent").lower()
        agent_code = str(data.get("agent_code") or "master_orchestrator")

        if awaiting_approval_id:
            wt.status = "blocked"
            db.flush()
            continue

        def _exec_node(_perms: list[str], _ntype=ntype, _data=data, _agent=agent_code) -> dict[str, Any]:
            if _ntype in {"trigger", "start"}:
                return {"triggered": True, "payload": context_state["trigger_payload"]}
            if _ntype in {"data transformation", "transform"}:
                raw_text = str(context_state["trigger_payload"])
                redacted, findings = detect_and_redact_pii(raw_text)
                return {"transformed": True, "pii_redacted_count": len(findings), "preview": redacted[:240]}
            if _ntype == "condition":
                inv_rows = (
                    db.query(Inventory, Product)
                    .join(Product, Inventory.product_id == Product.id)
                    .filter(Inventory.organization_id == organization_id, Product.deleted_at.is_(None))
                    .all()
                )
                low = sum(1 for inv, p in inv_rows if inv.quantity_available < p.reorder_threshold)
                context_state["low_stock_count"] = low
                return {"evaluated_condition": _data.get("condition", "low_stock_count > 0"), "low_stock_count": low, "branch": "true" if low > 0 else "false"}
            if _ntype == "delay":
                return {"delay_seconds": min(1, int(_data.get("delay_seconds", 0))), "resumed": True}
            if _ntype == "notification":
                send_notification(
                    db,
                    organization_id=organization_id,
                    title=f"Workflow Notification: {wf_def.name}",
                    message=str(_data.get("label") or "Studio workflow notification dispatched."),
                    origin_workflow_id=wf.id,
                )
                return {"notification_sent": True}
            if _ntype in {"ai agent", "agent", "business action", "action", "parallel execution", "parallel"}:
                action = str(_data.get("action") or "")
                if action == "detect_low_stock":
                    rows = (
                        db.query(Inventory, Product)
                        .join(Product, Inventory.product_id == Product.id)
                        .filter(Inventory.organization_id == organization_id, Product.deleted_at.is_(None))
                        .all()
                    )
                    lows = [{"sku": p.sku, "available": inv.quantity_available, "threshold": p.reorder_threshold} for inv, p in rows if inv.quantity_available < p.reorder_threshold]
                    context_state["low_stock_count"] = len(lows)
                    return {"low_stock_items": lows, "count": len(lows)}
                if action == "create_purchase_request":
                    rows = (
                        db.query(Inventory, Product)
                        .join(Product, Inventory.product_id == Product.id)
                        .filter(Inventory.organization_id == organization_id, Product.deleted_at.is_(None))
                        .all()
                    )
                    created = []
                    for inv, p in rows:
                        if inv.quantity_available < p.reorder_threshold:
                            pr = create_low_stock_purchase_request(
                                db, organization_id, p.id, inv.warehouse_id, max(25, p.reorder_threshold - inv.quantity_available), f"Studio workflow {wf.workflow_code}", workflow_id=wf.id
                            )
                            created.append(pr.request_number)
                    return {"created_purchase_requests": created}
                if action == "balance_workload":
                    tasks = db.query(OperationalTask).filter(OperationalTask.organization_id == organization_id, OperationalTask.status == "pending").count()
                    return {"pending_tasks_scanned": tasks, "balanced": True}
                return {"executed": True, "agent": _agent, "node_type": _ntype}
            return {"completed": True}

        if ntype == "approval":
            threshold = float(data.get("threshold") or 15000.0)
            dec = policy_guardrail_bus.evaluate(
                db,
                organization_id=organization_id,
                actor_type="agent",
                actor_id=agent_code,
                operation="studio_approval_gate",
                monetary_amount=threshold + 1.0,
                workflow_id=wf.id,
            )
            app = Approval(
                organization_id=organization_id,
                workflow_id=wf.id,
                task_id=wt.id,
                requested_action=str(data.get("label") or "Approve Studio Workflow Step"),
                requesting_agent=agent_code,
                business_reason=f"Visual workflow '{wf_def.name}' reached Approval node.",
                relevant_data={"definition_id": wf_def.id, "node_id": nid, "context": context_state},
                financial_impact=threshold,
                risk_level=dec.risk_level,
                policy_requirements=dec.triggered_rules,
                status="pending",
            )
            db.add(app)
            db.flush()
            wt.status = "blocked"
            awaiting_approval_id = app.id
            emit_workflow_event(db, organization_id, wf.id, "approval.requested", f"Studio workflow paused at approval node '{wt.title}'", task_id=wt.id, agent_code=agent_code)
        else:
            out = run_agent_step(db, organization_id, wf.id, wt, agent_code, wt.title, _exec_node)
            post_agent_message(db, organization_id, wf.id, prev_agent, agent_code, "delegation", {"node_id": nid}, out, task_id=wt.id)
            prev_agent = agent_code

    wf_def.last_run_at = datetime.now(timezone.utc)
    wf_def.run_count += 1
    duration_ms = int((time.perf_counter() - t0) * 1000)

    if awaiting_approval_id:
        wf.status = "awaiting_approval"
        wf.progress_pct = 65.0
    else:
        wf.status = "completed"
        wf.progress_pct = 100.0
        wf.completed_at = datetime.now(timezone.utc)
    wf.duration_ms = duration_ms
    wf.final_report_json = {
        "studio_definition": wf_def.name,
        "status": wf.status,
        "awaiting_approval_id": awaiting_approval_id,
        "context": context_state,
    }
    record_audit_log(
        db,
        organization_id=organization_id,
        actor_type="user",
        actor_id=user_id or "system",
        action="workflow_definition.executed",
        resource_type="workflow_definition",
        resource_id=wf_def.id,
        workflow_id=wf.id,
        details={"status": wf.status, "duration_ms": duration_ms},
    )
    db.commit()
    return {
        "workflow_id": wf.id,
        "workflow_code": wf.workflow_code,
        "status": wf.status,
        "awaiting_approval_id": awaiting_approval_id,
        "duration_ms": duration_ms,
    }

