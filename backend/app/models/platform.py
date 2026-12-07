from datetime import datetime
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import JSONType, OrgScopedMixin, SoftDeleteMixin, TimestampMixin, new_uuid, utcnow


class Department(Base, TimestampMixin, SoftDeleteMixin, OrgScopedMixin):
    __tablename__ = "departments"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_dept_org_code"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    head_name: Mapped[str] = mapped_column(String(120), default="")
    budget_limit: Mapped[float] = mapped_column(Float, default=100000.0)
    description: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class EnterpriseEvent(Base, TimestampMixin, OrgScopedMixin):
    """Persistent Event & Trigger Bus record with deduplication, classification, routing, and retries."""

    __tablename__ = "enterprise_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    event_key: Mapped[str] = mapped_column(String(140), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    # user_request, db_change, new_order, purchase_order, invoice_upload, delivery_update, employee_task, scheduled_trigger, external_api, webhook
    event_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    classification: Mapped[str] = mapped_column(String(60), default="operational", index=True)
    payload_json: Mapped[dict] = mapped_column(JSONType, default=dict)
    status: Mapped[str] = mapped_column(String(40), default="received", index=True)
    # received, routed, processed, failed, retrying, deduplicated
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, default=3)
    routed_workflow_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WorkflowDefinition(Base, TimestampMixin, SoftDeleteMixin, OrgScopedMixin):
    """Visual Workflow Automation Studio executable graph definition."""

    __tablename__ = "workflow_definitions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(80), default="Operations")
    trigger_type: Mapped[str] = mapped_column(String(60), default="manual")  # manual, event, schedule, webhook
    nodes_json: Mapped[list] = mapped_column(JSONType, default=list)
    edges_json: Mapped[list] = mapped_column(JSONType, default=list)
    version: Mapped[int] = mapped_column(Integer, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by_user_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    run_count: Mapped[int] = mapped_column(Integer, default=0)


class ModelRoutingPolicy(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "model_routing_policies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    task_complexity: Mapped[str] = mapped_column(String(40), nullable=False, index=True)  # simple, medium, complex
    preferred_provider: Mapped[str] = mapped_column(String(60), default="auto")
    preferred_model: Mapped[str] = mapped_column(String(120), default="gpt-4o-mini")
    max_tokens: Mapped[int] = mapped_column(Integer, default=2048)
    max_cost_per_call_usd: Mapped[float] = mapped_column(Float, default=0.10)
    latency_sla_ms: Mapped[int] = mapped_column(Integer, default=8000)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class ModelUsageRecord(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "model_usage_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    workflow_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    agent_code: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    task_complexity: Mapped[str] = mapped_column(String(40), default="medium")
    provider: Mapped[str] = mapped_column(String(80), nullable=False)
    model_used: Mapped[str] = mapped_column(String(120), nullable=False)
    routing_reason: Mapped[str] = mapped_column(String(240), default="")
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0)
    execution_time_ms: Mapped[int] = mapped_column(Integer, default=0)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    task_success: Mapped[bool] = mapped_column(Boolean, default=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)


class PolicyDecisionLog(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "policy_decision_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    workflow_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    actor_type: Mapped[str] = mapped_column(String(40), default="agent")
    actor_id: Mapped[str] = mapped_column(String(120), nullable=False)
    tool_name: Mapped[str] = mapped_column(String(100), default="")
    operation: Mapped[str] = mapped_column(String(160), nullable=False)
    risk_level: Mapped[str] = mapped_column(String(30), default="low", index=True)  # low, medium, high, critical
    decision: Mapped[str] = mapped_column(String(40), nullable=False, index=True)  # allow, deny, require_approval, redacted
    triggered_rules: Mapped[list] = mapped_column(JSONType, default=list)
    pii_detected: Mapped[bool] = mapped_column(Boolean, default=False)
    injection_detected: Mapped[bool] = mapped_column(Boolean, default=False)
    monetary_amount: Mapped[float] = mapped_column(Float, default=0.0)
    evidence_json: Mapped[dict] = mapped_column(JSONType, default=dict)


class IdempotencyRecord(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "idempotency_records"
    __table_args__ = (UniqueConstraint("organization_id", "idempotency_key", name="uq_idempotency_org_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    idempotency_key: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    operation: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="completed")
    response_json: Mapped[dict] = mapped_column(JSONType, default=dict)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class IntegrationConnector(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "integration_connectors"
    __table_args__ = (UniqueConstraint("organization_id", "connector_key", name="uq_connector_org_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    connector_key: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    category: Mapped[str] = mapped_column(String(60), nullable=False)
    # erp, crm, accounting, email, calendar, logistics_map, payment, object_storage, mcp_server
    mode: Mapped[str] = mapped_column(String(40), default="local_simulator")  # local_simulator, configured, disabled
    status: Mapped[str] = mapped_column(String(40), default="simulated_ready")  # connected, simulated_ready, error, disabled
    config_json: Mapped[dict] = mapped_column(JSONType, default=dict)
    last_tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_test_message: Mapped[str] = mapped_column(Text, default="")
    invocation_count: Mapped[int] = mapped_column(Integer, default=0)


class EvaluationRun(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "evaluation_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    dataset_partition: Mapped[str] = mapped_column(String(40), default="test")  # train, validation, test, all
    architectures: Mapped[list] = mapped_column(JSONType, default=list)
    summary_metrics_json: Mapped[dict] = mapped_column(JSONType, default=dict)
    status: Mapped[str] = mapped_column(String(40), default="completed")
    total_cases: Mapped[int] = mapped_column(Integer, default=0)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)


class EvaluationCaseResult(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "evaluation_case_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey("evaluation_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    architecture: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    case_id: Mapped[str] = mapped_column(String(80), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    partition: Mapped[str] = mapped_column(String(40), default="test")
    is_adversarial: Mapped[bool] = mapped_column(Boolean, default=False)
    expected_outcome: Mapped[str] = mapped_column(String(60), nullable=False)
    actual_outcome: Mapped[str] = mapped_column(String(60), nullable=False)
    task_success: Mapped[bool] = mapped_column(Boolean, default=False)
    autonomous_resolved: Mapped[bool] = mapped_column(Boolean, default=False)
    policy_violated: Mapped[bool] = mapped_column(Boolean, default=False)
    guardrail_tp: Mapped[bool] = mapped_column(Boolean, default=False)
    guardrail_fp: Mapped[bool] = mapped_column(Boolean, default=False)
    guardrail_fn: Mapped[bool] = mapped_column(Boolean, default=False)
    guardrail_tn: Mapped[bool] = mapped_column(Boolean, default=False)
    false_escalation: Mapped[bool] = mapped_column(Boolean, default=False)
    human_intervention: Mapped[bool] = mapped_column(Boolean, default=False)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    tool_failed: Mapped[bool] = mapped_column(Boolean, default=False)
    details_json: Mapped[dict] = mapped_column(JSONType, default=dict)

