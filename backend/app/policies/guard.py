from __future__ import annotations

from dataclasses import dataclass
from sqlalchemy.orm import Session

from app.guardrails.bus import (
    detect_and_redact_pii,
    policy_guardrail_bus,
    scan_prompt_injection,
)


@dataclass
class PolicyEvaluationResult:
    requires_approval: bool
    risk_level: str
    triggered_policies: list[str]
    reasons: list[str]


def sanitize_and_check_instruction(instruction: str) -> tuple[str, list[str]]:
    """
    Protect against prompt injection and unauthorized SQL/shell payloads in natural-language commands.
    Also applies PII redaction on sensitive credentials/identifiers.
    Returns (cleaned_instruction, detected_threats).
    """
    cleaned = " ".join((instruction or "").strip().split())
    threats = scan_prompt_injection(cleaned)
    if not threats:
        cleaned, _ = detect_and_redact_pii(cleaned)
    return cleaned, threats


def evaluate_operation_policies(
    db: Session,
    organization_id: str,
    estimated_cost: float,
    customer_count: int,
    total_units: int,
    max_assigned_workload_pct: float = 0.0,
    workflow_id: str | None = None,
    operation: str = "coordinated_operation",
) -> PolicyEvaluationResult:
    """Evaluate proposed operation parameters through the Policy Guardrail Bus."""
    decision = policy_guardrail_bus.evaluate(
        db=db,
        organization_id=organization_id,
        actor_type="agent",
        actor_id="compliance_policy",
        operation=operation,
        monetary_amount=estimated_cost,
        customer_count=customer_count,
        total_units=total_units,
        max_assigned_workload_pct=max_assigned_workload_pct,
        workflow_id=workflow_id,
    )
    return PolicyEvaluationResult(
        requires_approval=decision.requires_approval,
        risk_level=decision.risk_level,
        triggered_policies=decision.triggered_rules,
        reasons=decision.reasons,
    )


def validate_tool_permission(agent_permissions: list[str], required_permission: str) -> bool:
    if not required_permission:
        return True
    return required_permission in agent_permissions or "admin:manage" in agent_permissions
