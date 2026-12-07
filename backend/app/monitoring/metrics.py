from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import (
    Agent,
    Approval,
    EnterpriseEvent,
    ModelUsageRecord,
    PolicyDecisionLog,
    Workflow,
)


def render_prometheus_metrics(db: Session) -> str:
    """Render live Prometheus exposition metrics directly from database state."""
    wf_total = db.query(Workflow).count()
    wf_completed = db.query(Workflow).filter(Workflow.status == "completed").count()
    wf_failed = db.query(Workflow).filter(Workflow.status == "failed").count()
    pending_approvals = db.query(Approval).filter(Approval.status == "pending").count()
    active_agents = db.query(Agent).filter(Agent.status.in_(["thinking", "planning", "working"])).count()
    events_total = db.query(EnterpriseEvent).count()
    guardrail_denies = db.query(PolicyDecisionLog).filter(PolicyDecisionLog.decision == "deny").count()
    model_calls = db.query(ModelUsageRecord).count()

    lines = [
        "# HELP agentic_os_workflows_total Total workflows created",
        "# TYPE agentic_os_workflows_total counter",
        f"agentic_os_workflows_total {wf_total}",
        "# HELP agentic_os_workflows_completed_total Total completed workflows",
        "# TYPE agentic_os_workflows_completed_total counter",
        f"agentic_os_workflows_completed_total {wf_completed}",
        "# HELP agentic_os_workflows_failed_total Total failed workflows",
        "# TYPE agentic_os_workflows_failed_total counter",
        f"agentic_os_workflows_failed_total {wf_failed}",
        "# HELP agentic_os_pending_approvals Current pending human approvals",
        "# TYPE agentic_os_pending_approvals gauge",
        f"agentic_os_pending_approvals {pending_approvals}",
        "# HELP agentic_os_active_agents Currently working AI agents",
        "# TYPE agentic_os_active_agents gauge",
        f"agentic_os_active_agents {active_agents}",
        "# HELP agentic_os_events_total Total enterprise events ingested",
        "# TYPE agentic_os_events_total counter",
        f"agentic_os_events_total {events_total}",
        "# HELP agentic_os_guardrail_denies_total Total guardrail policy blocks",
        "# TYPE agentic_os_guardrail_denies_total counter",
        f"agentic_os_guardrail_denies_total {guardrail_denies}",
        "# HELP agentic_os_model_invocations_total Total routed model invocations",
        "# TYPE agentic_os_model_invocations_total counter",
        f"agentic_os_model_invocations_total {model_calls}",
    ]
    return "\n".join(lines) + "\n"

