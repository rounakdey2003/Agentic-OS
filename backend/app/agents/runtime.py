from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import re
import time
import uuid
from typing import Any, Callable
from sqlalchemy.orm import Session

from app.business.audit_service import record_audit_log
from app.core.llm import invoke_structured_with_fallback
from app.core.logging import logger
from app.core.model_router import record_model_usage, score_step_complexity, select_model_for_task
from app.core.mongo import mirror_to_mongo
from app.events.bus import event_bus
from app.guardrails.bus import policy_guardrail_bus
from app.models.ai import (
    Agent,
    AgentExecution,
    AgentMessage,
    WorkflowEvent,
    WorkflowTask,
)
from app.models.platform import ModelUsageRecord
from app.schemas.orchestration import ExtractedInstruction, ExecutionPlanSpec, PlannedTaskSpec
import app.tools.business_tools  # noqa: F401
from app.tools.registry import tool_registry

# Kernel-enforced runtime circuit breakers (Report Ch. 3.6 & 7.3)
KERNEL_MAX_RETRIES = 3
KERNEL_MAX_TOOL_INVOCATIONS = 20
KERNEL_MAX_TOKEN_BUDGET_USD = 2.50


def update_agent_status(
    db: Session,
    organization_id: str,
    agent_code: str,
    status: str,
    current_task: str | None = None,
    workflow_id: str | None = None,
    increment_success: bool = False,
    increment_error: bool = False,
) -> Agent | None:
    agent = (
        db.query(Agent)
        .filter(Agent.organization_id == organization_id, Agent.code == agent_code)
        .first()
    )
    if not agent:
        return None
    agent.status = status
    agent.current_task = current_task
    agent.current_workflow_id = workflow_id
    agent.last_execution_at = datetime.now(timezone.utc)
    if increment_success:
        agent.execution_count += 1
        agent.success_count += 1
    if increment_error:
        agent.execution_count += 1
        agent.error_count += 1
    db.flush()
    event_bus.publish(
        organization_id,
        "agent.status",
        {
            "agent_code": agent.code,
            "agent_name": agent.name,
            "status": agent.status,
            "current_task": agent.current_task,
            "workflow_id": workflow_id,
        },
    )
    return agent


def emit_workflow_event(
    db: Session,
    organization_id: str,
    workflow_id: str,
    event_type: str,
    message: str,
    task_id: str | None = None,
    agent_code: str | None = None,
    payload: dict[str, Any] | None = None,
) -> WorkflowEvent:
    ev = WorkflowEvent(
        organization_id=organization_id,
        workflow_id=workflow_id,
        task_id=task_id,
        agent_code=agent_code,
        event_type=event_type,
        message=message,
        payload_json=payload or {},
    )
    db.add(ev)
    db.flush()
    event_bus.publish(
        organization_id,
        event_type,
        {
            "workflow_id": workflow_id,
            "task_id": task_id,
            "agent_code": agent_code,
            "message": message,
            "payload": payload or {},
        },
    )
    return ev


def post_agent_message(
    db: Session,
    organization_id: str,
    workflow_id: str,
    sender_agent: str,
    recipient_agent: str,
    message_type: str,
    input_data: dict[str, Any],
    output_data: dict[str, Any],
    task_id: str | None = None,
    status: str = "delivered",
    correlation_id: str | None = None,
    error_details: str | None = None,
) -> AgentMessage:
    msg = AgentMessage(
        organization_id=organization_id,
        workflow_id=workflow_id,
        task_id=task_id,
        sender_agent=sender_agent,
        recipient_agent=recipient_agent,
        message_type=message_type,
        input_data=input_data,
        output_data=output_data,
        status=status,
        correlation_id=correlation_id or uuid.uuid4().hex[:12],
        error_details=error_details,
    )
    db.add(msg)
    db.flush()
    mirror_to_mongo(
        "agent_messages",
        msg.id,
        {
            "organization_id": organization_id,
            "workflow_id": workflow_id,
            "sender_agent": sender_agent,
            "recipient_agent": recipient_agent,
            "message_type": message_type,
            "input_data": input_data,
            "output_data": output_data,
            "status": status,
            "correlation_id": msg.correlation_id,
        },
    )
    event_bus.publish(
        organization_id,
        "agent.message",
        {
            "workflow_id": workflow_id,
            "sender_agent": sender_agent,
            "recipient_agent": recipient_agent,
            "message_type": message_type,
            "status": status,
        },
    )
    return msg


def run_agent_step(
    db: Session,
    organization_id: str,
    workflow_id: str,
    task: WorkflowTask | None,
    agent_code: str,
    step_label: str,
    fn: Callable[[list[str]], dict[str, Any]],
) -> dict[str, Any]:
    """
    Execute a specialized agent step with retry/backoff, status telemetry,
    AgentExecution logging, and strict error propagation.
    """
    agent = (
        db.query(Agent)
        .filter(Agent.organization_id == organization_id, Agent.code == agent_code)
        .first()
    )
    agent_perms = list(agent.permissions_scope or []) if agent else []
    max_retries = min(KERNEL_MAX_RETRIES, max(1, task.max_retries if task else 3))

    if task and task.status == "completed":
        return dict(task.output_data or {})

    # Enforce per-workflow runtime quotas (tool invocation ceiling & token USD budget)
    prior_execs = (
        db.query(AgentExecution)
        .filter(AgentExecution.organization_id == organization_id, AgentExecution.workflow_id == workflow_id)
        .all()
    )
    total_tools_used = sum(len(ex.tools_invoked or []) for ex in prior_execs)
    if total_tools_used >= KERNEL_MAX_TOOL_INVOCATIONS:
        raise RuntimeError(
            f"Kernel quota exceeded: workflow {workflow_id} reached {KERNEL_MAX_TOOL_INVOCATIONS} tool invocations."
        )
    spent_usd = sum(
        float(r.estimated_cost_usd or 0.0)
        for r in db.query(ModelUsageRecord)
        .filter(ModelUsageRecord.organization_id == organization_id, ModelUsageRecord.workflow_id == workflow_id)
        .all()
    )
    if spent_usd >= KERNEL_MAX_TOKEN_BUDGET_USD:
        raise RuntimeError(
            f"Kernel token budget exceeded: workflow {workflow_id} spent ${spent_usd:.2f} >= ${KERNEL_MAX_TOKEN_BUDGET_USD:.2f}."
        )

    started = time.perf_counter()
    if task:
        task.status = "running"
        task.started_at = datetime.now(timezone.utc)
        db.flush()

    update_agent_status(db, organization_id, agent_code, "working", step_label, workflow_id)
    emit_workflow_event(
        db,
        organization_id,
        workflow_id,
        "task.started",
        f"{agent_code} started: {step_label}",
        task_id=task.id if task else None,
        agent_code=agent_code,
    )

    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            output = fn(agent_perms)
            duration_ms = int((time.perf_counter() - started) * 1000)

            if task:
                task.status = "completed"
                task.output_data = output
                task.duration_ms = duration_ms
                task.completed_at = datetime.now(timezone.utc)
                task.error_details = None

            db.add(
                AgentExecution(
                    organization_id=organization_id,
                    agent_code=agent_code,
                    workflow_id=workflow_id,
                    task_id=task.id if task else None,
                    status="completed",
                    tools_invoked=output.get("_tools_invoked", []),
                    input_summary=task.input_data if task else {},
                    output_summary=output,
                    logs=[f"Completed '{step_label}' in {duration_ms}ms (attempt {attempt + 1})."],
                    duration_ms=duration_ms,
                )
            )
            update_agent_status(
                db, organization_id, agent_code, "completed", None, workflow_id, increment_success=True
            )
            emit_workflow_event(
                db,
                organization_id,
                workflow_id,
                "task.completed",
                f"{agent_code} completed: {step_label}",
                task_id=task.id if task else None,
                agent_code=agent_code,
                payload={"duration_ms": duration_ms},
            )
            c_score = score_step_complexity(
                step_label,
                requires_tools=bool(output.get("_tools_invoked")),
                context_chars=len(step_label),
                agent_tier=(agent.routing_tier if agent and agent.routing_tier in {"simple", "medium", "complex"} else "medium"),
            )
            routed_choice = select_model_for_task(
                db,
                organization_id=organization_id,
                agent_code=agent_code,
                complexity=(agent.routing_tier if agent and agent.routing_tier in {"simple", "medium", "complex"} else "medium"),
                context_chars=len(step_label),
                requires_tools=bool(output.get("_tools_invoked")),
                complexity_score=c_score,
            )
            payload_sha256 = hashlib.sha256(f"{workflow_id}:{agent_code}:{step_label}".encode("utf-8")).hexdigest()
            record_audit_log(
                db,
                organization_id=organization_id,
                actor_type="agent",
                actor_id=agent_code,
                action="agent.task.completed",
                resource_type="workflow_task",
                resource_id=task.id if task else workflow_id,
                workflow_id=workflow_id,
                details={
                    "step": step_label,
                    "duration_ms": duration_ms,
                    "model_tier": routed_choice.model_tier,
                    "complexity_score": routed_choice.complexity_score,
                    "input_payload_hash": payload_sha256,
                },
            )
            record_model_usage(
                db,
                organization_id=organization_id,
                agent_code=agent_code,
                choice=routed_choice,
                prompt_text=step_label,
                completion_text=str(output)[:800],
                execution_time_ms=duration_ms,
                task_success=True,
                retry_count=attempt,
                workflow_id=workflow_id,
            )
            db.flush()
            return output
        except Exception as exc:
            last_exc = exc
            if task:
                task.retry_count = attempt + 1
            logger.warning(
                f"Agent step '{step_label}' attempt {attempt + 1} failed: {exc}",
                extra={"workflow_id": workflow_id, "agent_code": agent_code},
            )
            if attempt < max_retries:
                time.sleep(0.15 * (2**attempt))

    duration_ms = int((time.perf_counter() - started) * 1000)
    err_msg = str(last_exc) if last_exc else "Unknown agent execution error"
    if task:
        task.status = "failed"
        task.error_details = err_msg
        task.duration_ms = duration_ms
        task.completed_at = datetime.now(timezone.utc)

    db.add(
        AgentExecution(
            organization_id=organization_id,
            agent_code=agent_code,
            workflow_id=workflow_id,
            task_id=task.id if task else None,
            status="failed",
            tools_invoked=[],
            input_summary=task.input_data if task else {},
            output_summary={},
            logs=[f"Failed '{step_label}': {err_msg}"],
            duration_ms=duration_ms,
            error_message=err_msg,
        )
    )
    update_agent_status(
        db, organization_id, agent_code, "failed", step_label, workflow_id, increment_error=True
    )
    emit_workflow_event(
        db,
        organization_id,
        workflow_id,
        "task.failed",
        f"{agent_code} failed: {err_msg}",
        task_id=task.id if task else None,
        agent_code=agent_code,
        payload={"error": err_msg},
    )
    db.flush()
    raise RuntimeError(err_msg)


def invoke_tool(agent_perms: list[str], db: Session, tool_name: str, **kwargs: Any) -> dict[str, Any]:
    return tool_registry.execute(tool_name, agent_perms, db, **kwargs)


def understand_instruction_with_agent(instruction: str) -> tuple[ExtractedInstruction, str, str | None]:
    system_prompt = (
        "You are the Note Intelligence Agent of Enterprise Agentic OS. "
        "Extract structured operational parameters from the user's business instruction. "
        "Return strictly a single JSON object with keys: "
        "intent (string), business_objective (string), required_actions (JSON array of strings), "
        "departments (JSON array of strings), total_units (integer >= 1), customer_count (integer >= 1), "
        "source_location (string city/hub or empty string), target_date_label (string: today|tomorrow|next week), "
        "product_hint (string or null), financial_requirements (JSON array of strings), "
        "constraints (JSON array of strings), missing_information (JSON array of strings). "
        "All array fields MUST be JSON arrays of strings, even when there is only one item."
    )

    def _deterministic() -> dict[str, Any]:
        lower = instruction.lower()
        nums = [int(n) for n in re.findall(r"\b(\d+)\b", instruction)]
        units = 1
        clients = 1
        missing = []

        m_prod = re.search(r"(\d+)\s+(?:products?|units?|items?|kits?|sensors?|orders?)", lower)
        if m_prod:
            units = int(m_prod.group(1))
        elif nums:
            units = nums[0]
        else:
            missing.append("Product unit quantity was not specified in instruction.")

        m_cli = re.search(r"(\d+)\s+(?:clients?|customers?|accounts?|stores?)", lower)
        if m_cli:
            clients = int(m_cli.group(1))
        elif len(nums) >= 2:
            clients = nums[1]
        else:
            missing.append("Target client count was not specified; defaulting to 1 available client.")

        location = ""
        m_loc = re.search(r"(?:from|at|in)\s+(?:our\s+)?([a-zA-Z][a-zA-Z\s]{1,25}?)\s+(?:warehouse|hub|depot)", instruction, flags=re.IGNORECASE)
        if m_loc:
            location = m_loc.group(1).strip()

        target_date = "tomorrow"
        if "today" in lower:
            target_date = "today"
        elif "next week" in lower:
            target_date = "next week"

        actions = []
        if any(k in lower for k in ("deliver", "order", "dispatch", "shipment")):
            actions.append("create_delivery_orders")
        if any(k in lower for k in ("stock", "inventory", "warehouse", "product")):
            actions.append("verify_and_reserve_inventory")
        if any(k in lower for k in ("vehicle", "driver", "fleet", "transport")):
            actions.append("allocate_vehicles_and_drivers")
        if any(k in lower for k in ("employee", "staff", "workforce")):
            actions.append("allocate_employees")
        if any(k in lower for k in ("schedule", "calendar", "time")):
            actions.append("organize_schedules")
        if any(k in lower for k in ("expense", "cost", "receipt", "finance", "invoice")):
            actions.append("calculate_expenses_and_generate_receipts")
        if any(k in lower for k in ("notify", "notification", "client", "customer")):
            actions.append("notify_customers")
        if not actions:
            actions = [
                "verify_and_reserve_inventory",
                "create_delivery_orders",
                "allocate_vehicles_and_drivers",
                "allocate_employees",
                "organize_schedules",
                "calculate_expenses_and_generate_receipts",
                "notify_customers",
            ]

        loc_desc = f"from {location} warehouse " if location else ""
        return {
            "intent": "coordinated_multi_department_fulfillment",
            "business_objective": f"Fulfill and deliver {units} product unit(s) {loc_desc}to {clients} client(s) ({target_date}).",
            "required_actions": actions,
            "departments": ["Logistics", "Inventory", "Transport & Fleet", "Workforce", "Scheduling", "Finance", "CRM", "Compliance"],
            "total_units": units,
            "customer_count": clients,
            "source_location": location,
            "target_date_label": target_date,
            "product_hint": None,
            "financial_requirements": ["Calculate estimated transportation expense", "Generate itemized receipts"],
            "constraints": [
                "Use only real organization records stored in database",
                "No inventory over-allocation",
                "Respect vehicle capacity and driver availability",
                "Enforce employee workload cap <= 85%",
                "Tag transportation costs as estimates until settled",
            ],
            "missing_information": missing,
        }

    return invoke_structured_with_fallback(
        system_prompt=system_prompt,
        user_prompt=f"Business instruction:\n{instruction}",
        schema_cls=ExtractedInstruction,
        deterministic_fallback_fn=_deterministic,
    )


def build_execution_plan(extracted: ExtractedInstruction) -> ExecutionPlanSpec:
    tasks = [
        PlannedTaskSpec(
            task_key="user_instruction",
            title="Capture Natural Language Objective",
            node_type="User Instruction",
            agent_code="note_intelligence",
            depends_on=[],
            expected_output="Validated raw instruction",
        ),
        PlannedTaskSpec(
            task_key="ai_understanding",
            title="Extract Entities & RAG SOP Context",
            node_type="AI Understanding",
            agent_code="note_intelligence",
            depends_on=["user_instruction"],
            expected_output="Structured entities, quantities, constraints",
        ),
        PlannedTaskSpec(
            task_key="master_plan",
            title="Build Multi-Agent Dependency Plan",
            node_type="Planning",
            agent_code="master_orchestrator",
            depends_on=["ai_understanding"],
            expected_output="DAG execution plan across departments",
        ),
        PlannedTaskSpec(
            task_key="check_inventory",
            title=f"Verify Stock at {extracted.source_location} Hub",
            node_type="Validation",
            agent_code="inventory",
            depends_on=["master_plan"],
            expected_output="Available SKU stock verification",
        ),
        PlannedTaskSpec(
            task_key="fetch_customers",
            title=f"Resolve {extracted.customer_count} Target Clients",
            node_type="Agent Execution",
            agent_code="crm",
            depends_on=["master_plan"],
            expected_output="Verified customer addresses and zones",
        ),
        PlannedTaskSpec(
            task_key="evaluate_fleet",
            title="Evaluate Vehicles & Driver Capacity",
            node_type="Validation",
            agent_code="transport_fleet",
            depends_on=["check_inventory", "fetch_customers"],
            expected_output="Capacity-matched vehicles, drivers, cost estimate",
        ),
        PlannedTaskSpec(
            task_key="evaluate_workforce",
            title="Evaluate Employee Availability & Load",
            node_type="Validation",
            agent_code="workforce",
            depends_on=["master_plan"],
            expected_output="Balanced staff selection within 85% cap",
        ),
        PlannedTaskSpec(
            task_key="compliance_gate",
            title="Policy Check & Human Approval Gate",
            node_type="Approval",
            agent_code="compliance_policy",
            depends_on=["evaluate_fleet", "evaluate_workforce"],
            requires_approval=True,
            expected_output="Policy evaluation & authorization status",
        ),
        PlannedTaskSpec(
            task_key="reserve_stock",
            title=f"Reserve {extracted.total_units} Units in Inventory",
            node_type="Business Action",
            agent_code="inventory",
            depends_on=["compliance_gate"],
            expected_output="Atomic stock reservation & movement record",
        ),
        PlannedTaskSpec(
            task_key="create_deliveries",
            title=f"Create Orders & {extracted.customer_count} Deliveries",
            node_type="Business Action",
            agent_code="logistics",
            depends_on=["reserve_stock"],
            expected_output="Persistent orders, shipment, deliveries",
        ),
        PlannedTaskSpec(
            task_key="assign_fleet",
            title="Assign Vehicles & Drivers",
            node_type="Business Action",
            agent_code="transport_fleet",
            depends_on=["create_deliveries"],
            expected_output="Vehicle and driver assignments persisted",
        ),
        PlannedTaskSpec(
            task_key="allocate_staff",
            title="Allocate Operations Employees",
            node_type="Business Action",
            agent_code="workforce",
            depends_on=["create_deliveries"],
            expected_output="Employee tasks and workload updated",
        ),
        PlannedTaskSpec(
            task_key="create_schedules",
            title="Schedule Dispatch & Shift Windows",
            node_type="Business Action",
            agent_code="scheduling",
            depends_on=["assign_fleet", "allocate_staff"],
            expected_output="Conflict-free calendar schedules",
        ),
        PlannedTaskSpec(
            task_key="record_finance",
            title="Record Transport Estimate & Receipts",
            node_type="Business Action",
            agent_code="finance_receipt",
            depends_on=["assign_fleet", "create_deliveries"],
            expected_output="Estimated expense + itemized PDF receipts",
        ),
        PlannedTaskSpec(
            task_key="procurement_check",
            title="Check Low-Stock Replenishment Needs",
            node_type="Agent Execution",
            agent_code="procurement",
            depends_on=["reserve_stock"],
            expected_output="Purchase request if SKU below reorder threshold",
        ),
        PlannedTaskSpec(
            task_key="notify_clients",
            title="Dispatch Customer Delivery Notifications",
            node_type="Business Action",
            agent_code="crm",
            depends_on=["create_schedules", "record_finance"],
            expected_output="Tracked in-app & external channel notifications",
        ),
        PlannedTaskSpec(
            task_key="verify_report",
            title="Verify DB Records & Final Report",
            node_type="Verification",
            agent_code="reporting_analytics",
            depends_on=["notify_clients", "procurement_check"],
            expected_output="Audited execution summary & analytics",
        ),
        PlannedTaskSpec(
            task_key="workflow_complete",
            title="Operation Completed & Archived",
            node_type="Completion",
            agent_code="master_orchestrator",
            depends_on=["verify_report"],
            expected_output="Final verified workflow state",
        ),
    ]
    return ExecutionPlanSpec(
        summary=f"Coordinated 12-agent operation for {extracted.business_objective}",
        tasks=tasks,
        completion_conditions=[
            "All requested units reserved without negative availability",
            "Every delivery linked to assigned vehicle, driver, and schedule",
            "Estimated transport expense separated from settled payments",
            "All created database records verified post-commit",
        ],
    )

