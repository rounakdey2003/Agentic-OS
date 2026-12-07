from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any
from sqlalchemy.orm import Session

from app.core.llm import get_llm_status
from app.models.ai import Agent
from app.models.platform import ModelRoutingPolicy, ModelUsageRecord


COMPLEXITY_GATE_THRESHOLD = 0.65

# Published per-1K token reference rates (USD) for transparent cost accounting
MODEL_RATE_CARD_PER_1K: dict[str, tuple[float, float]] = {
    "gpt-4o-mini": (0.00015, 0.00060),
    "openai/gpt-4o-mini": (0.00015, 0.00060),
    "gpt-4o": (0.00250, 0.01000),
    "openai/gpt-4o": (0.00250, 0.01000),
    "o3-mini": (0.00110, 0.00440),
    "deterministic-rule-parser-v1": (0.0, 0.0),
}


@dataclass
class RoutedModelChoice:
    provider: str
    model_name: str
    complexity: str
    routing_reason: str
    max_tokens: int
    complexity_score: float = 0.35
    model_tier: str = "SLM_FAST"


def score_step_complexity(
    step_label: str,
    requires_tools: bool = False,
    context_chars: int = 0,
    agent_tier: str = "medium",
) -> float:
    """
    Compute confidence-gated task complexity c(s_i) in [0.0, 1.0].
    c(s_i) < 0.65 routes to SLM_FAST; c(s_i) >= 0.65 routes to FRONTIER_REASONER.
    """
    score = 0.25 if agent_tier == "simple" else (0.72 if agent_tier == "complex" else 0.42)
    if requires_tools:
        score += 0.10
    if context_chars > 6000:
        score += 0.28
    elif context_chars > 2000:
        score += 0.14
    lower = (step_label or "").lower()
    if any(k in lower for k in ("legal", "clm", "liability", "plan", "replan", "root cause", "compliance", "dispute")):
        score += 0.20
    return round(max(0.0, min(1.0, score)), 4)


def select_model_for_task(
    db: Session,
    organization_id: str,
    agent_code: str,
    complexity: str = "medium",
    context_chars: int = 0,
    requires_tools: bool = False,
    complexity_score: float | None = None,
) -> RoutedModelChoice:
    """
    Route an agent task via confidence-gated tiered routing:
      c(s_i) < 0.65  -> SLM_FAST
      c(s_i) >= 0.65 -> FRONTIER_REASONER
    Respects organization ModelRoutingPolicy and active LLM mode.
    """
    c_score = (
        round(max(0.0, min(1.0, complexity_score)), 4)
        if complexity_score is not None
        else score_step_complexity("", requires_tools=requires_tools, context_chars=context_chars, agent_tier=complexity)
    )
    model_tier = "FRONTIER_REASONER" if c_score >= COMPLEXITY_GATE_THRESHOLD else "SLM_FAST"
    eff_complexity = "complex" if model_tier == "FRONTIER_REASONER" else ("simple" if c_score < 0.35 else "medium")
    if context_chars > 6000:
        eff_complexity = "complex"
        model_tier = "FRONTIER_REASONER"

    policy = (
        db.query(ModelRoutingPolicy)
        .filter(
            ModelRoutingPolicy.organization_id == organization_id,
            ModelRoutingPolicy.task_complexity == eff_complexity,
            ModelRoutingPolicy.is_active.is_(True),
        )
        .first()
    )
    agent = (
        db.query(Agent)
        .filter(Agent.organization_id == organization_id, Agent.code == agent_code)
        .first()
    )
    llm_status = get_llm_status()

    if llm_status.mode == "development_deterministic_adapter":
        return RoutedModelChoice(
            provider="development_deterministic_adapter",
            model_name="deterministic-rule-parser-v1",
            complexity=eff_complexity,
            routing_reason=f"Complexity c={c_score:.2f} ({model_tier}) routed to local deterministic adapter (no external LLM key).",
            max_tokens=policy.max_tokens if policy else 2048,
            complexity_score=c_score,
            model_tier=model_tier,
        )

    chosen_model = (
        (policy.preferred_model if policy else None)
        or (agent.model_name if agent and agent.model_name else None)
        or llm_status.model
    )
    chosen_provider = (
        (policy.preferred_provider if policy and policy.preferred_provider != "auto" else None)
        or llm_status.provider
    )
    return RoutedModelChoice(
        provider=chosen_provider,
        model_name=chosen_model,
        complexity=eff_complexity,
        routing_reason=f"Routed c={c_score:.2f} ({model_tier} / '{eff_complexity}') for {agent_code} via policy '{policy.name if policy else 'default'}'.",
        max_tokens=policy.max_tokens if policy else 2048,
        complexity_score=c_score,
        model_tier=model_tier,
    )


def estimate_tokens(text: str) -> int:
    return max(1, len(text or "") // 4)


def record_model_usage(
    db: Session,
    organization_id: str,
    agent_code: str,
    choice: RoutedModelChoice,
    prompt_text: str,
    completion_text: str,
    execution_time_ms: int,
    task_success: bool = True,
    retry_count: int = 0,
    workflow_id: str | None = None,
) -> ModelUsageRecord:
    p_tok = estimate_tokens(prompt_text)
    c_tok = estimate_tokens(completion_text)
    total = p_tok + c_tok
    in_rate, out_rate = MODEL_RATE_CARD_PER_1K.get(choice.model_name, (0.00015, 0.00060))
    if choice.provider == "development_deterministic_adapter":
        est_cost = 0.0
    else:
        est_cost = round((p_tok / 1000.0) * in_rate + (c_tok / 1000.0) * out_rate, 6)

    rec = ModelUsageRecord(
        organization_id=organization_id,
        workflow_id=workflow_id,
        agent_code=agent_code,
        task_complexity=choice.complexity,
        provider=choice.provider,
        model_used=choice.model_name,
        routing_reason=choice.routing_reason,
        prompt_tokens=p_tok,
        completion_tokens=c_tok,
        total_tokens=total,
        execution_time_ms=max(1, execution_time_ms),
        estimated_cost_usd=est_cost,
        task_success=task_success,
        retry_count=retry_count,
    )
    db.add(rec)
    db.flush()
    return rec

