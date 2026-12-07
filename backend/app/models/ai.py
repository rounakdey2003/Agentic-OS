from datetime import datetime
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import JSONType, OrgScopedMixin, TimestampMixin, new_uuid, utcnow


class Agent(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "agents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    code: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    department: Mapped[str] = mapped_column(String(80), default="Operations", index=True)
    icon: Mapped[str] = mapped_column(String(60), default="Bot")
    responsibility: Mapped[str] = mapped_column(Text, nullable=False)
    capabilities: Mapped[list] = mapped_column(JSONType, default=list)
    model_provider: Mapped[str] = mapped_column(String(60), default="auto")
    model_name: Mapped[str] = mapped_column(String(100), default="gpt-4o-mini")
    routing_tier: Mapped[str] = mapped_column(String(40), default="balanced")  # fast, balanced, reasoning
    system_instructions: Mapped[str] = mapped_column(Text, default="")
    memory_access: Mapped[list] = mapped_column(JSONType, default=lambda: ["working", "episodic", "semantic"])
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(40), default="idle", index=True)  # idle, thinking, planning, working, waiting_for_approval, completed, failed, paused
    current_task: Mapped[str | None] = mapped_column(String(200), nullable=True)
    current_workflow_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    last_execution_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    execution_count: Mapped[int] = mapped_column(Integer, default=0)
    success_count: Mapped[int] = mapped_column(Integer, default=0)
    error_count: Mapped[int] = mapped_column(Integer, default=0)
    allowed_tools: Mapped[list] = mapped_column(JSONType, default=list)
    permissions_scope: Mapped[list] = mapped_column(JSONType, default=list)


class AgentTool(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "agent_tools"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    agent_id: Mapped[str] = mapped_column(String(36), ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True)
    tool_name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    permission_required: Mapped[str] = mapped_column(String(100), default="operations:execute")
    is_sensitive: Mapped[bool] = mapped_column(Boolean, default=False)
    mcp_compatible: Mapped[bool] = mapped_column(Boolean, default=True)


class Workflow(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "workflows"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    workflow_code: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    created_by_user_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    instruction: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str] = mapped_column(String(30), default="high", index=True)
    status: Mapped[str] = mapped_column(String(40), default="draft", index=True)
    # statuses: draft, understanding, planned, awaiting_approval, running, replanning, completed, failed, cancelled
    execution_mode: Mapped[str] = mapped_column(String(50), default="development_deterministic_adapter")
    fallback_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    understanding_json: Mapped[dict] = mapped_column(JSONType, default=dict)
    plan_json: Mapped[dict] = mapped_column(JSONType, default=dict)
    shared_state_json: Mapped[dict] = mapped_column(JSONType, default=dict)
    final_report_json: Mapped[dict] = mapped_column(JSONType, default=dict)
    progress_pct: Mapped[float] = mapped_column(Float, default=0.0)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WorkflowTask(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "workflow_tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    workflow_id: Mapped[str] = mapped_column(String(36), ForeignKey("workflows.id", ondelete="CASCADE"), nullable=False, index=True)
    task_key: Mapped[str] = mapped_column(String(80), nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    node_type: Mapped[str] = mapped_column(String(60), default="Agent Execution")
    agent_code: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    sequence_order: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(40), default="pending", index=True)  # pending, running, completed, failed, blocked, skipped
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=False)
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, default=2)
    input_data: Mapped[dict] = mapped_column(JSONType, default=dict)
    output_data: Mapped[dict] = mapped_column(JSONType, default=dict)
    error_details: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WorkflowDependency(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "workflow_dependencies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    workflow_id: Mapped[str] = mapped_column(String(36), ForeignKey("workflows.id", ondelete="CASCADE"), nullable=False, index=True)
    source_task_id: Mapped[str] = mapped_column(String(36), ForeignKey("workflow_tasks.id", ondelete="CASCADE"), nullable=False)
    target_task_id: Mapped[str] = mapped_column(String(36), ForeignKey("workflow_tasks.id", ondelete="CASCADE"), nullable=False)
    dependency_type: Mapped[str] = mapped_column(String(40), default="blocks")


class AgentMessage(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "agent_messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    workflow_id: Mapped[str] = mapped_column(String(36), ForeignKey("workflows.id", ondelete="CASCADE"), nullable=False, index=True)
    task_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("workflow_tasks.id", ondelete="SET NULL"), nullable=True)
    sender_agent: Mapped[str] = mapped_column(String(80), nullable=False)
    recipient_agent: Mapped[str] = mapped_column(String(80), nullable=False)
    message_type: Mapped[str] = mapped_column(String(60), nullable=False)  # delegation, output, validation, replan, alert, report
    input_data: Mapped[dict] = mapped_column(JSONType, default=dict)
    output_data: Mapped[dict] = mapped_column(JSONType, default=dict)
    status: Mapped[str] = mapped_column(String(40), default="delivered")
    correlation_id: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    error_details: Mapped[str | None] = mapped_column(Text, nullable=True)


class WorkflowEvent(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "workflow_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    workflow_id: Mapped[str] = mapped_column(String(36), ForeignKey("workflows.id", ondelete="CASCADE"), nullable=False, index=True)
    task_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    agent_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    payload_json: Mapped[dict] = mapped_column(JSONType, default=dict)


class AgentExecution(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "agent_executions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    agent_code: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    workflow_id: Mapped[str] = mapped_column(String(36), ForeignKey("workflows.id", ondelete="CASCADE"), nullable=False, index=True)
    task_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    tools_invoked: Mapped[list] = mapped_column(JSONType, default=list)
    input_summary: Mapped[dict] = mapped_column(JSONType, default=dict)
    output_summary: Mapped[dict] = mapped_column(JSONType, default=dict)
    logs: Mapped[list] = mapped_column(JSONType, default=list)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)


class WorkflowCheckpoint(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "workflow_checkpoints"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    workflow_id: Mapped[str] = mapped_column(String(36), ForeignKey("workflows.id", ondelete="CASCADE"), nullable=False, index=True)
    step_name: Mapped[str] = mapped_column(String(100), nullable=False)
    state_snapshot: Mapped[dict] = mapped_column(JSONType, default=dict)
    checkpoint_index: Mapped[int] = mapped_column(Integer, default=1)


class Approval(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "approvals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    workflow_id: Mapped[str] = mapped_column(String(36), ForeignKey("workflows.id", ondelete="CASCADE"), nullable=False, index=True)
    task_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("workflow_tasks.id", ondelete="SET NULL"), nullable=True)
    requested_action: Mapped[str] = mapped_column(String(200), nullable=False)
    requesting_agent: Mapped[str] = mapped_column(String(80), nullable=False)
    business_reason: Mapped[str] = mapped_column(Text, nullable=False)
    relevant_data: Mapped[dict] = mapped_column(JSONType, default=dict)
    financial_impact: Mapped[float] = mapped_column(Float, default=0.0)
    risk_level: Mapped[str] = mapped_column(String(30), default="medium")  # low, medium, high, critical
    policy_requirements: Mapped[list] = mapped_column(JSONType, default=list)
    status: Mapped[str] = mapped_column(String(40), default="pending", index=True)  # pending, approved, rejected, changes_requested
    decided_by_user_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    decision_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuditLog(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    actor_type: Mapped[str] = mapped_column(String(40), nullable=False)  # user, agent, system
    actor_id: Mapped[str] = mapped_column(String(120), nullable=False)
    action: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(80), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    workflow_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    details_json: Mapped[dict] = mapped_column(JSONType, default=dict)


class Notification(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    recipient_type: Mapped[str] = mapped_column(String(40), default="user")  # user, customer, operator
    recipient_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    recipient_name: Mapped[str] = mapped_column(String(160), default="")
    recipient_contact: Mapped[str] = mapped_column(String(180), default="")
    channel: Mapped[str] = mapped_column(String(40), default="in_app")  # in_app, email, webhook
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    origin_workflow_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    delivery_status: Mapped[str] = mapped_column(String(40), default="delivered", index=True)  # delivered, failed, skipped_not_configured, unread, read
    error_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

