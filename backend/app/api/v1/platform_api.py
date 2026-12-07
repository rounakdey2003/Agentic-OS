from __future__ import annotations

import uuid
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import CurrentUserContext, get_current_user, require_permission
from app.business.audit_service import record_audit_log
from app.core.bootstrap import bootstrap_organization
from app.core.database import get_db
from app.core.demo_seed import seed_extended_demo_records
from app.core.security import create_access_token
from app.events.trigger_bus import _serialize_event, ingest_enterprise_event, retry_enterprise_event
from app.integrations.adapters import get_mcp_tool_manifest, simulate_logistics_route, test_connector
from app.memory.qdrant_adapter import qdrant_adapter
from app.models import (
    Agent,
    AgentExecution,
    AgentMessage,
    Approval,
    AuditLog,
    Customer,
    EnterpriseEvent,
    IntegrationConnector,
    KnowledgeDocument,
    ModelRoutingPolicy,
    ModelUsageRecord,
    Order,
    Organization,
    PolicyDecisionLog,
    Product,
    User,
    Workflow,
    WorkflowCheckpoint,
    WorkflowDefinition,
    WorkflowMemory,
)
from app.orchestration.executive_intelligence import answer_executive_query
from app.orchestration.studio_executor import execute_workflow_definition, validate_workflow_graph

router = APIRouter(tags=["Agentic OS Platform, Studio, Events, Audit & Integrations"])


class EventIngestRequest(BaseModel):
    source: str = Field(default="external_api")
    event_type: str
    event_key: str | None = None
    payload: dict = Field(default_factory=dict)
    auto_route: bool = True


class WorkflowDefCreate(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    description: str = ""
    category: str = "Operations"
    trigger_type: str = "manual"
    nodes: list[dict] = Field(default_factory=list)
    edges: list[dict] = Field(default_factory=list)


class WorkflowDefExecute(BaseModel):
    trigger_payload: dict = Field(default_factory=dict)


class ExecutiveQueryRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)


class AgentCreateRequest(BaseModel):
    code: str = Field(min_length=2, max_length=60)
    name: str = Field(min_length=2, max_length=120)
    department: str = "Operations"
    responsibility: str
    capabilities: list[str] = Field(default_factory=list)
    allowed_tools: list[str] = Field(default_factory=list)
    permissions_scope: list[str] = Field(default_factory=lambda: ["workflow:read"])
    routing_tier: str = "balanced"
    model_name: str = "gpt-4o-mini"
    system_instructions: str = ""


class AgentUpdateRequest(BaseModel):
    name: str | None = None
    department: str | None = None
    responsibility: str | None = None
    capabilities: list[str] | None = None
    allowed_tools: list[str] | None = None
    permissions_scope: list[str] | None = None
    routing_tier: str | None = None
    model_name: str | None = None
    system_instructions: str | None = None
    is_active: bool | None = None


class RoutingPolicyUpdate(BaseModel):
    preferred_provider: str | None = None
    preferred_model: str | None = None
    max_tokens: int | None = None
    max_cost_per_call_usd: float | None = None
    is_active: bool | None = None


class ConnectorConfigUpdate(BaseModel):
    mode: str = Field(pattern="^(local_simulator|configured|disabled)$")
    config_json: dict = Field(default_factory=dict)


class RouteSimulateRequest(BaseModel):
    origin: str = "Central Warehouse"
    destination: str = "Client Dock"
    units: int = Field(default=25, ge=1)


# ---------------- EVENTS & TRIGGER BUS ----------------
@router.get("/events")
def list_events(
    status: str | None = None,
    source: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    current_user: CurrentUserContext = Depends(require_permission("workflow:read")),
    db: Session = Depends(get_db),
):
    q = db.query(EnterpriseEvent).filter(EnterpriseEvent.organization_id == current_user.organization_id)
    if status and status != "all":
        q = q.filter(EnterpriseEvent.status == status)
    if source and source != "all":
        q = q.filter(EnterpriseEvent.source == source)
    items = q.order_by(EnterpriseEvent.created_at.desc()).limit(limit).all()
    return {"items": [_serialize_event(e) for e in items], "total": len(items)}


@router.post("/events/ingest")
def ingest_event(
    payload: EventIngestRequest,
    current_user: CurrentUserContext = Depends(require_permission("command:execute")),
    db: Session = Depends(get_db),
):
    res = ingest_enterprise_event(
        db=db,
        organization_id=current_user.organization_id,
        source=payload.source,
        event_type=payload.event_type,
        payload=payload.payload,
        event_key=payload.event_key,
        auto_route=payload.auto_route,
    )
    db.commit()
    return res


@router.post("/events/webhook/{source}")
def ingest_webhook_event(
    source: str,
    payload: dict,
    current_user: CurrentUserContext = Depends(require_permission("command:execute")),
    db: Session = Depends(get_db),
):
    res = ingest_enterprise_event(
        db=db,
        organization_id=current_user.organization_id,
        source="webhook",
        event_type=f"webhook.{source}",
        payload=payload,
        auto_route=True,
    )
    db.commit()
    return res


@router.post("/events/{event_id}/retry")
def retry_event(
    event_id: str,
    current_user: CurrentUserContext = Depends(require_permission("workflow:manage")),
    db: Session = Depends(get_db),
):
    try:
        ev = retry_enterprise_event(db, current_user.organization_id, event_id)
        db.commit()
        return ev
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ---------------- VISUAL WORKFLOW STUDIO ----------------
@router.get("/workflow-definitions")
def list_workflow_definitions(
    current_user: CurrentUserContext = Depends(require_permission("workflow:read")),
    db: Session = Depends(get_db),
):
    items = (
        db.query(WorkflowDefinition)
        .filter(
            WorkflowDefinition.organization_id == current_user.organization_id,
            WorkflowDefinition.deleted_at.is_(None),
        )
        .order_by(WorkflowDefinition.updated_at.desc())
        .all()
    )
    return {
        "items": [
            {
                "id": d.id,
                "name": d.name,
                "description": d.description,
                "category": d.category,
                "trigger_type": d.trigger_type,
                "nodes": d.nodes_json,
                "edges": d.edges_json,
                "version": d.version,
                "is_active": d.is_active,
                "run_count": d.run_count,
                "last_run_at": d.last_run_at.isoformat() if d.last_run_at else None,
                "created_at": d.created_at.isoformat(),
            }
            for d in items
        ]
    }


@router.post("/workflow-definitions/validate")
def validate_workflow_definition(
    payload: WorkflowDefCreate,
    current_user: CurrentUserContext = Depends(require_permission("workflow:read")),
):
    return validate_workflow_graph(payload.nodes, payload.edges)


@router.post("/workflow-definitions")
def create_workflow_definition(
    payload: WorkflowDefCreate,
    current_user: CurrentUserContext = Depends(require_permission("workflow:manage")),
    db: Session = Depends(get_db),
):
    val = validate_workflow_graph(payload.nodes, payload.edges)
    if not val["valid"]:
        raise HTTPException(status_code=400, detail="; ".join(val["errors"]))
    d = WorkflowDefinition(
        organization_id=current_user.organization_id,
        name=payload.name,
        description=payload.description,
        category=payload.category,
        trigger_type=payload.trigger_type,
        nodes_json=payload.nodes,
        edges_json=payload.edges,
        created_by_user_id=current_user.id,
    )
    db.add(d)
    record_audit_log(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=current_user.email,
        action="workflow_definition.created",
        resource_type="workflow_definition",
        resource_id=d.id,
        details={"name": d.name, "node_count": len(payload.nodes)},
    )
    db.commit()
    return {"id": d.id, "name": d.name, "validation": val}


@router.put("/workflow-definitions/{definition_id}")
def update_workflow_definition(
    definition_id: str,
    payload: WorkflowDefCreate,
    current_user: CurrentUserContext = Depends(require_permission("workflow:manage")),
    db: Session = Depends(get_db),
):
    d = (
        db.query(WorkflowDefinition)
        .filter(
            WorkflowDefinition.id == definition_id,
            WorkflowDefinition.organization_id == current_user.organization_id,
            WorkflowDefinition.deleted_at.is_(None),
        )
        .first()
    )
    if not d:
        raise HTTPException(status_code=404, detail="Workflow definition not found.")
    val = validate_workflow_graph(payload.nodes, payload.edges)
    if not val["valid"]:
        raise HTTPException(status_code=400, detail="; ".join(val["errors"]))
    d.name = payload.name
    d.description = payload.description
    d.category = payload.category
    d.trigger_type = payload.trigger_type
    d.nodes_json = payload.nodes
    d.edges_json = payload.edges
    d.version += 1
    db.commit()
    return {"id": d.id, "version": d.version, "validation": val}


@router.post("/workflow-definitions/{definition_id}/execute")
def run_workflow_definition(
    definition_id: str,
    payload: WorkflowDefExecute,
    current_user: CurrentUserContext = Depends(require_permission("command:execute")),
    db: Session = Depends(get_db),
):
    try:
        return execute_workflow_definition(
            db=db,
            organization_id=current_user.organization_id,
            definition_id=definition_id,
            user_id=current_user.id,
            trigger_payload=payload.trigger_payload,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ---------------- EXECUTIVE INTELLIGENCE AGENT ----------------
@router.post("/executive/query")
def executive_query(
    payload: ExecutiveQueryRequest,
    current_user: CurrentUserContext = Depends(require_permission("workflow:read")),
    db: Session = Depends(get_db),
):
    return answer_executive_query(
        db=db,
        organization_id=current_user.organization_id,
        question=payload.question,
        user_id=current_user.email,
    )


# ---------------- AI AGENT STUDIO CONFIG ----------------
@router.post("/agents")
def create_custom_agent(
    payload: AgentCreateRequest,
    current_user: CurrentUserContext = Depends(require_permission("agents:manage")),
    db: Session = Depends(get_db),
):
    existing = (
        db.query(Agent)
        .filter(Agent.organization_id == current_user.organization_id, Agent.code == payload.code)
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="Agent code already exists in this organization.")
    ag = Agent(
        organization_id=current_user.organization_id,
        code=payload.code,
        name=payload.name,
        department=payload.department,
        responsibility=payload.responsibility,
        capabilities=payload.capabilities,
        allowed_tools=payload.allowed_tools,
        permissions_scope=payload.permissions_scope,
        routing_tier=payload.routing_tier,
        model_name=payload.model_name,
        system_instructions=payload.system_instructions,
        status="idle",
    )
    db.add(ag)
    record_audit_log(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=current_user.email,
        action="agent.created",
        resource_type="agent",
        resource_id=ag.id,
        details={"code": ag.code, "department": ag.department},
    )
    db.commit()
    return {"id": ag.id, "code": ag.code, "name": ag.name}


@router.patch("/agents/{agent_id}")
def update_agent_config(
    agent_id: str,
    payload: AgentUpdateRequest,
    current_user: CurrentUserContext = Depends(require_permission("agents:manage")),
    db: Session = Depends(get_db),
):
    ag = (
        db.query(Agent)
        .filter(Agent.id == agent_id, Agent.organization_id == current_user.organization_id)
        .first()
    )
    if not ag:
        raise HTTPException(status_code=404, detail="Agent not found.")
    for field in (
        "name",
        "department",
        "responsibility",
        "capabilities",
        "allowed_tools",
        "permissions_scope",
        "routing_tier",
        "model_name",
        "system_instructions",
        "is_active",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(ag, field, val)
    record_audit_log(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=current_user.email,
        action="agent.updated",
        resource_type="agent",
        resource_id=ag.id,
        details={"code": ag.code, "routing_tier": ag.routing_tier, "model_name": ag.model_name},
    )
    db.commit()
    return {"id": ag.id, "code": ag.code, "name": ag.name, "routing_tier": ag.routing_tier, "model_name": ag.model_name}


# ---------------- AUDIT, SECURITY, MEMORY & MODEL ROUTING ----------------
@router.get("/audit/overview")
def get_audit_and_security_overview(
    limit: int = Query(default=60, ge=1, le=200),
    current_user: CurrentUserContext = Depends(require_permission("audit:read")),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    audits = (
        db.query(AuditLog)
        .filter(AuditLog.organization_id == org_id)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
        .all()
    )
    guardrails = (
        db.query(PolicyDecisionLog)
        .filter(PolicyDecisionLog.organization_id == org_id)
        .order_by(PolicyDecisionLog.created_at.desc())
        .limit(limit)
        .all()
    )
    executions = (
        db.query(AgentExecution)
        .filter(AgentExecution.organization_id == org_id)
        .order_by(AgentExecution.created_at.desc())
        .limit(40)
        .all()
    )
    model_usage = (
        db.query(ModelUsageRecord)
        .filter(ModelUsageRecord.organization_id == org_id)
        .order_by(ModelUsageRecord.created_at.desc())
        .limit(50)
        .all()
    )
    routing_policies = (
        db.query(ModelRoutingPolicy)
        .filter(ModelRoutingPolicy.organization_id == org_id)
        .all()
    )
    total_cost = sum(m.estimated_cost_usd for m in model_usage)
    total_tokens = sum(m.total_tokens for m in model_usage)

    return {
        "summary": {
            "total_audit_logs": db.query(AuditLog).filter(AuditLog.organization_id == org_id).count(),
            "guardrail_blocks": db.query(PolicyDecisionLog).filter(PolicyDecisionLog.organization_id == org_id, PolicyDecisionLog.decision == "deny").count(),
            "pii_redactions": db.query(PolicyDecisionLog).filter(PolicyDecisionLog.organization_id == org_id, PolicyDecisionLog.pii_detected.is_(True)).count(),
            "injection_blocks": db.query(PolicyDecisionLog).filter(PolicyDecisionLog.organization_id == org_id, PolicyDecisionLog.injection_detected.is_(True)).count(),
            "measured_model_calls": len(model_usage),
            "measured_tokens": total_tokens,
            "measured_cost_usd": round(total_cost, 6),
        },
        "audit_logs": [
            {
                "id": a.id,
                "actor_type": a.actor_type,
                "actor_id": a.actor_id,
                "action": a.action,
                "resource_type": a.resource_type,
                "resource_id": a.resource_id,
                "workflow_id": a.workflow_id,
                "details": a.details_json,
                "created_at": a.created_at.isoformat(),
            }
            for a in audits
        ],
        "policy_decisions": [
            {
                "id": g.id,
                "actor_id": g.actor_id,
                "tool_name": g.tool_name,
                "operation": g.operation,
                "risk_level": g.risk_level,
                "decision": g.decision,
                "triggered_rules": g.triggered_rules,
                "pii_detected": g.pii_detected,
                "injection_detected": g.injection_detected,
                "monetary_amount": g.monetary_amount,
                "evidence": g.evidence_json,
                "created_at": g.created_at.isoformat(),
            }
            for g in guardrails
        ],
        "agent_executions": [
            {
                "id": ex.id,
                "agent_code": ex.agent_code,
                "workflow_id": ex.workflow_id,
                "status": ex.status,
                "tools_invoked": ex.tools_invoked,
                "duration_ms": ex.duration_ms,
                "error_message": ex.error_message,
                "created_at": ex.created_at.isoformat(),
            }
            for ex in executions
        ],
        "model_usage": [
            {
                "id": m.id,
                "agent_code": m.agent_code,
                "task_complexity": m.task_complexity,
                "provider": m.provider,
                "model_used": m.model_used,
                "routing_reason": m.routing_reason,
                "total_tokens": m.total_tokens,
                "execution_time_ms": m.execution_time_ms,
                "estimated_cost_usd": m.estimated_cost_usd,
                "task_success": m.task_success,
                "created_at": m.created_at.isoformat(),
            }
            for m in model_usage
        ],
        "routing_policies": [
            {
                "id": rp.id,
                "name": rp.name,
                "task_complexity": rp.task_complexity,
                "preferred_provider": rp.preferred_provider,
                "preferred_model": rp.preferred_model,
                "max_tokens": rp.max_tokens,
                "max_cost_per_call_usd": rp.max_cost_per_call_usd,
                "latency_sla_ms": rp.latency_sla_ms,
                "is_active": rp.is_active,
            }
            for rp in routing_policies
        ],
    }


@router.patch("/model-routing/{policy_id}")
def update_routing_policy(
    policy_id: str,
    payload: RoutingPolicyUpdate,
    current_user: CurrentUserContext = Depends(require_permission("admin:manage")),
    db: Session = Depends(get_db),
):
    rp = (
        db.query(ModelRoutingPolicy)
        .filter(ModelRoutingPolicy.id == policy_id, ModelRoutingPolicy.organization_id == current_user.organization_id)
        .first()
    )
    if not rp:
        raise HTTPException(status_code=404, detail="Routing policy not found.")
    for f in ("preferred_provider", "preferred_model", "max_tokens", "max_cost_per_call_usd", "is_active"):
        v = getattr(payload, f)
        if v is not None:
            setattr(rp, f, v)
    db.commit()
    return {"id": rp.id, "preferred_model": rp.preferred_model, "is_active": rp.is_active}


@router.get("/memory/layers")
def get_memory_layers(
    current_user: CurrentUserContext = Depends(require_permission("workflow:read")),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    checkpoints = (
        db.query(WorkflowCheckpoint)
        .filter(WorkflowCheckpoint.organization_id == org_id)
        .order_by(WorkflowCheckpoint.created_at.desc())
        .limit(15)
        .all()
    )
    episodes = (
        db.query(WorkflowMemory)
        .filter(WorkflowMemory.organization_id == org_id)
        .order_by(WorkflowMemory.created_at.desc())
        .limit(15)
        .all()
    )
    docs_count = db.query(KnowledgeDocument).filter(KnowledgeDocument.organization_id == org_id, KnowledgeDocument.deleted_at.is_(None)).count()
    return {
        "working_memory": [
            {"id": c.id, "workflow_id": c.workflow_id, "step_name": c.step_name, "checkpoint_index": c.checkpoint_index, "created_at": c.created_at.isoformat()}
            for c in checkpoints
        ],
        "episodic_memory": [
            {"id": m.id, "workflow_id": m.workflow_id, "summary": m.summary, "lessons_learned": m.lessons_learned, "created_at": m.created_at.isoformat()}
            for m in episodes
        ],
        "semantic_memory": {
            "documents_count": docs_count,
            "vector_backend": qdrant_adapter.health_check(),
        },
    }


# ---------------- INTEGRATIONS & MCP ----------------
@router.get("/integrations")
def list_integrations(
    current_user: CurrentUserContext = Depends(require_permission("workflow:read")),
    db: Session = Depends(get_db),
):
    bootstrap_organization(db, current_user.organization_id)
    db.commit()
    conns = (
        db.query(IntegrationConnector)
        .filter(IntegrationConnector.organization_id == current_user.organization_id)
        .order_by(IntegrationConnector.category.asc())
        .all()
    )
    return {
        "connectors": [
            {
                "id": c.id,
                "connector_key": c.connector_key,
                "name": c.name,
                "category": c.category,
                "mode": c.mode,
                "status": c.status,
                "config": c.config_json,
                "last_tested_at": c.last_tested_at.isoformat() if c.last_tested_at else None,
                "last_test_message": c.last_test_message,
                "invocation_count": c.invocation_count,
            }
            for c in conns
        ],
        "mcp_manifest": get_mcp_tool_manifest(),
    }


@router.patch("/integrations/{connector_key}")
def update_integration(
    connector_key: str,
    payload: ConnectorConfigUpdate,
    current_user: CurrentUserContext = Depends(require_permission("integrations:manage")),
    db: Session = Depends(get_db),
):
    c = (
        db.query(IntegrationConnector)
        .filter(
            IntegrationConnector.organization_id == current_user.organization_id,
            IntegrationConnector.connector_key == connector_key,
        )
        .first()
    )
    if not c:
        raise HTTPException(status_code=404, detail="Connector not found.")
    c.mode = payload.mode
    c.config_json = payload.config_json
    db.commit()
    return test_connector(db, current_user.organization_id, connector_key)


@router.post("/integrations/{connector_key}/test")
def run_connector_test(
    connector_key: str,
    current_user: CurrentUserContext = Depends(require_permission("workflow:read")),
    db: Session = Depends(get_db),
):
    try:
        return test_connector(db, current_user.organization_id, connector_key)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/integrations/logistics/simulate-route")
def simulate_route(
    payload: RouteSimulateRequest,
    current_user: CurrentUserContext = Depends(require_permission("logistics:read")),
):
    return simulate_logistics_route(payload.origin, payload.destination, payload.units)


# ---------------- DEMO MODE, GLOBAL SEARCH, MULTI-ORG ----------------
@router.get("/demo/status")
def get_demo_status(
    current_user: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = db.query(Organization).filter(Organization.id == current_user.organization_id).first()
    demo_mode = bool((org.settings_json or {}).get("demo_mode")) if org else False
    return {"demo_mode": demo_mode, "organization_name": org.name if org else ""}


@router.post("/demo/seed")
def trigger_demo_seed(
    current_user: CurrentUserContext = Depends(require_permission("admin:manage")),
    db: Session = Depends(get_db),
):
    counts = seed_extended_demo_records(db, current_user.organization_id, current_user.id)
    record_audit_log(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=current_user.email,
        action="demo.seeded",
        resource_type="organization",
        resource_id=current_user.organization_id,
        details=counts,
    )
    db.commit()
    return {"status": "demo_mode_enabled", "inserted": counts}


@router.get("/search/global")
def global_search(
    q: str = Query(min_length=1, max_length=120),
    current_user: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    like = f"%{q.strip()}%"
    workflows = (
        db.query(Workflow)
        .filter(Workflow.organization_id == org_id, (Workflow.workflow_code.ilike(like)) | (Workflow.instruction.ilike(like)))
        .limit(5)
        .all()
    )
    customers = (
        db.query(Customer)
        .filter(Customer.organization_id == org_id, Customer.deleted_at.is_(None), (Customer.name.ilike(like)) | (Customer.company.ilike(like)))
        .limit(5)
        .all()
    )
    products = (
        db.query(Product)
        .filter(Product.organization_id == org_id, Product.deleted_at.is_(None), (Product.name.ilike(like)) | (Product.sku.ilike(like)))
        .limit(5)
        .all()
    )
    agents = (
        db.query(Agent)
        .filter(Agent.organization_id == org_id, (Agent.name.ilike(like)) | (Agent.code.ilike(like)))
        .limit(5)
        .all()
    )
    docs = (
        db.query(KnowledgeDocument)
        .filter(KnowledgeDocument.organization_id == org_id, KnowledgeDocument.deleted_at.is_(None), KnowledgeDocument.title.ilike(like))
        .limit(5)
        .all()
    )
    return {
        "results": [
            *[{"type": "workflow", "id": w.id, "title": w.workflow_code, "subtitle": w.instruction[:80], "href": f"/workflows/{w.id}"} for w in workflows],
            *[{"type": "customer", "id": c.id, "title": c.company or c.name, "subtitle": c.email, "href": f"/customers/{c.id}"} for c in customers],
            *[{"type": "product", "id": p.id, "title": f"{p.sku} — {p.name}", "subtitle": p.category, "href": f"/inventory/{p.id}"} for p in products],
            *[{"type": "agent", "id": a.id, "title": a.name, "subtitle": a.department, "href": f"/agents/{a.id}"} for a in agents],
            *[{"type": "knowledge", "id": d.id, "title": d.title, "subtitle": d.category, "href": "/knowledge"} for d in docs],
        ]
    }


@router.get("/organizations/mine")
def list_organizations(
    current_user: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    orgs = db.query(Organization).filter(Organization.deleted_at.is_(None)).all()
    return {
        "current_organization_id": current_user.organization_id,
        "organizations": [
            {"id": o.id, "name": o.name, "slug": o.slug, "currency": o.currency, "demo_mode": bool((o.settings_json or {}).get("demo_mode"))}
            for o in orgs
            if o.id == current_user.organization_id or "admin:manage" in current_user.permissions
        ],
    }

