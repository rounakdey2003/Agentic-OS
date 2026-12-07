from __future__ import annotations

import re
from typing import Any
from pydantic import BaseModel, Field, field_validator


class ExtractedInstruction(BaseModel):
    intent: str = "coordinated_operation"
    business_objective: str = ""
    required_actions: list[str] = Field(default_factory=list)
    departments: list[str] = Field(default_factory=list)
    total_units: int = Field(default=1, ge=1)
    customer_count: int = Field(default=1, ge=1)
    source_location: str = ""
    target_date_label: str = "tomorrow"
    product_hint: str | None = None
    financial_requirements: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)

    @field_validator(
        "required_actions",
        "departments",
        "financial_requirements",
        "constraints",
        "missing_information",
        mode="before",
    )
    @classmethod
    def _coerce_str_list(cls, v: Any) -> list[str]:
        if v is None:
            return []
        if isinstance(v, str):
            parts = [p.strip() for p in re.split(r"[;\n]+", v) if p.strip()]
            return parts or ([v.strip()] if v.strip() else [])
        if isinstance(v, (list, tuple, set)):
            out: list[str] = []
            for item in v:
                if item is None:
                    continue
                if isinstance(item, dict):
                    out.append(", ".join(f"{k}: {val}" for k, val in item.items()))
                else:
                    s = str(item).strip()
                    if s:
                        out.append(s)
            return out
        return [str(v).strip()] if str(v).strip() else []

    @field_validator("total_units", "customer_count", mode="before")
    @classmethod
    def _coerce_positive_int(cls, v: Any) -> int:
        if v is None or v == "":
            return 1
        if isinstance(v, (int, float)):
            return max(1, int(v))
        m = re.search(r"\d+", str(v))
        return max(1, int(m.group(0))) if m else 1

    @field_validator("intent", "business_objective", "source_location", "target_date_label", mode="before")
    @classmethod
    def _coerce_str(cls, v: Any, info) -> str:
        if v is None:
            return "tomorrow" if info.field_name == "target_date_label" else ""
        if isinstance(v, list):
            return ", ".join(str(x) for x in v if x is not None)
        return str(v).strip()


class PlannedTaskSpec(BaseModel):
    task_key: str
    title: str
    node_type: str
    agent_code: str
    depends_on: list[str] = Field(default_factory=list)
    requires_approval: bool = False
    expected_output: str = ""


class ExecutionPlanSpec(BaseModel):
    summary: str
    tasks: list[PlannedTaskSpec]
    completion_conditions: list[str] = Field(default_factory=list)


class AgentMessageEnvelope(BaseModel):
    workflow_id: str
    task_id: str | None = None
    sender_agent: str
    recipient_agent: str
    message_type: str
    input_data: dict[str, Any] = Field(default_factory=dict)
    output_data: dict[str, Any] = Field(default_factory=dict)
    status: str = "delivered"
    timestamp: str
    correlation_id: str
    error_details: str | None = None
