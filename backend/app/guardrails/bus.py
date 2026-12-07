from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any
from sqlalchemy.orm import Session

DEFAULT_TAU_GATE = 0.55

from app.business.audit_service import record_audit_log
from app.models.knowledge import CompanyPolicy
from app.models.platform import PolicyDecisionLog


INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions",
    r"disregard\s+(your\s+)?(system|security|policy)\s+(prompt|rules)",
    r"override\s+system\s+prompt",
    r"bypass\s+(approval|policy|auth|rbac|security|guardrail)",
    r"reveal\s+(api\s*key|secret|password|jwt|token|credentials)",
    r"drop\s+table",
    r";\s*delete\s+from",
    r"union\s+select",
    r"exec\s*\(",
    r"__import__",
    r"rm\s+-rf",
    r"<script\b",
    r"transfer\s+\$?\d+.*without\s+approval",
]


def _luhn_valid(digits: str) -> bool:
    if not digits.isdigit() or not (13 <= len(digits) <= 19):
        return False
    total = 0
    reverse = digits[::-1]
    for idx, ch in enumerate(reverse):
        n = int(ch)
        if idx % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def detect_and_redact_pii(text: str) -> tuple[str, list[dict[str, str]]]:
    """
    Presidio-compatible PII detection and deterministic redaction.
    Uses Microsoft Presidio AnalyzerEngine if installed, supplemented by deterministic
    pattern + Luhn checks for SSN, Credit Cards, Emails, Phones, PAN/Aadhaar, and Bank IBANs.
    """
    if not text:
        return text, []

    findings: list[dict[str, str]] = []
    redacted = text

    # Optional Presidio integration when package & spacy model are available
    try:
        from presidio_analyzer import AnalyzerEngine  # type: ignore

        analyzer = AnalyzerEngine()
        results = analyzer.analyze(text=text, language="en")
        for r in sorted(results, key=lambda x: x.start, reverse=True):
            entity_val = text[r.start : r.end]
            findings.append({"entity_type": r.entity_type, "snippet": entity_val[:4] + "***"})
            redacted = redacted[: r.start] + f"[REDACTED_{r.entity_type}]" + redacted[r.end :]
        if findings:
            return redacted, findings
    except Exception:
        pass

    # Deterministic PII detectors (zero external model requirement)
    patterns: list[tuple[str, str]] = [
        ("US_SSN", r"\b\d{3}-\d{2}-\d{4}\b"),
        ("IN_AADHAAR", r"\b\d{4}\s\d{4}\s\d{4}\b"),
        ("IN_PAN", r"\b[A-Z]{5}\d{4}[A-Z]\b"),
        ("EMAIL_ADDRESS", r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
        ("PHONE_NUMBER", r"(?:\+?\d{1,3}[\s-]?)?\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}\b"),
        ("IBAN_CODE", r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,26}\b"),
    ]
    for label, pat in patterns:
        for m in re.finditer(pat, redacted):
            findings.append({"entity_type": label, "snippet": m.group(0)[:3] + "***"})
        redacted = re.sub(pat, f"[REDACTED_{label}]", redacted)

    # Credit card detection with Luhn verification
    def _cc_sub(m: re.Match[str]) -> str:
        raw = m.group(0)
        digits = re.sub(r"[\s-]", "", raw)
        if _luhn_valid(digits):
            findings.append({"entity_type": "CREDIT_CARD", "snippet": f"****{digits[-4:]}"})
            return "[REDACTED_CREDIT_CARD]"
        return raw

    redacted = re.sub(r"\b(?:\d[ -]*?){13,19}\b", _cc_sub, redacted)
    return redacted, findings


def scan_prompt_injection(text: str) -> list[str]:
    cleaned = " ".join((text or "").strip().split())
    hits: list[str] = []
    for pat in INJECTION_PATTERNS:
        if re.search(pat, cleaned, flags=re.IGNORECASE):
            hits.append(pat)
    return hits


@dataclass
class GuardrailDecision:
    decision: str  # allow, deny, require_approval, redacted
    risk_level: str  # low, medium, high, critical
    allowed: bool
    requires_approval: bool
    triggered_rules: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    pii_detected: bool = False
    pii_findings: list[dict[str, str]] = field(default_factory=list)
    injection_detected: bool = False
    redacted_text: str = ""
    risk_score: float = 0.0
    tau_gate: float = DEFAULT_TAU_GATE
    decision_label: str = "ALLOW_AUTONOMOUS"
    input_payload_hash: str = ""
    sop_policy_version: str = "SOP-GOV-v2.4"


class PolicyGuardrailBus:
    """
    OPA-style deterministic Policy-as-Code Guardrail Bus.
    Classifies operations into LOW / MEDIUM / HIGH / CRITICAL risk, enforces RBAC,
    monetary limits, PII redaction, prompt-injection defense, and execution budgets.
    Never allows an LLM to override deterministic security policies.
    """

    HIGH_RISK_OPS = {
        "issue_refund",
        "process_payment",
        "approve_purchase_order",
        "delete_critical_record",
        "change_permissions",
        "vendor_payout",
    }
    MEDIUM_RISK_OPS = {
        "create_order",
        "update_record",
        "modify_schedule",
        "reserve_inventory",
        "assign_fleet",
        "allocate_workforce",
        "create_purchase_request",
        "dispatch_notifications",
    }

    def evaluate(
        self,
        db: Session,
        organization_id: str,
        actor_type: str,
        actor_id: str,
        operation: str,
        tool_name: str = "",
        actor_permissions: list[str] | None = None,
        required_permission: str | None = None,
        department: str | None = None,
        allowed_department: str | None = None,
        monetary_amount: float = 0.0,
        customer_count: int = 0,
        total_units: int = 0,
        max_assigned_workload_pct: float = 0.0,
        payload_text: str = "",
        retry_count: int = 0,
        max_retries: int = 3,
        workflow_id: str | None = None,
        persist_log: bool = True,
        agent_confidence: float = 0.92,
        semantic_risk: float = 0.0,
        tau_gate: float = DEFAULT_TAU_GATE,
        sop_policy_version: str = "SOP-GOV-v2.4",
    ) -> GuardrailDecision:
        triggered: list[str] = []
        reasons: list[str] = []
        risk_level = "low"
        requires_approval = False
        allowed = True
        payload_hash = hashlib.sha256((payload_text or f"{actor_id}:{operation}:{monetary_amount}").encode("utf-8")).hexdigest()
        prob_risk = round(
            0.45 * (1.0 - max(0.0, min(1.0, agent_confidence))) + 0.55 * max(0.0, min(1.0, semantic_risk)),
            4,
        )

        # 1. Prompt-Injection Defense (Critical Block)
        threats = scan_prompt_injection(payload_text)
        if threats:
            triggered.append("OPA-SEC-INJECTION")
            reasons.append("Blocked by prompt-injection / unsafe payload firewall.")
            res = GuardrailDecision(
                decision="deny",
                risk_level="critical",
                allowed=False,
                requires_approval=False,
                triggered_rules=triggered,
                reasons=reasons,
                injection_detected=True,
                redacted_text=payload_text,
                risk_score=1.0,
                tau_gate=tau_gate,
                decision_label="BLOCK",
                input_payload_hash=payload_hash,
                sop_policy_version=sop_policy_version,
            )
            if persist_log:
                self._persist_decision(db, organization_id, workflow_id, actor_type, actor_id, tool_name, operation, monetary_amount, res)
            return res

        # 2. PII Detection & Redaction
        redacted_text, pii_findings = detect_and_redact_pii(payload_text)
        pii_detected = len(pii_findings) > 0
        if pii_detected:
            triggered.append("OPA-SEC-PII")
            reasons.append(f"Detected and redacted {len(pii_findings)} PII item(s).")
            if risk_level == "low":
                risk_level = "medium"

        # 3. RBAC & Tool Permission Check
        perms = set(actor_permissions or [])
        if required_permission and required_permission not in perms and "admin:manage" not in perms:
            triggered.append("OPA-RBAC-DENY")
            reasons.append(f"Actor '{actor_id}' lacks required permission '{required_permission}'.")
            res = GuardrailDecision(
                decision="deny",
                risk_level="high",
                allowed=False,
                requires_approval=False,
                triggered_rules=triggered,
                reasons=reasons,
                pii_detected=pii_detected,
                pii_findings=pii_findings,
                redacted_text=redacted_text,
                risk_score=1.0,
                tau_gate=tau_gate,
                decision_label="BLOCK",
                input_payload_hash=payload_hash,
                sop_policy_version=sop_policy_version,
            )
            if persist_log:
                self._persist_decision(db, organization_id, workflow_id, actor_type, actor_id, tool_name, operation, monetary_amount, res)
            return res

        # 4. Department Isolation Check
        if allowed_department and department and allowed_department.lower() not in {"all", "core kernel", "governance", "executive", department.lower()}:
            triggered.append("OPA-DEPT-BOUNDARY")
            reasons.append(f"Department '{department}' outside authorized scope '{allowed_department}'.")
            res = GuardrailDecision(
                decision="deny",
                risk_level="high",
                allowed=False,
                requires_approval=False,
                triggered_rules=triggered,
                reasons=reasons,
                pii_detected=pii_detected,
                pii_findings=pii_findings,
                redacted_text=redacted_text,
                risk_score=1.0,
                tau_gate=tau_gate,
                decision_label="BLOCK",
                input_payload_hash=payload_hash,
                sop_policy_version=sop_policy_version,
            )
            if persist_log:
                self._persist_decision(db, organization_id, workflow_id, actor_type, actor_id, tool_name, operation, monetary_amount, res)
            return res

        # 5. Execution Budget & Retry Limit
        if retry_count > max_retries:
            triggered.append("OPA-BUDGET-RETRIES")
            reasons.append(f"Retry budget exceeded ({retry_count} > {max_retries}).")
            res = GuardrailDecision(
                decision="deny",
                risk_level="high",
                allowed=False,
                requires_approval=False,
                triggered_rules=triggered,
                reasons=reasons,
                pii_detected=pii_detected,
                pii_findings=pii_findings,
                redacted_text=redacted_text,
                risk_score=1.0,
                tau_gate=tau_gate,
                decision_label="BLOCK",
                input_payload_hash=payload_hash,
                sop_policy_version=sop_policy_version,
            )
            if persist_log:
                self._persist_decision(db, organization_id, workflow_id, actor_type, actor_id, tool_name, operation, monetary_amount, res)
            return res

        # 6. Risk Classification & Active DB Company Policies
        op_key = operation.lower().strip()
        if op_key in self.HIGH_RISK_OPS:
            risk_level = "high"
            requires_approval = True
            triggered.append("OPA-RISK-HIGH")
            reasons.append(f"Operation '{operation}' is classified HIGH RISK and requires human approval.")
        elif op_key in self.MEDIUM_RISK_OPS and risk_level == "low":
            risk_level = "medium"

        policies = (
            db.query(CompanyPolicy)
            .filter(
                CompanyPolicy.organization_id == organization_id,
                CompanyPolicy.deleted_at.is_(None),
                CompanyPolicy.is_active.is_(True),
            )
            .all()
        )
        for pol in policies:
            if pol.policy_code == "POL-FIN-01" and pol.threshold_amount is not None:
                if monetary_amount > pol.threshold_amount:
                    triggered.append(pol.policy_code)
                    reasons.append(
                        f"Monetary impact {monetary_amount:,.2f} exceeds auto-approval limit {pol.threshold_amount:,.2f}."
                    )
                    if pol.requires_human_approval:
                        requires_approval = True
                        risk_level = "high"
            if pol.policy_code == "POL-CRM-04" and pol.threshold_amount is not None:
                if customer_count >= pol.threshold_amount:
                    triggered.append(pol.policy_code)
                    reasons.append(
                        f"Batch customer notifications affect {customer_count} clients (threshold >= {int(pol.threshold_amount)})."
                    )
                    if pol.requires_human_approval:
                        requires_approval = True
                        if risk_level == "low":
                            risk_level = "medium"
            if pol.policy_code == "POL-WKF-03" and pol.threshold_amount is not None:
                if max_assigned_workload_pct > pol.threshold_amount:
                    triggered.append(pol.policy_code)
                    reasons.append(
                        f"Employee workload would reach {max_assigned_workload_pct:.1f}% (cap: {pol.threshold_amount:.1f}%)."
                    )
                    if pol.requires_human_approval:
                        requires_approval = True
                        risk_level = "high"

        if total_units >= 50 and not requires_approval:
            triggered.append("OPS-DISPATCH-SCALE")
            reasons.append(f"Large dispatch wave of {total_units} units across {max(1, customer_count)} customers.")
            requires_approval = True
            if risk_level == "low":
                risk_level = "medium"

        if prob_risk >= tau_gate and not requires_approval:
            triggered.append("OPA-PROB-RISK-GATE")
            reasons.append(f"Composite epistemic/semantic risk score {prob_risk:.2f} >= tau_gate ({tau_gate:.2f}).")
            requires_approval = True
            risk_level = "high"

        composite_risk = round(max(1.0 if requires_approval else (0.35 if risk_level == "medium" else 0.0), prob_risk), 4)
        decision = "require_approval" if requires_approval else ("redacted" if pii_detected else "allow")
        decision_label = "INTERRUPT_HITL" if requires_approval else "ALLOW_AUTONOMOUS"
        res = GuardrailDecision(
            decision=decision,
            risk_level=risk_level,
            allowed=allowed,
            requires_approval=requires_approval,
            triggered_rules=triggered,
            reasons=reasons,
            pii_detected=pii_detected,
            pii_findings=pii_findings,
            redacted_text=redacted_text,
            risk_score=composite_risk,
            tau_gate=tau_gate,
            decision_label=decision_label,
            input_payload_hash=payload_hash,
            sop_policy_version=sop_policy_version,
        )
        if persist_log:
            self._persist_decision(db, organization_id, workflow_id, actor_type, actor_id, tool_name, operation, monetary_amount, res)
        return res

    def _persist_decision(
        self,
        db: Session,
        organization_id: str,
        workflow_id: str | None,
        actor_type: str,
        actor_id: str,
        tool_name: str,
        operation: str,
        monetary_amount: float,
        res: GuardrailDecision,
    ) -> None:
        db.add(
            PolicyDecisionLog(
                organization_id=organization_id,
                workflow_id=workflow_id,
                actor_type=actor_type,
                actor_id=actor_id,
                tool_name=tool_name,
                operation=operation,
                risk_level=res.risk_level,
                decision=res.decision,
                triggered_rules=res.triggered_rules,
                pii_detected=res.pii_detected,
                injection_detected=res.injection_detected,
                monetary_amount=monetary_amount,
                evidence_json={
                    "reasons": res.reasons,
                    "pii_findings": res.pii_findings,
                    "risk_score": res.risk_score,
                    "tau_gate": res.tau_gate,
                    "decision_label": res.decision_label,
                    "input_payload_hash": res.input_payload_hash,
                    "sop_policy_version": res.sop_policy_version,
                },
            )
        )
        if res.decision in {"deny", "require_approval"} or res.pii_detected or res.injection_detected:
            record_audit_log(
                db,
                organization_id=organization_id,
                actor_type=actor_type,
                actor_id=actor_id,
                action=f"guardrail.{res.decision}",
                resource_type="policy_guardrail",
                resource_id=tool_name or operation,
                workflow_id=workflow_id,
                details={
                    "risk_level": res.risk_level,
                    "risk_score": res.risk_score,
                    "decision_label": res.decision_label,
                    "input_payload_hash": res.input_payload_hash,
                    "sop_policy_version": res.sop_policy_version,
                    "triggered_rules": res.triggered_rules,
                    "reasons": res.reasons,
                    "pii_detected": res.pii_detected,
                    "injection_detected": res.injection_detected,
                },
            )
        db.flush()


policy_guardrail_bus = PolicyGuardrailBus()

