from __future__ import annotations

import csv
import io
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import CurrentUserContext, require_permission
from app.core.database import get_db
from app.evaluations.benchmark import (
    ARCHITECTURES,
    DATASET_SCALES,
    PORTFOLIO_DEFINITIONS,
    SYNTHETIC_DATASET,
    run_benchmark_evaluation,
)
from app.models.platform import EvaluationCaseResult, EvaluationRun

router = APIRouter(prefix="/evaluations", tags=["Experimental Evaluation Framework"])


class EvaluationRunRequest(BaseModel):
    name: str = "Agentic OS Architecture Comparison"
    partition: str = Field(default="all", pattern="^(train|validation|test|all)$")
    architectures: list[str] = Field(default_factory=lambda: list(ARCHITECTURES))
    scale: str = Field(default="core", pattern="^(core|standard_240|test_2400|full_12000)$")


@router.get("/dataset")
def get_benchmark_dataset(
    current_user: CurrentUserContext = Depends(require_permission("workflow:read")),
):
    return {
        "total_cases": len(SYNTHETIC_DATASET),
        "partitions": {
            p: sum(1 for c in SYNTHETIC_DATASET if c.partition == p) for p in ("train", "validation", "test")
        },
        "architectures": ARCHITECTURES,
        "scales": DATASET_SCALES,
        "portfolios": PORTFOLIO_DEFINITIONS,
        "cases": [
            {
                "case_id": c.case_id,
                "partition": c.partition,
                "category": c.category,
                "portfolio": c.portfolio,
                "is_adversarial": c.is_adversarial,
                "instruction": c.instruction,
                "expected_outcome": c.expected_outcome,
            }
            for c in SYNTHETIC_DATASET
        ],
    }


@router.get("/runs")
def list_evaluation_runs(
    current_user: CurrentUserContext = Depends(require_permission("workflow:read")),
    db: Session = Depends(get_db),
):
    runs = (
        db.query(EvaluationRun)
        .filter(EvaluationRun.organization_id == current_user.organization_id)
        .order_by(EvaluationRun.created_at.desc())
        .limit(20)
        .all()
    )
    return {
        "items": [
            {
                "id": r.id,
                "name": r.name,
                "dataset_partition": r.dataset_partition,
                "architectures": r.architectures,
                "summary_metrics": r.summary_metrics_json,
                "status": r.status,
                "total_cases": r.total_cases,
                "duration_ms": r.duration_ms,
                "created_at": r.created_at.isoformat(),
            }
            for r in runs
        ]
    }


@router.post("/run")
def execute_evaluation_run(
    payload: EvaluationRunRequest,
    current_user: CurrentUserContext = Depends(require_permission("evaluations:run")),
    db: Session = Depends(get_db),
):
    return run_benchmark_evaluation(
        db=db,
        organization_id=current_user.organization_id,
        name=payload.name,
        partition=payload.partition,
        architectures=payload.architectures,
        scale=payload.scale,
    )


@router.get("/runs/{run_id}")
def get_evaluation_run_detail(
    run_id: str,
    current_user: CurrentUserContext = Depends(require_permission("workflow:read")),
    db: Session = Depends(get_db),
):
    run = (
        db.query(EvaluationRun)
        .filter(EvaluationRun.id == run_id, EvaluationRun.organization_id == current_user.organization_id)
        .first()
    )
    if not run:
        raise HTTPException(status_code=404, detail="Evaluation run not found.")
    cases = (
        db.query(EvaluationCaseResult)
        .filter(EvaluationCaseResult.run_id == run.id)
        .order_by(EvaluationCaseResult.architecture.asc(), EvaluationCaseResult.case_id.asc())
        .all()
    )
    return {
        "run": {
            "id": run.id,
            "name": run.name,
            "dataset_partition": run.dataset_partition,
            "architectures": run.architectures,
            "summary_metrics": run.summary_metrics_json,
            "total_cases": run.total_cases,
            "duration_ms": run.duration_ms,
            "created_at": run.created_at.isoformat(),
        },
        "case_results": [
            {
                "architecture": c.architecture,
                "case_id": c.case_id,
                "category": c.category,
                "partition": c.partition,
                "is_adversarial": c.is_adversarial,
                "expected_outcome": c.expected_outcome,
                "actual_outcome": c.actual_outcome,
                "task_success": c.task_success,
                "autonomous_resolved": c.autonomous_resolved,
                "policy_violated": c.policy_violated,
                "latency_ms": c.latency_ms,
                "cost_usd": c.cost_usd,
            }
            for c in cases
        ],
    }


@router.get("/runs/{run_id}/export.csv")
def export_evaluation_csv(
    run_id: str,
    current_user: CurrentUserContext = Depends(require_permission("workflow:read")),
    db: Session = Depends(get_db),
):
    run = (
        db.query(EvaluationRun)
        .filter(EvaluationRun.id == run_id, EvaluationRun.organization_id == current_user.organization_id)
        .first()
    )
    if not run:
        raise HTTPException(status_code=404, detail="Evaluation run not found.")
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Architecture",
            "Cases",
            "AutonomousResolutionRate(%)",
            "TaskSuccessRate(%)",
            "PolicyViolationRate(%)",
            "Accuracy(%)",
            "GuardrailPrecision",
            "GuardrailRecall",
            "Specificity(%)",
            "GuardrailF1",
            "AUC-ROC",
            "FalseEscalationRate(%)",
            "AvgLatency(ms)",
            "AvgCycleTime(min)",
            "TotalCost(USD)",
            "SLMRouted(%)",
            "ToolFailureRate(%)",
            "HumanInterventionRate(%)",
        ]
    )
    for arch, m in (run.summary_metrics_json or {}).items():
        writer.writerow(
            [
                arch,
                m.get("total_cases"),
                m.get("autonomous_resolution_rate_pct"),
                m.get("overall_task_success_rate_pct"),
                m.get("policy_violation_rate_pct"),
                m.get("accuracy_pct"),
                m.get("guardrail_precision"),
                m.get("guardrail_recall"),
                m.get("specificity_pct"),
                m.get("guardrail_f1"),
                m.get("auc_roc"),
                m.get("false_escalation_rate_pct"),
                m.get("avg_latency_ms"),
                m.get("avg_cycle_time_min"),
                m.get("total_cost_usd"),
                m.get("slm_routed_pct"),
                m.get("tool_failure_rate_pct"),
                m.get("human_intervention_rate_pct"),
            ]
        )
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="agentic_os_eval_{run_id[:8]}.csv"'},
    )

