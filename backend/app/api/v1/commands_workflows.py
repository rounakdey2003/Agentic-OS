from __future__ import annotations

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.runtime import emit_workflow_event
from app.api.deps import CurrentUserContext, get_current_user, require_permission
from app.business.audit_service import record_audit_log
from app.core.database import get_db
from app.core.pdf import generate_workflow_report_pdf
from app.models.business import Customer, Inventory, Warehouse
from app.models.ai import (
    Agent,
    AgentExecution,
    AgentMessage,
    AgentTool,
    Approval,
    Workflow,
    WorkflowCheckpoint,
    WorkflowDependency,
    WorkflowEvent,
    WorkflowTask,
)
from app.orchestration.engine import (
    cancel_workflow_with_compensation,
    create_and_plan_workflow,
    execute_approved_workflow,
    terminate_and_purge_workflow,
)
from app.workers.dispatcher import dispatch_workflow_execution

router = APIRouter(tags=["Commands, Workflows, Agents & Approvals"])


class CommandRequest(BaseModel):
    instruction: str = Field(min_length=8, max_length=3000)
    priority: str = Field(default="high")
    auto_approve: bool = Field(default=False)


class ApprovalDecisionRequest(BaseModel):
    decision: str = Field(pattern="^(approved|rejected|changes_requested)$")
    notes: str = Field(default="", max_length=1000)


def _serialize_workflow(wf: Workflow) -> dict:
    return {
        "id": wf.id,
        "workflow_code": wf.workflow_code,
        "instruction": wf.instruction,
        "priority": wf.priority,
        "status": wf.status,
        "execution_mode": wf.execution_mode,
        "fallback_reason": wf.fallback_reason,
        "progress_pct": wf.progress_pct,
        "duration_ms": wf.duration_ms,
        "error_message": wf.error_message,
        "understanding": wf.understanding_json,
        "plan": wf.plan_json,
        "final_report": wf.final_report_json,
        "started_at": wf.started_at.isoformat() if wf.started_at else None,
        "completed_at": wf.completed_at.isoformat() if wf.completed_at else None,
        "created_at": wf.created_at.isoformat(),
    }


@router.get("/commands/examples")
def get_command_examples(
    current_user: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    wh = (
        db.query(Warehouse)
        .filter(Warehouse.organization_id == org_id, Warehouse.deleted_at.is_(None), Warehouse.status == "active")
        .first()
    )
    cust_count = (
        db.query(Customer)
        .filter(Customer.organization_id == org_id, Customer.deleted_at.is_(None), Customer.status == "active")
        .count()
    )
    invs = db.query(Inventory).filter(Inventory.organization_id == org_id).all()
    max_avail = max((i.quantity_available for i in invs), default=0)

    loc_phrase = f"from our {wh.city} warehouse " if (wh and wh.city) else "from our warehouse "
    safe_clients = min(cust_count, 20) if cust_count > 0 else 5
    safe_units = min(max_avail, 100) if max_avail > 0 else 25
    express_clients = min(cust_count, 3) if cust_count > 0 else 2
    express_units = min(max_avail, 15) if max_avail > 0 else 10

    scenarios = [
        {
            "id": "full_dispatch",
            "category": "Logistics & Fleet",
            "portfolio": "W3",
            "title": "Full Multi-Department Dispatch",
            "prompt": (
                f"Tomorrow, deliver {safe_units} products {loc_phrase}to {safe_clients} clients. "
                "Assign suitable vehicles and drivers, allocate employees, organize delivery schedules, "
                "calculate transportation expenses, generate receipts, and notify every client."
            ),
        },
        {
            "id": "express_today",
            "category": "Logistics & Fleet",
            "portfolio": "W3",
            "title": "Same-Day Express Fulfillment",
            "prompt": (
                f"Today, deliver {express_units} products {loc_phrase}to {express_clients} clients. "
                "Assign an available vehicle and driver, allocate logistics staff, organize delivery schedules, "
                "calculate transportation expenses, generate receipts, and notify clients."
            ),
        },
        {
            "id": "fleet_replan",
            "category": "Logistics & Fleet",
            "portfolio": "W3",
            "title": "High-Volume Fleet Replan (HITL)",
            "prompt": (
                f"Tomorrow, deliver {max(safe_units, 120)} products {loc_phrase}to {max(safe_clients, 10)} clients. "
                "Check fleet capacity and replan multi-wave trips if required, allocate employees, "
                "calculate estimated transportation expenses, generate receipts, and notify every client."
            ),
        },
        {
            "id": "scheduled_batch",
            "category": "Logistics & Fleet",
            "portfolio": "W3",
            "title": "Scheduled Batch & Receipts",
            "prompt": (
                f"Next week, prepare {safe_units} products {loc_phrase}for {safe_clients} clients. "
                "Verify stock availability, reserve inventory, assign vehicles and drivers, organize schedules, "
                "generate itemized receipts, and prepare customer notifications."
            ),
        },
        {
            "id": "low_stock_p2p",
            "category": "Procurement & Inventory",
            "portfolio": "W1",
            "title": "Auto-Replenish Low-Stock SKUs",
            "prompt": (
                "Inspect inventory levels across all warehouses, identify SKUs below reorder threshold, "
                "evaluate supplier reliability, create purchase requisitions, and prepare purchase orders."
            ),
        },
        {
            "id": "itsm_iam_triage",
            "category": "ITSM & Workforce",
            "portfolio": "W2",
            "title": "ITSM Triage & Workforce Balance",
            "prompt": (
                "Analyze open ITSM incidents and employee utilization across departments, assign available staff "
                "under the 85% workload cap, and escalate privileged IAM access changes for approval."
            ),
        },
        {
            "id": "hr_onboarding_wave",
            "category": "ITSM & Workforce",
            "portfolio": "W4",
            "title": "Employee Onboarding Provisioning",
            "prompt": (
                "Coordinate new hire onboarding across HR, IT, and Finance: verify equipment allocation, "
                "schedule orientation tasks, validate payroll setup, and gate admin IAM permissions."
            ),
        },
        {
            "id": "clm_finance_audit",
            "category": "Compliance & Finance",
            "portfolio": "W6",
            "title": "Contract Risk & Finance Audit",
            "prompt": (
                "Audit department budgets against recent transportation expenses, flag high-risk vendor contracts "
                "exceeding policy thresholds under SOP-CLM-v2.4, and route approvals to the controller."
            ),
        },
    ]
    return {"scenarios": scenarios, "examples": [s["prompt"] for s in scenarios]}


@router.get("/commands/history")
def get_command_history(
    limit: int = Query(default=20, ge=1, le=100),
    current_user: CurrentUserContext = Depends(require_permission("workflow:read")),
    db: Session = Depends(get_db),
):
    wfs = (
        db.query(Workflow)
        .filter(Workflow.organization_id == current_user.organization_id)
        .order_by(Workflow.created_at.desc())
        .limit(limit)
        .all()
    )
    return {"items": [_serialize_workflow(w) for w in wfs]}


@router.post("/commands")
def submit_command(
    payload: CommandRequest,
    current_user: CurrentUserContext = Depends(require_permission("command:execute")),
    db: Session = Depends(get_db),
):
    try:
        wf = create_and_plan_workflow(
            db=db,
            organization_id=current_user.organization_id,
            user_id=current_user.id,
            instruction=payload.instruction,
            priority=payload.priority,
            auto_approve=payload.auto_approve,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return get_workflow_detail(wf.id, current_user=current_user, db=db)


@router.get("/workflows")
def list_workflows(
    status: str | None = None,
    priority: str | None = None,
    search: str | None = None,
    current_user: CurrentUserContext = Depends(require_permission("workflow:read")),
    db: Session = Depends(get_db),
):
    q = db.query(Workflow).filter(Workflow.organization_id == current_user.organization_id)
    if status and status != "all":
        q = q.filter(Workflow.status == status)
    if priority and priority != "all":
        q = q.filter(Workflow.priority == priority)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter((Workflow.instruction.ilike(like)) | (Workflow.workflow_code.ilike(like)))
    items = q.order_by(Workflow.created_at.desc()).all()
    return {"items": [_serialize_workflow(w) for w in items], "total": len(items)}


@router.get("/workflows/{workflow_id}")
def get_workflow_detail(
    workflow_id: str,
    current_user: CurrentUserContext = Depends(require_permission("workflow:read")),
    db: Session = Depends(get_db),
):
    wf = (
        db.query(Workflow)
        .filter(Workflow.id == workflow_id, Workflow.organization_id == current_user.organization_id)
        .first()
    )
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found.")

    tasks = (
        db.query(WorkflowTask)
        .filter(WorkflowTask.workflow_id == wf.id)
        .order_by(WorkflowTask.sequence_order.asc())
        .all()
    )
    deps = db.query(WorkflowDependency).filter(WorkflowDependency.workflow_id == wf.id).all()
    messages = (
        db.query(AgentMessage)
        .filter(AgentMessage.workflow_id == wf.id)
        .order_by(AgentMessage.created_at.asc())
        .all()
    )
    events = (
        db.query(WorkflowEvent)
        .filter(WorkflowEvent.workflow_id == wf.id)
        .order_by(WorkflowEvent.created_at.asc())
        .all()
    )
    approvals = db.query(Approval).filter(Approval.workflow_id == wf.id).all()
    checkpoints = (
        db.query(WorkflowCheckpoint)
        .filter(WorkflowCheckpoint.workflow_id == wf.id)
        .order_by(WorkflowCheckpoint.checkpoint_index.asc())
        .all()
    )

    return {
        "workflow": _serialize_workflow(wf),
        "tasks": [
            {
                "id": t.id,
                "task_key": t.task_key,
                "title": t.title,
                "node_type": t.node_type,
                "agent_code": t.agent_code,
                "sequence_order": t.sequence_order,
                "status": t.status,
                "requires_approval": t.requires_approval,
                "retry_count": t.retry_count,
                "duration_ms": t.duration_ms,
                "input_data": t.input_data,
                "output_data": t.output_data,
                "error_details": t.error_details,
                "started_at": t.started_at.isoformat() if t.started_at else None,
                "completed_at": t.completed_at.isoformat() if t.completed_at else None,
            }
            for t in tasks
        ],
        "dependencies": [
            {
                "id": d.id,
                "source_task_id": d.source_task_id,
                "target_task_id": d.target_task_id,
                "dependency_type": d.dependency_type,
            }
            for d in deps
        ],
        "messages": [
            {
                "id": m.id,
                "sender_agent": m.sender_agent,
                "recipient_agent": m.recipient_agent,
                "message_type": m.message_type,
                "input_data": m.input_data,
                "output_data": m.output_data,
                "status": m.status,
                "correlation_id": m.correlation_id,
                "timestamp": m.created_at.isoformat(),
            }
            for m in messages
        ],
        "events": [
            {
                "id": e.id,
                "event_type": e.event_type,
                "agent_code": e.agent_code,
                "message": e.message,
                "payload": e.payload_json,
                "created_at": e.created_at.isoformat(),
            }
            for e in events
        ],
        "approvals": [
            {
                "id": a.id,
                "requested_action": a.requested_action,
                "requesting_agent": a.requesting_agent,
                "business_reason": a.business_reason,
                "relevant_data": a.relevant_data,
                "financial_impact": a.financial_impact,
                "risk_level": a.risk_level,
                "policy_requirements": a.policy_requirements,
                "status": a.status,
                "decision_notes": a.decision_notes,
                "decided_at": a.decided_at.isoformat() if a.decided_at else None,
            }
            for a in approvals
        ],
        "checkpoints": [
            {
                "id": c.id,
                "step_name": c.step_name,
                "checkpoint_index": c.checkpoint_index,
                "created_at": c.created_at.isoformat(),
            }
            for c in checkpoints
        ],
    }


@router.post("/workflows/{workflow_id}/execute")
def trigger_workflow_execution(
    workflow_id: str,
    run_async: bool = Query(default=False),
    current_user: CurrentUserContext = Depends(require_permission("workflow:manage")),
    db: Session = Depends(get_db),
):
    wf = (
        db.query(Workflow)
        .filter(Workflow.id == workflow_id, Workflow.organization_id == current_user.organization_id)
        .first()
    )
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found.")
    if wf.status == "completed":
        return get_workflow_detail(wf.id, current_user=current_user, db=db)
    if wf.status == "cancelled":
        raise HTTPException(status_code=400, detail="Cancelled workflow cannot be executed.")

    # Mark pending approvals as approved when operator triggers execution directly
    pending_aps = db.query(Approval).filter(Approval.workflow_id == wf.id, Approval.status == "pending").all()
    for ap in pending_aps:
        ap.status = "approved"
        ap.decided_by_user_id = current_user.id
        ap.decision_notes = "Authorized via Workflow Execution trigger."
        ap.decided_at = datetime.now(timezone.utc)

    record_audit_log(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=current_user.email,
        action="workflow.execution.authorized",
        resource_type="workflow",
        resource_id=wf.id,
        workflow_id=wf.id,
    )
    db.commit()

    if run_async:
        mode = dispatch_workflow_execution(wf.id, run_sync=False)
        return {"workflow_id": wf.id, "dispatched_via": mode, "status": "running"}

    execute_approved_workflow(db, wf.id)
    return get_workflow_detail(wf.id, current_user=current_user, db=db)


@router.post("/workflows/{workflow_id}/cancel")
def cancel_workflow(
    workflow_id: str,
    current_user: CurrentUserContext = Depends(require_permission("workflow:manage")),
    db: Session = Depends(get_db),
):
    try:
        wf = cancel_workflow_with_compensation(db, current_user.organization_id, workflow_id, current_user.email)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"workflow_id": wf.id, "status": wf.status}


@router.post("/workflows/{workflow_id}/terminate-purge")
def terminate_purge_workflow(
    workflow_id: str,
    current_user: CurrentUserContext = Depends(require_permission("workflow:manage")),
    db: Session = Depends(get_db),
):
    try:
        return terminate_and_purge_workflow(db, current_user.organization_id, workflow_id, current_user.email)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def _delete_workflow_records(db: Session, wf: Workflow) -> None:
    from app.models.knowledge import WorkflowMemory

    db.query(WorkflowDependency).filter(WorkflowDependency.workflow_id == wf.id).delete()
    db.query(AgentMessage).filter(AgentMessage.workflow_id == wf.id).delete()
    db.query(AgentExecution).filter(AgentExecution.workflow_id == wf.id).delete()
    db.query(WorkflowEvent).filter(WorkflowEvent.workflow_id == wf.id).delete()
    db.query(WorkflowCheckpoint).filter(WorkflowCheckpoint.workflow_id == wf.id).delete()
    db.query(Approval).filter(Approval.workflow_id == wf.id).delete()
    db.query(WorkflowMemory).filter(WorkflowMemory.workflow_id == wf.id).delete()
    db.query(WorkflowTask).filter(WorkflowTask.workflow_id == wf.id).delete()
    db.delete(wf)


@router.delete("/workflows/{workflow_id}")
def delete_workflow_history_item(
    workflow_id: str,
    current_user: CurrentUserContext = Depends(require_permission("workflow:manage")),
    db: Session = Depends(get_db),
):
    wf = (
        db.query(Workflow)
        .filter(Workflow.id == workflow_id, Workflow.organization_id == current_user.organization_id)
        .first()
    )
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found.")
    if wf.status in {"running", "replanning"}:
        raise HTTPException(status_code=400, detail="Cannot delete an actively running workflow; cancel it first.")

    if wf.status == "awaiting_approval":
        cancel_workflow_with_compensation(db, current_user.organization_id, wf.id, current_user.email)

    wf_code = wf.workflow_code
    _delete_workflow_records(db, wf)
    record_audit_log(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=current_user.email,
        action="workflow.history.deleted",
        resource_type="workflow",
        resource_id=workflow_id,
        details={"workflow_code": wf_code},
    )
    db.commit()
    return {"deleted": True, "workflow_id": workflow_id}


@router.delete("/commands/history")
def clear_command_history(
    current_user: CurrentUserContext = Depends(require_permission("workflow:manage")),
    db: Session = Depends(get_db),
):
    finished = (
        db.query(Workflow)
        .filter(
            Workflow.organization_id == current_user.organization_id,
            Workflow.status.in_(["completed", "failed", "cancelled", "planned", "draft"]),
        )
        .all()
    )
    removed_count = 0
    for wf in finished:
        _delete_workflow_records(db, wf)
        removed_count += 1
    record_audit_log(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=current_user.email,
        action="workflow.history.cleared",
        resource_type="workflow",
        details={"removed_count": removed_count},
    )
    db.commit()
    return {"deleted_count": removed_count}


@router.get("/workflows/{workflow_id}/report/pdf")
def download_workflow_report_pdf(
    workflow_id: str,
    current_user: CurrentUserContext = Depends(require_permission("workflow:read")),
    db: Session = Depends(get_db),
):
    wf = (
        db.query(Workflow)
        .filter(Workflow.id == workflow_id, Workflow.organization_id == current_user.organization_id)
        .first()
    )
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found.")
    tasks = (
        db.query(WorkflowTask)
        .filter(WorkflowTask.workflow_id == wf.id)
        .order_by(WorkflowTask.sequence_order.asc())
        .all()
    )
    report = wf.final_report_json or {}
    pdf_bytes = generate_workflow_report_pdf(
        {
            "workflow_id": wf.workflow_code,
            "status": wf.status,
            "execution_mode": wf.execution_mode,
            "summary": report.get("summary") or wf.instruction,
            "financial_impact_summary": f"Estimated Transport Cost: INR {report.get('financial_impact', {}).get('estimated_transport_cost_inr', 0):,.2f}",
            "tasks": [
                {
                    "title": t.title,
                    "agent_code": t.agent_code,
                    "status": t.status,
                    "duration_ms": t.duration_ms,
                    "output_summary": str(list((t.output_data or {}).keys())[:4]),
                }
                for t in tasks
            ],
        }
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{wf.workflow_code}_report.pdf"'},
    )


@router.get("/workflow-tasks")
def list_workflow_tasks(
    status: str | None = None,
    agent_code: str | None = None,
    search: str | None = None,
    current_user: CurrentUserContext = Depends(require_permission("workflow:read")),
    db: Session = Depends(get_db),
):
    q = db.query(WorkflowTask).filter(WorkflowTask.organization_id == current_user.organization_id)
    if status and status != "all":
        q = q.filter(WorkflowTask.status == status)
    if agent_code and agent_code != "all":
        q = q.filter(WorkflowTask.agent_code == agent_code)
    if search:
        q = q.filter(WorkflowTask.title.ilike(f"%{search.strip()}%"))
    tasks = q.order_by(WorkflowTask.created_at.desc()).limit(200).all()
    return {
        "items": [
            {
                "id": t.id,
                "workflow_id": t.workflow_id,
                "task_key": t.task_key,
                "title": t.title,
                "node_type": t.node_type,
                "agent_code": t.agent_code,
                "status": t.status,
                "retry_count": t.retry_count,
                "duration_ms": t.duration_ms,
                "error_details": t.error_details,
                "created_at": t.created_at.isoformat(),
            }
            for t in tasks
        ]
    }


@router.get("/agents")
def list_agents(
    current_user: CurrentUserContext = Depends(require_permission("agents:read")),
    db: Session = Depends(get_db),
):
    agents = (
        db.query(Agent)
        .filter(Agent.organization_id == current_user.organization_id)
        .order_by(Agent.name.asc())
        .all()
    )
    items = []
    for a in agents:
        rate = round((a.success_count / a.execution_count) * 100.0, 1) if a.execution_count else 100.0
        items.append(
            {
                "id": a.id,
                "code": a.code,
                "name": a.name,
                "department": getattr(a, "department", "Operations"),
                "icon": a.icon,
                "responsibility": a.responsibility,
                "capabilities": getattr(a, "capabilities", []) or [],
                "model_provider": getattr(a, "model_provider", "auto"),
                "model_name": getattr(a, "model_name", "gpt-4o-mini"),
                "routing_tier": getattr(a, "routing_tier", "balanced"),
                "system_instructions": getattr(a, "system_instructions", ""),
                "memory_access": getattr(a, "memory_access", ["working", "episodic", "semantic"]),
                "is_active": getattr(a, "is_active", True),
                "status": a.status,
                "current_task": a.current_task,
                "current_workflow_id": a.current_workflow_id,
                "last_execution_at": a.last_execution_at.isoformat() if a.last_execution_at else None,
                "execution_count": a.execution_count,
                "success_count": a.success_count,
                "error_count": a.error_count,
                "success_rate": rate,
                "allowed_tools": a.allowed_tools,
                "permissions_scope": a.permissions_scope,
            }
        )
    return {"items": items}


@router.get("/agents/{agent_id}")
def get_agent_detail(
    agent_id: str,
    current_user: CurrentUserContext = Depends(require_permission("agents:read")),
    db: Session = Depends(get_db),
):
    agent = (
        db.query(Agent)
        .filter(
            Agent.organization_id == current_user.organization_id,
            (Agent.id == agent_id) | (Agent.code == agent_id),
        )
        .first()
    )
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found.")

    tools = db.query(AgentTool).filter(AgentTool.agent_id == agent.id).all()
    execs = (
        db.query(AgentExecution)
        .filter(AgentExecution.organization_id == current_user.organization_id, AgentExecution.agent_code == agent.code)
        .order_by(AgentExecution.created_at.desc())
        .limit(40)
        .all()
    )
    messages = (
        db.query(AgentMessage)
        .filter(
            AgentMessage.organization_id == current_user.organization_id,
            (AgentMessage.sender_agent == agent.code) | (AgentMessage.recipient_agent == agent.code),
        )
        .order_by(AgentMessage.created_at.desc())
        .limit(30)
        .all()
    )
    rate = round((agent.success_count / agent.execution_count) * 100.0, 1) if agent.execution_count else 100.0
    return {
        "agent": {
            "id": agent.id,
            "code": agent.code,
            "name": agent.name,
            "department": getattr(agent, "department", "Operations"),
            "icon": agent.icon,
            "responsibility": agent.responsibility,
            "capabilities": getattr(agent, "capabilities", []) or [],
            "model_provider": getattr(agent, "model_provider", "auto"),
            "model_name": getattr(agent, "model_name", "gpt-4o-mini"),
            "routing_tier": getattr(agent, "routing_tier", "balanced"),
            "system_instructions": getattr(agent, "system_instructions", ""),
            "memory_access": getattr(agent, "memory_access", ["working", "episodic", "semantic"]),
            "is_active": getattr(agent, "is_active", True),
            "status": agent.status,
            "current_task": agent.current_task,
            "current_workflow_id": agent.current_workflow_id,
            "last_execution_at": agent.last_execution_at.isoformat() if agent.last_execution_at else None,
            "execution_count": agent.execution_count,
            "success_count": agent.success_count,
            "error_count": agent.error_count,
            "success_rate": rate,
            "allowed_tools": agent.allowed_tools,
            "permissions_scope": agent.permissions_scope,
        },
        "tools": [
            {
                "id": t.id,
                "tool_name": t.tool_name,
                "description": t.description,
                "permission_required": t.permission_required,
                "is_sensitive": t.is_sensitive,
                "mcp_compatible": t.mcp_compatible,
            }
            for t in tools
        ],
        "executions": [
            {
                "id": e.id,
                "workflow_id": e.workflow_id,
                "status": e.status,
                "tools_invoked": e.tools_invoked,
                "input_summary": e.input_summary,
                "output_summary": e.output_summary,
                "logs": e.logs,
                "duration_ms": e.duration_ms,
                "error_message": e.error_message,
                "created_at": e.created_at.isoformat(),
            }
            for e in execs
        ],
        "messages": [
            {
                "id": m.id,
                "workflow_id": m.workflow_id,
                "sender_agent": m.sender_agent,
                "recipient_agent": m.recipient_agent,
                "message_type": m.message_type,
                "status": m.status,
                "created_at": m.created_at.isoformat(),
            }
            for m in messages
        ],
    }


@router.get("/approvals")
def list_approvals(
    status: str | None = None,
    current_user: CurrentUserContext = Depends(require_permission("workflow:read")),
    db: Session = Depends(get_db),
):
    q = db.query(Approval).filter(Approval.organization_id == current_user.organization_id)
    if status and status != "all":
        q = q.filter(Approval.status == status)
    items = q.order_by(Approval.created_at.desc()).all()
    return {
        "items": [
            {
                "id": a.id,
                "workflow_id": a.workflow_id,
                "requested_action": a.requested_action,
                "requesting_agent": a.requesting_agent,
                "business_reason": a.business_reason,
                "relevant_data": a.relevant_data,
                "financial_impact": a.financial_impact,
                "risk_level": a.risk_level,
                "policy_requirements": a.policy_requirements,
                "status": a.status,
                "decision_notes": a.decision_notes,
                "decided_at": a.decided_at.isoformat() if a.decided_at else None,
                "created_at": a.created_at.isoformat(),
            }
            for a in items
        ]
    }


@router.post("/approvals/{approval_id}/decide")
def decide_approval(
    approval_id: str,
    payload: ApprovalDecisionRequest,
    current_user: CurrentUserContext = Depends(require_permission("approvals:decide")),
    db: Session = Depends(get_db),
):
    ap = (
        db.query(Approval)
        .filter(Approval.id == approval_id, Approval.organization_id == current_user.organization_id)
        .first()
    )
    if not ap:
        raise HTTPException(status_code=404, detail="Approval request not found.")
    if ap.status != "pending":
        raise HTTPException(status_code=400, detail=f"Approval is already '{ap.status}'.")

    ap.status = payload.decision
    ap.decided_by_user_id = current_user.id
    ap.decision_notes = payload.notes
    ap.decided_at = datetime.now(timezone.utc)

    record_audit_log(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=current_user.email,
        action=f"approval.{payload.decision}",
        resource_type="approval",
        resource_id=ap.id,
        workflow_id=ap.workflow_id,
        details={"notes": payload.notes, "financial_impact": ap.financial_impact},
    )

    wf = db.query(Workflow).filter(Workflow.id == ap.workflow_id).first()
    if payload.decision == "approved" and wf and wf.status == "awaiting_approval":
        emit_workflow_event(
            db,
            current_user.organization_id,
            wf.id,
            "approval.approved",
            f"Approved by {current_user.full_name}. Resuming workflow execution.",
            agent_code="compliance_policy",
        )
        db.commit()
        wf = execute_approved_workflow(db, wf.id)
        return {"approval_status": ap.status, "workflow_id": wf.id, "workflow_status": wf.status}

    if payload.decision in {"rejected", "changes_requested"} and wf:
        wf.status = "cancelled" if payload.decision == "rejected" else "planned"
        wf.error_message = payload.notes or f"Approval {payload.decision} by {current_user.full_name}."
        emit_workflow_event(
            db,
            current_user.organization_id,
            wf.id,
            f"approval.{payload.decision}",
            f"Human reviewer selected '{payload.decision}': {wf.error_message}",
            agent_code="compliance_policy",
        )

    db.commit()
    return {"approval_status": ap.status, "workflow_id": ap.workflow_id, "workflow_status": wf.status if wf else None}

