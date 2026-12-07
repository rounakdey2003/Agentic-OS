from __future__ import annotations

from datetime import datetime, timedelta, timezone
import time
from typing import Any, TypedDict
from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from app.agents.runtime import (
    build_execution_plan,
    emit_workflow_event,
    invoke_tool,
    post_agent_message,
    run_agent_step,
    understand_instruction_with_agent,
    update_agent_status,
)
from app.business.audit_service import record_audit_log
from app.business.inventory_service import release_inventory_reservation
from app.core.database import SessionLocal
from app.core.mongo import get_mongo_db, mirror_to_mongo
from app.events.bus import event_bus
from app.memory.rag import compute_local_embedding
from app.models import (
    Agent,
    AgentExecution,
    AgentMessage,
    Approval,
    Customer,
    Delivery,
    DeliveryAssignment,
    Driver,
    Employee,
    EmployeeAssignment,
    Expense,
    Inventory,
    InventoryMovement,
    Invoice,
    Notification,
    OperationalTask,
    Order,
    OrderItem,
    PurchaseOrder,
    PurchaseRequest,
    Receipt,
    Schedule,
    Shipment,
    Transaction,
    Vehicle,
    VehicleAssignment,
    Workflow,
    WorkflowCheckpoint,
    WorkflowDependency,
    WorkflowEvent,
    WorkflowMemory,
    WorkflowTask,
)
from app.policies.guard import sanitize_and_check_instruction


class OrchestrationState(TypedDict, total=False):
    workflow_id: str
    organization_id: str
    instruction: str
    auto_approve: bool
    extracted: dict[str, Any]
    rag_context: dict[str, Any]
    inventory_check: dict[str, Any]
    customer_fetch: dict[str, Any]
    fleet_eval: dict[str, Any]
    workforce_eval: dict[str, Any]
    policy_eval: dict[str, Any]
    approval_required: bool
    blocked_reason: str | None
    reservation: dict[str, Any]
    logistics_result: dict[str, Any]
    fleet_assign: dict[str, Any]
    workforce_assign: dict[str, Any]
    schedule_result: dict[str, Any]
    finance_result: dict[str, Any]
    procurement_result: dict[str, Any]
    notification_result: dict[str, Any]
    verification_result: dict[str, Any]


def _target_window(label: str) -> tuple[datetime, datetime]:
    now = datetime.now(timezone.utc)
    if label == "today":
        base = now
    elif label == "next week":
        base = now + timedelta(days=7)
    else:
        base = now + timedelta(days=1)
    start = base.replace(hour=9, minute=0, second=0, microsecond=0)
    if start <= now:
        start = now + timedelta(hours=2)
    return start, start + timedelta(hours=5)


def _save_checkpoint(db: Session, org_id: str, workflow_id: str, step_name: str, state: dict[str, Any]) -> None:
    idx = db.query(WorkflowCheckpoint).filter(WorkflowCheckpoint.workflow_id == workflow_id).count() + 1
    cp = WorkflowCheckpoint(
        organization_id=org_id,
        workflow_id=workflow_id,
        step_name=step_name,
        state_snapshot=state,
        checkpoint_index=idx,
    )
    db.add(cp)
    db.flush()


def _recompute_progress(db: Session, workflow: Workflow) -> None:
    tasks = db.query(WorkflowTask).filter(WorkflowTask.workflow_id == workflow.id).all()
    if not tasks:
        return
    done = sum(1 for t in tasks if t.status in {"completed", "skipped"})
    workflow.progress_pct = round((done / len(tasks)) * 100.0, 1)
    db.flush()


def create_and_plan_workflow(
    db: Session,
    organization_id: str,
    user_id: str | None,
    instruction: str,
    priority: str = "high",
    auto_approve: bool = False,
) -> Workflow:
    """
    Phase A of Master Orchestrator:
    1. Guard against prompt injection / unsafe payloads
    2. Understand instruction & retrieve RAG context via Note Intelligence Agent
    3. Build persistent DAG (WorkflowTask + WorkflowDependency)
    4. Run LangGraph validation graph (Inventory, CRM, Fleet, Workforce, Policy)
    5. Pause at awaiting_approval if required, or execute immediately if auto_approve / low-risk.
    """
    cleaned, threats = sanitize_and_check_instruction(instruction)
    if threats:
        raise ValueError(
            "Instruction blocked by security firewall: potential prompt-injection or unsafe command pattern detected."
        )

    wf_code = f"WF-{datetime.now(timezone.utc).strftime('%m%d')}-{str(abs(hash(cleaned)) % 9000 + 1000)}"
    wf = Workflow(
        organization_id=organization_id,
        workflow_code=wf_code,
        created_by_user_id=user_id,
        instruction=cleaned,
        priority=priority,
        status="understanding",
        started_at=datetime.now(timezone.utc),
    )
    db.add(wf)
    db.flush()

    record_audit_log(
        db,
        organization_id=organization_id,
        actor_type="user",
        actor_id=user_id or "system",
        action="workflow.command.submitted",
        resource_type="workflow",
        resource_id=wf.id,
        workflow_id=wf.id,
        details={"instruction": cleaned},
    )

    extracted, exec_mode, fallback_reason = understand_instruction_with_agent(cleaned)
    wf.execution_mode = exec_mode
    wf.fallback_reason = fallback_reason
    wf.understanding_json = extracted.model_dump()

    plan = build_execution_plan(extracted)
    wf.plan_json = plan.model_dump()
    wf.status = "planned"

    task_map: dict[str, WorkflowTask] = {}
    for idx, spec in enumerate(plan.tasks, start=1):
        wt = WorkflowTask(
            organization_id=organization_id,
            workflow_id=wf.id,
            task_key=spec.task_key,
            title=spec.title,
            node_type=spec.node_type,
            agent_code=spec.agent_code,
            sequence_order=idx,
            status="pending",
            requires_approval=spec.requires_approval,
            idempotency_key=f"{wf.id}:{spec.task_key}",
            input_data={"objective": extracted.business_objective, "expected": spec.expected_output},
        )
        db.add(wt)
        db.flush()
        task_map[spec.task_key] = wt

    for spec in plan.tasks:
        target = task_map[spec.task_key]
        for dep_key in spec.depends_on:
            src = task_map.get(dep_key)
            if src:
                db.add(
                    WorkflowDependency(
                        organization_id=organization_id,
                        workflow_id=wf.id,
                        source_task_id=src.id,
                        target_task_id=target.id,
                        dependency_type="blocks",
                    )
                )
    db.flush()

    # Build LangGraph Phase A Validation Graph
    def _get_task(key: str) -> WorkflowTask:
        return task_map[key]

    def node_understand(state: OrchestrationState) -> OrchestrationState:
        run_agent_step(
            db,
            organization_id,
            wf.id,
            _get_task("user_instruction"),
            "note_intelligence",
            "Capture user instruction",
            lambda _perms: {"instruction": cleaned},
        )
        rag_res = run_agent_step(
            db,
            organization_id,
            wf.id,
            _get_task("ai_understanding"),
            "note_intelligence",
            "Extract entities & query RAG SOPs",
            lambda perms: {
                "extracted": extracted.model_dump(),
                "rag": invoke_tool(perms, db, "retrieve_sop_context", organization_id=organization_id, query=cleaned),
                "_tools_invoked": ["retrieve_sop_context"],
            },
        )
        post_agent_message(
            db,
            organization_id,
            wf.id,
            "note_intelligence",
            "master_orchestrator",
            "output",
            {"instruction": cleaned},
            {"extracted": extracted.model_dump()},
            task_id=_get_task("ai_understanding").id,
        )
        return {"extracted": extracted.model_dump(), "rag_context": rag_res.get("rag", {})}

    def node_plan(state: OrchestrationState) -> OrchestrationState:
        run_agent_step(
            db,
            organization_id,
            wf.id,
            _get_task("master_plan"),
            "master_orchestrator",
            "Generate multi-agent DAG execution plan",
            lambda _perms: {"task_count": len(plan.tasks), "summary": plan.summary},
        )
        post_agent_message(
            db,
            organization_id,
            wf.id,
            "master_orchestrator",
            "inventory",
            "delegation",
            {"warehouse_hint": extracted.source_location, "units": extracted.total_units},
            {},
        )
        return {}

    def node_validate_resources(state: OrchestrationState) -> OrchestrationState:
        inv_res = run_agent_step(
            db,
            organization_id,
            wf.id,
            _get_task("check_inventory"),
            "inventory",
            f"Check stock at {extracted.source_location} warehouse",
            lambda perms: {
                **invoke_tool(
                    perms,
                    db,
                    "check_warehouse_stock",
                    organization_id=organization_id,
                    location_hint=extracted.source_location,
                    required_units=extracted.total_units,
                    product_hint=extracted.product_hint,
                ),
                "_tools_invoked": ["check_warehouse_stock"],
            },
        )
        cust_res = run_agent_step(
            db,
            organization_id,
            wf.id,
            _get_task("fetch_customers"),
            "crm",
            f"Fetch {extracted.customer_count} active target clients",
            lambda perms: {
                **invoke_tool(
                    perms,
                    db,
                    "fetch_target_customers",
                    organization_id=organization_id,
                    city=extracted.source_location,
                    count=extracted.customer_count,
                ),
                "_tools_invoked": ["fetch_target_customers"],
            },
        )
        win_start, win_end = _target_window(extracted.target_date_label)
        fleet_res = run_agent_step(
            db,
            organization_id,
            wf.id,
            _get_task("evaluate_fleet"),
            "transport_fleet",
            "Evaluate vehicle capacity and driver availability",
            lambda perms: {
                **invoke_tool(
                    perms,
                    db,
                    "check_fleet_capacity",
                    organization_id=organization_id,
                    required_units=extracted.total_units,
                    city=extracted.source_location,
                    window_start=win_start,
                    window_end=win_end,
                ),
                "_tools_invoked": ["check_fleet_capacity"],
            },
        )
        workforce_res = run_agent_step(
            db,
            organization_id,
            wf.id,
            _get_task("evaluate_workforce"),
            "workforce",
            "Check employee skills and workload caps",
            lambda perms: {
                **invoke_tool(
                    perms,
                    db,
                    "check_employee_availability",
                    organization_id=organization_id,
                    departments=["Logistics", "Warehouse", "Fleet Dispatch", "CRM", "Finance"],
                    needed_count=4,
                ),
                "_tools_invoked": ["check_employee_availability"],
            },
        )

        post_agent_message(
            db,
            organization_id,
            wf.id,
            "transport_fleet",
            "master_orchestrator",
            "validation",
            {"required_units": extracted.total_units},
            {
                "sufficient_single_wave": fleet_res.get("sufficient_single_wave"),
                "estimated_transport_cost": fleet_res.get("estimated_transport_cost"),
                "replan_proposals": len(fleet_res.get("replan_proposals", [])),
            },
        )
        return {
            "inventory_check": inv_res,
            "customer_fetch": cust_res,
            "fleet_eval": fleet_res,
            "workforce_eval": workforce_res,
        }

    def node_compliance_gate(state: OrchestrationState) -> OrchestrationState:
        inv = state.get("inventory_check", {})
        fleet = state.get("fleet_eval", {})
        workforce = state.get("workforce_eval", {})
        custs = state.get("customer_fetch", {})

        chosen = inv.get("chosen_product") or {}
        if not inv.get("found"):
            reason = "No active warehouse found in your organization. Please add a warehouse and inventory first."
            emit_workflow_event(db, organization_id, wf.id, "workflow.blocked", reason, agent_code="inventory")
            return {"blocked_reason": reason, "approval_required": False}

        if not chosen or chosen.get("available", 0) < extracted.total_units:
            avail = chosen.get("available", 0) if chosen else 0
            reason = (
                f"Insufficient available stock for requested {extracted.total_units} units "
                f"(available: {avail}). Refusing over-allocation; purchase replenishment recommended."
            )
            emit_workflow_event(
                db,
                organization_id,
                wf.id,
                "workflow.blocked",
                reason,
                agent_code="inventory",
                payload={"requested": extracted.total_units, "available": avail},
            )
            if chosen and inv.get("warehouse_id"):
                shortfall = max(25, extracted.total_units - avail)
                invoke_tool(
                    ["procurement:write"],
                    db,
                    "create_purchase_request",
                    organization_id=organization_id,
                    product_id=chosen["product_id"],
                    warehouse_id=inv["warehouse_id"],
                    quantity=shortfall,
                    reason=reason,
                    workflow_id=wf.id,
                )
            return {"blocked_reason": reason, "approval_required": False}

        matched_customers = custs.get("matched_count", 0)
        if matched_customers == 0:
            reason = "No active customers exist in your organization. Please add or import your real customers in the Customers module."
            emit_workflow_event(db, organization_id, wf.id, "workflow.blocked", reason, agent_code="crm")
            return {"blocked_reason": reason, "approval_required": False}

        if custs.get("shortfall", 0) > 0:
            reason = f"Requested {extracted.customer_count} client(s), but only {matched_customers} active client(s) exist in your database."
            emit_workflow_event(db, organization_id, wf.id, "workflow.blocked", reason, agent_code="crm")
            return {"blocked_reason": reason, "approval_required": False}

        if fleet.get("available_vehicles_count", 0) == 0 or fleet.get("available_drivers_count", 0) == 0:
            reason = "No available vehicles and drivers registered in your fleet. Please add vehicles and drivers in Transport & Fleet."
            emit_workflow_event(db, organization_id, wf.id, "workflow.blocked", reason, agent_code="transport_fleet")
            return {"blocked_reason": reason, "approval_required": False}

        # Replanning notification if fleet needs multi-wave trips
        if not fleet.get("sufficient_single_wave"):
            emit_workflow_event(
                db,
                organization_id,
                wf.id,
                "workflow.replanning",
                f"Single-wave fleet capacity ({fleet.get('single_wave_capacity')} units) < {extracted.total_units} units. Proposed multi-wave replanning.",
                agent_code="master_orchestrator",
                payload={"replan_proposals": fleet.get("replan_proposals", [])},
            )
            post_agent_message(
                db,
                organization_id,
                wf.id,
                "master_orchestrator",
                "transport_fleet",
                "replan",
                {"required_units": extracted.total_units, "wave1_cap": fleet.get("single_wave_capacity")},
                {"wave2_proposals": fleet.get("replan_proposals", [])},
            )

        max_proj_load = max(
            [e.get("projected_workload_pct", 0.0) for e in workforce.get("selected", [])] + [0.0]
        )
        est_cost = float(fleet.get("estimated_transport_cost", 0.0))
        matched_customers = custs.get("matched_count", extracted.customer_count)

        policy_res = invoke_tool(
            ["approvals:decide"],
            db,
            "evaluate_company_policies",
            organization_id=organization_id,
            estimated_cost=est_cost,
            customer_count=matched_customers,
            total_units=extracted.total_units,
            max_assigned_workload_pct=max_proj_load,
        )

        needs_approval = bool(policy_res.get("requires_approval")) and not auto_approve
        gate_task = _get_task("compliance_gate")
        if needs_approval:
            gate_task.status = "blocked"
            gate_task.output_data = policy_res
            approval = Approval(
                organization_id=organization_id,
                workflow_id=wf.id,
                task_id=gate_task.id,
                requested_action=f"Authorize {extracted.business_objective}",
                requesting_agent="compliance_policy",
                business_reason=" ; ".join(policy_res.get("reasons", [])) or "Enterprise policy gate requires human authorization.",
                relevant_data={
                    "warehouse": inv.get("warehouse_name"),
                    "product": chosen.get("product_name"),
                    "total_units": extracted.total_units,
                    "customer_count": matched_customers,
                    "vehicles_assigned": len(fleet.get("allocations", [])),
                    "employees_assigned": len(workforce.get("selected", [])),
                    "estimated_transport_cost_inr": est_cost,
                    "fleet_replan_needed": not fleet.get("sufficient_single_wave"),
                },
                financial_impact=est_cost,
                risk_level=policy_res.get("risk_level", "medium"),
                policy_requirements=policy_res.get("triggered_policies", []),
                status="pending",
            )
            db.add(approval)
            update_agent_status(db, organization_id, "compliance_policy", "waiting_for_approval", gate_task.title, wf.id)
            emit_workflow_event(
                db,
                organization_id,
                wf.id,
                "approval.required",
                f"Human approval required before execution: {approval.business_reason}",
                task_id=gate_task.id,
                agent_code="compliance_policy",
                payload={"financial_impact": est_cost, "policies": policy_res.get("triggered_policies", [])},
            )
            return {"policy_eval": policy_res, "approval_required": True, "blocked_reason": None}

        run_agent_step(
            db,
            organization_id,
            wf.id,
            gate_task,
            "compliance_policy",
            "Evaluate company policies (auto-authorized)",
            lambda _perms: policy_res,
        )
        return {"policy_eval": policy_res, "approval_required": False, "blocked_reason": None}

    graph = StateGraph(OrchestrationState)
    graph.add_node("understand", node_understand)
    graph.add_node("plan", node_plan)
    graph.add_node("validate_resources", node_validate_resources)
    graph.add_node("compliance_gate", node_compliance_gate)

    graph.add_edge(START, "understand")
    graph.add_edge("understand", "plan")
    graph.add_edge("plan", "validate_resources")
    graph.add_edge("validate_resources", "compliance_gate")
    graph.add_edge("compliance_gate", END)

    compiled = graph.compile()
    result_state: OrchestrationState = compiled.invoke(
        {
            "workflow_id": wf.id,
            "organization_id": organization_id,
            "instruction": cleaned,
            "auto_approve": auto_approve,
        }
    )

    wf.shared_state_json = dict(result_state)
    _save_checkpoint(db, organization_id, wf.id, "phase_a_validation", dict(result_state))
    _recompute_progress(db, wf)

    if result_state.get("blocked_reason"):
        wf.status = "failed"
        wf.error_message = result_state["blocked_reason"]
        wf.completed_at = datetime.now(timezone.utc)
        db.commit()
        return wf

    if result_state.get("approval_required"):
        wf.status = "awaiting_approval"
        db.commit()
        return wf

    db.commit()
    return execute_approved_workflow(db, wf.id)


def execute_approved_workflow(db: Session, workflow_id: str) -> Workflow:
    """
    Phase B of Master Orchestrator:
    Runs authorized business actions via LangGraph once approved (or when no approval gate was triggered).
    """
    wf = db.query(Workflow).filter(Workflow.id == workflow_id).first()
    if not wf:
        raise ValueError("Workflow not found.")
    if wf.status == "cancelled":
        return wf

    if wf.execution_mode == "studio_dag_engine":
        org_id = wf.organization_id
        tasks = db.query(WorkflowTask).filter(WorkflowTask.workflow_id == wf.id).order_by(WorkflowTask.sequence_order.asc()).all()
        wf.status = "running"
        for t in tasks:
            if t.status in {"pending", "blocked"}:
                if t.node_type.lower() == "approval":
                    t.status = "completed"
                    t.completed_at = datetime.now(timezone.utc)
                    t.output_data = {**(t.output_data or {}), "human_approved": True}
                else:
                    run_agent_step(
                        db,
                        org_id,
                        wf.id,
                        t,
                        t.agent_code,
                        t.title,
                        lambda _perms, _t=t: {"resumed_post_approval": True, "node": _t.task_key},
                    )
        wf.status = "completed"
        wf.progress_pct = 100.0
        wf.completed_at = datetime.now(timezone.utc)
        wf.final_report_json = {**(wf.final_report_json or {}), "status": "completed", "approved_and_resumed": True}
        emit_workflow_event(db, org_id, wf.id, "workflow.completed", f"Studio workflow {wf.workflow_code} approved and completed.")
        db.commit()
        return wf

    org_id = wf.organization_id
    state: OrchestrationState = dict(wf.shared_state_json or {})
    extracted = wf.understanding_json or {}
    tasks = db.query(WorkflowTask).filter(WorkflowTask.workflow_id == wf.id).all()
    task_map = {t.task_key: t for t in tasks}

    wf.status = "running"
    db.flush()

    gate_task = task_map.get("compliance_gate")
    if gate_task and gate_task.status in {"pending", "blocked"}:
        gate_task.status = "completed"
        gate_task.completed_at = datetime.now(timezone.utc)
        gate_task.output_data = {**(gate_task.output_data or {}), "human_approved": True}
        update_agent_status(db, org_id, "compliance_policy", "completed", None, wf.id, increment_success=True)

    inv_check = state.get("inventory_check") or {}
    chosen_prod = inv_check.get("chosen_product") or {}
    cust_fetch = state.get("customer_fetch") or {}
    fleet_eval = state.get("fleet_eval") or {}
    workforce_eval = state.get("workforce_eval") or {}

    all_allocations = list(fleet_eval.get("allocations") or [])
    if not fleet_eval.get("sufficient_single_wave") and fleet_eval.get("replan_proposals"):
        all_allocations.extend(fleet_eval["replan_proposals"])
        wf.status = "replanning"
        db.flush()
        wf.status = "running"

    win_start, win_end = _target_window(extracted.get("target_date_label", "tomorrow"))
    total_units = int(extracted.get("total_units", 20))

    def _get(k: str) -> WorkflowTask:
        return task_map[k]

    def node_reserve_inventory(st: OrchestrationState) -> OrchestrationState:
        res = run_agent_step(
            db,
            org_id,
            wf.id,
            _get("reserve_stock"),
            "inventory",
            f"Reserve {total_units} units of {chosen_prod.get('product_name')}",
            lambda perms: {
                **invoke_tool(
                    perms,
                    db,
                    "reserve_inventory",
                    organization_id=org_id,
                    warehouse_id=inv_check["warehouse_id"],
                    product_id=chosen_prod["product_id"],
                    quantity=total_units,
                    workflow_id=wf.id,
                ),
                "_tools_invoked": ["reserve_inventory"],
            },
        )
        return {"reservation": res}

    def node_create_logistics(st: OrchestrationState) -> OrchestrationState:
        customer_ids = [c["id"] for c in cust_fetch.get("customers", [])]
        res = run_agent_step(
            db,
            org_id,
            wf.id,
            _get("create_deliveries"),
            "logistics",
            f"Create shipment, orders & {len(customer_ids)} deliveries",
            lambda perms: {
                **invoke_tool(
                    perms,
                    db,
                    "create_delivery_orders",
                    organization_id=org_id,
                    warehouse_id=inv_check["warehouse_id"],
                    customer_ids=customer_ids,
                    product_id=chosen_prod["product_id"],
                    total_units=total_units,
                    scheduled_date=win_start,
                    vehicle_allocations=all_allocations,
                    employees=workforce_eval.get("selected", []),
                    workflow_id=wf.id,
                ),
                "_tools_invoked": ["create_delivery_orders"],
            },
        )
        post_agent_message(
            db,
            org_id,
            wf.id,
            "logistics",
            "finance_receipt",
            "output",
            {"orders_created": res.get("orders_created")},
            {"order_ids": res.get("order_ids", [])},
        )
        return {"logistics_result": res}

    def node_assign_resources(st: OrchestrationState) -> OrchestrationState:
        f_res = run_agent_step(
            db,
            org_id,
            wf.id,
            _get("assign_fleet"),
            "transport_fleet",
            "Persist vehicle and driver assignments",
            lambda perms: {
                **invoke_tool(
                    perms,
                    db,
                    "assign_vehicles_and_drivers",
                    organization_id=org_id,
                    allocations=all_allocations,
                    start_time=win_start,
                    end_time=win_end,
                    workflow_id=wf.id,
                ),
                "_tools_invoked": ["assign_vehicles_and_drivers"],
            },
        )
        w_res = run_agent_step(
            db,
            org_id,
            wf.id,
            _get("allocate_staff"),
            "workforce",
            "Persist employee allocations and workload updates",
            lambda perms: {
                **invoke_tool(
                    perms,
                    db,
                    "allocate_employees",
                    organization_id=org_id,
                    selected=workforce_eval.get("selected", []),
                    assigned_date=win_start,
                    workflow_id=wf.id,
                ),
                "_tools_invoked": ["allocate_employees"],
            },
        )
        s_res = run_agent_step(
            db,
            org_id,
            wf.id,
            _get("create_schedules"),
            "scheduling",
            "Create delivery, vehicle, and employee schedule windows",
            lambda perms: {
                **invoke_tool(
                    perms,
                    db,
                    "create_operational_schedules",
                    organization_id=org_id,
                    vehicle_allocations=all_allocations,
                    employees=workforce_eval.get("selected", []),
                    start_time=win_start,
                    end_time=win_end,
                    location=inv_check.get("warehouse_name", "Origin Warehouse"),
                    workflow_id=wf.id,
                ),
                "_tools_invoked": ["create_operational_schedules"],
            },
        )
        return {"fleet_assign": f_res, "workforce_assign": w_res, "schedule_result": s_res}

    def node_finance_and_procurement(st: OrchestrationState) -> OrchestrationState:
        log_res = st.get("logistics_result") or {}
        est_cost = float(sum(a.get("estimated_cost", 0.0) for a in all_allocations))
        fin_res = run_agent_step(
            db,
            org_id,
            wf.id,
            _get("record_finance"),
            "finance_receipt",
            "Record estimated transportation expense & generate receipts",
            lambda perms: {
                **invoke_tool(
                    perms,
                    db,
                    "record_estimated_expense",
                    organization_id=org_id,
                    estimated_transport_cost=est_cost,
                    vehicle_allocations=all_allocations,
                    order_ids=log_res.get("order_ids", []),
                    workflow_id=wf.id,
                ),
                "_tools_invoked": ["record_estimated_expense"],
            },
        )

        rsv = st.get("reservation") or {}
        if rsv.get("low_stock_triggered"):
            proc_res = run_agent_step(
                db,
                org_id,
                wf.id,
                _get("procurement_check"),
                "procurement",
                "Create low-stock replenishment purchase request",
                lambda perms: {
                    **invoke_tool(
                        perms,
                        db,
                        "create_purchase_request",
                        organization_id=org_id,
                        product_id=chosen_prod["product_id"],
                        warehouse_id=inv_check["warehouse_id"],
                        quantity=60,
                        reason=f"Post-reservation stock fell below threshold at {inv_check.get('warehouse_name')}.",
                        workflow_id=wf.id,
                    ),
                    "_tools_invoked": ["create_purchase_request"],
                },
            )
        else:
            proc_res = run_agent_step(
                db,
                org_id,
                wf.id,
                _get("procurement_check"),
                "procurement",
                "Verify post-reservation stock threshold",
                lambda _perms: {"low_stock_triggered": False, "purchase_request_created": False},
            )

        return {"finance_result": fin_res, "procurement_result": proc_res}

    def node_notify_and_report(st: OrchestrationState) -> OrchestrationState:
        notif_res = run_agent_step(
            db,
            org_id,
            wf.id,
            _get("notify_clients"),
            "crm",
            f"Dispatch notifications to {len(cust_fetch.get('customers', []))} clients",
            lambda perms: {
                **invoke_tool(
                    perms,
                    db,
                    "dispatch_notifications",
                    organization_id=org_id,
                    customers=cust_fetch.get("customers", []),
                    scheduled_label=win_start.strftime("%Y-%m-%d %H:%M UTC"),
                    warehouse_name=inv_check.get("warehouse_name", "Origin Warehouse"),
                    workflow_id=wf.id,
                ),
                "_tools_invoked": ["dispatch_notifications"],
            },
        )

        ver_res = run_agent_step(
            db,
            org_id,
            wf.id,
            _get("verify_report"),
            "reporting_analytics",
            "Verify database state & compile execution report",
            lambda perms: {
                **invoke_tool(
                    perms,
                    db,
                    "verify_persisted_records",
                    organization_id=org_id,
                    workflow_id=wf.id,
                ),
                "_tools_invoked": ["verify_persisted_records"],
            },
        )

        fin_res = st.get("finance_result") or {}
        warnings: list[str] = []
        if not fleet_eval.get("sufficient_single_wave"):
            warnings.append(
                f"Fleet capacity required multi-wave replanning ({len(all_allocations)} vehicle trips scheduled)."
            )
        email_stats = notif_res.get("external_email_status_breakdown", {})
        if email_stats.get("skipped_not_configured"):
            warnings.append(
                f"External SMTP email is not configured: {email_stats['skipped_not_configured']} email(s) marked 'skipped_not_configured' while in-app notifications succeeded."
            )

        report = {
            "workflow_id": wf.id,
            "workflow_code": wf.workflow_code,
            "status": "completed",
            "execution_mode": wf.execution_mode,
            "fallback_reason": wf.fallback_reason,
            "summary": (
                f"Coordinated delivery of {total_units} units ({chosen_prod.get('product_name')}) from "
                f"{inv_check.get('warehouse_name')} to {ver_res.get('deliveries', 0)} clients."
            ),
            "created_records": ver_res,
            "financial_impact": {
                "estimated_transport_cost_inr": fin_res.get("estimated_transport_cost", 0.0),
                "is_estimate": True,
                "receipts_generated": fin_res.get("customer_receipts_created", 0) + 1,
                "invoices_generated": fin_res.get("invoices_created", 0),
                "note": "Transportation cost is recorded as an operational estimate (not settled payment).",
            },
            "resource_allocation": {
                "warehouse": inv_check.get("warehouse_name"),
                "product_sku": chosen_prod.get("sku"),
                "vehicles_and_drivers": [
                    {
                        "vehicle": a.get("vehicle_name"),
                        "registration_no": a.get("registration_no"),
                        "driver": a.get("driver_name"),
                        "units": a.get("allocated_units"),
                        "trip_wave": a.get("trip_wave"),
                    }
                    for a in all_allocations
                ],
                "employees": [
                    {"name": e.get("full_name"), "department": e.get("department"), "role": e.get("role_title")}
                    for e in workforce_eval.get("selected", [])
                ],
            },
            "warnings": warnings,
            "recommendations": [
                "Review generated receipts in Finance & Receipts and download PDF copies.",
                "Monitor deliveries in Logistics and Scheduling Calendar.",
            ],
        }
        wf.final_report_json = report
        mirror_to_mongo(
            "workflows",
            wf.id,
            {
                "organization_id": org_id,
                "workflow_code": wf.workflow_code,
                "instruction": wf.instruction,
                "execution_mode": wf.execution_mode,
                "status": "completed",
                "final_report": report,
            },
        )

        run_agent_step(
            db,
            org_id,
            wf.id,
            _get("workflow_complete"),
            "master_orchestrator",
            "Finalize and archive workflow execution",
            lambda _perms: {"verified": True, "deliveries": ver_res.get("deliveries", 0)},
        )

        db.add(
            WorkflowMemory(
                organization_id=org_id,
                workflow_id=wf.id,
                summary=report["summary"],
                lessons_learned=warnings or ["Executed smoothly within single-wave fleet capacity."],
                entities_json=extracted,
                embedding_vector=compute_local_embedding(f"{wf.instruction} {report['summary']}"),
            )
        )
        return {"notification_result": notif_res, "verification_result": ver_res}

    exec_graph = StateGraph(OrchestrationState)
    exec_graph.add_node("reserve_inventory", node_reserve_inventory)
    exec_graph.add_node("create_logistics", node_create_logistics)
    exec_graph.add_node("assign_resources", node_assign_resources)
    exec_graph.add_node("finance_and_procurement", node_finance_and_procurement)
    exec_graph.add_node("notify_and_report", node_notify_and_report)

    exec_graph.add_edge(START, "reserve_inventory")
    exec_graph.add_edge("reserve_inventory", "create_logistics")
    exec_graph.add_edge("create_logistics", "assign_resources")
    exec_graph.add_edge("assign_resources", "finance_and_procurement")
    exec_graph.add_edge("finance_and_procurement", "notify_and_report")
    exec_graph.add_edge("notify_and_report", END)

    compiled = exec_graph.compile()
    try:
        final_state = compiled.invoke(state)
        wf.shared_state_json = dict(final_state)
        wf.status = "completed"
        wf.completed_at = datetime.now(timezone.utc)
        if wf.started_at:
            started_utc = wf.started_at if wf.started_at.tzinfo else wf.started_at.replace(tzinfo=timezone.utc)
            wf.duration_ms = int((wf.completed_at - started_utc).total_seconds() * 1000)
        _save_checkpoint(db, org_id, wf.id, "phase_b_completed", dict(final_state))
        _recompute_progress(db, wf)
        emit_workflow_event(
            db,
            org_id,
            wf.id,
            "workflow.completed",
            f"Workflow {wf.workflow_code} completed successfully.",
            agent_code="master_orchestrator",
            payload={"duration_ms": wf.duration_ms},
        )
        db.commit()
        return wf
    except Exception as exc:
        wf.status = "failed"
        wf.error_message = str(exc)
        wf.completed_at = datetime.now(timezone.utc)
        _save_checkpoint(db, org_id, wf.id, "phase_b_failed", {"error": str(exc)})
        _recompute_progress(db, wf)
        emit_workflow_event(
            db,
            org_id,
            wf.id,
            "workflow.failed",
            f"Workflow {wf.workflow_code} failed: {exc}",
            agent_code="master_orchestrator",
            payload={"error": str(exc)},
        )
        db.commit()
        return wf


def cancel_workflow_with_compensation(db: Session, organization_id: str, workflow_id: str, actor_id: str) -> Workflow:
    """Cancel a workflow and run compensation actions (e.g. releasing reserved inventory)."""
    wf = db.query(Workflow).filter(Workflow.id == workflow_id, Workflow.organization_id == organization_id).first()
    if not wf:
        raise ValueError("Workflow not found.")
    if wf.status == "completed":
        raise ValueError("Completed workflows cannot be cancelled.")

    state = wf.shared_state_json or {}
    rsv = state.get("reservation")
    if rsv and rsv.get("warehouse_id") and rsv.get("product_id") and rsv.get("reserved_quantity"):
        release_inventory_reservation(
            db=db,
            organization_id=organization_id,
            warehouse_id=rsv["warehouse_id"],
            product_id=rsv["product_id"],
            quantity=int(rsv["reserved_quantity"]),
            workflow_id=wf.id,
            notes=f"Compensation release on workflow {wf.workflow_code} cancellation",
        )

    # Cancel open deliveries & release vehicles/drivers linked to workflow
    deliveries = db.query(Delivery).filter(Delivery.origin_workflow_id == wf.id).all()
    for d in deliveries:
        if d.status != "delivered":
            d.status = "cancelled"
    orders = db.query(Order).filter(Order.origin_workflow_id == wf.id).all()
    for o in orders:
        if o.status != "delivered":
            o.status = "cancelled"

    pending_approvals = db.query(Approval).filter(Approval.workflow_id == wf.id, Approval.status == "pending").all()
    for ap in pending_approvals:
        ap.status = "rejected"
        ap.decision_notes = "Automatically closed due to workflow cancellation."
        ap.decided_at = datetime.now(timezone.utc)

    tasks = db.query(WorkflowTask).filter(WorkflowTask.workflow_id == wf.id, WorkflowTask.status.in_(["pending", "running", "blocked"])).all()
    for t in tasks:
        t.status = "skipped"

    wf.status = "cancelled"
    wf.completed_at = datetime.now(timezone.utc)
    emit_workflow_event(
        db,
        organization_id,
        wf.id,
        "workflow.cancelled",
        f"Workflow {wf.workflow_code} cancelled with compensation actions.",
        agent_code="master_orchestrator",
    )
    record_audit_log(
        db,
        organization_id=organization_id,
        actor_type="user",
        actor_id=actor_id,
        action="workflow.cancelled",
        resource_type="workflow",
        resource_id=wf.id,
        workflow_id=wf.id,
    )
    db.commit()
    return wf


def terminate_and_purge_workflow(db: Session, organization_id: str, workflow_id: str, actor_id: str) -> dict[str, Any]:
    """
    Terminate a workflow (at any stage) and completely roll back & clear its entire process:
    - Release reserved inventory & remove workflow inventory movements
    - Restore assigned vehicles & drivers back to 'available'
    - Restore employee workload percentages & remove operational tasks/allocations
    - Delete deliveries, delivery assignments, shipments, orders, order items
    - Delete schedules, receipts, invoices, expenses, transactions, purchase requests, notifications
    - Reset any agents locked onto this workflow back to 'idle'
    - Purge workflow DAG tasks, dependencies, messages, checkpoints, approvals, memory, and workflow record
    """
    wf = db.query(Workflow).filter(Workflow.id == workflow_id, Workflow.organization_id == organization_id).first()
    if not wf:
        raise ValueError("Workflow not found.")

    wf_code = wf.workflow_code
    purged_summary: dict[str, int] = {}

    # 1. Release inventory reservations made by this workflow
    reserve_moves = (
        db.query(InventoryMovement)
        .filter(
            InventoryMovement.organization_id == organization_id,
            InventoryMovement.reference_id == wf.id,
            InventoryMovement.movement_type == "reserve",
        )
        .all()
    )
    released_moves = (
        db.query(InventoryMovement)
        .filter(
            InventoryMovement.organization_id == organization_id,
            InventoryMovement.reference_id == wf.id,
            InventoryMovement.movement_type == "release",
        )
        .all()
    )
    net_reserved: dict[str, int] = {}
    for m in reserve_moves:
        net_reserved[m.inventory_id] = net_reserved.get(m.inventory_id, 0) + m.quantity
    for m in released_moves:
        net_reserved[m.inventory_id] = net_reserved.get(m.inventory_id, 0) - m.quantity

    for inv_id, qty in net_reserved.items():
        if qty > 0:
            inv = db.query(Inventory).filter(Inventory.id == inv_id, Inventory.organization_id == organization_id).first()
            if inv:
                inv.quantity_reserved = max(0, inv.quantity_reserved - qty)

    purged_summary["inventory_movements"] = (
        db.query(InventoryMovement)
        .filter(InventoryMovement.organization_id == organization_id, InventoryMovement.reference_id == wf.id)
        .delete(synchronize_session=False)
    )

    # 2. Restore vehicles & drivers and remove vehicle assignments
    vas = (
        db.query(VehicleAssignment)
        .filter(VehicleAssignment.organization_id == organization_id, VehicleAssignment.origin_workflow_id == wf.id)
        .all()
    )
    for va in vas:
        veh = db.query(Vehicle).filter(Vehicle.id == va.vehicle_id).first()
        if veh and veh.status == "assigned":
            veh.status = "available"
        if va.driver_id:
            drv = db.query(Driver).filter(Driver.id == va.driver_id).first()
            if drv and drv.status == "assigned":
                drv.status = "available"
    purged_summary["vehicle_assignments"] = (
        db.query(VehicleAssignment)
        .filter(VehicleAssignment.organization_id == organization_id, VehicleAssignment.origin_workflow_id == wf.id)
        .delete(synchronize_session=False)
    )

    # 3. Restore employee workloads and remove employee assignments & tasks
    eas = (
        db.query(EmployeeAssignment)
        .filter(EmployeeAssignment.organization_id == organization_id, EmployeeAssignment.origin_workflow_id == wf.id)
        .all()
    )
    for ea in eas:
        emp = db.query(Employee).filter(Employee.id == ea.employee_id).first()
        if emp:
            emp.current_workload_pct = max(0.0, round(emp.current_workload_pct - float(ea.workload_pct or 0.0), 1))
    purged_summary["employee_assignments"] = (
        db.query(EmployeeAssignment)
        .filter(EmployeeAssignment.organization_id == organization_id, EmployeeAssignment.origin_workflow_id == wf.id)
        .delete(synchronize_session=False)
    )
    purged_summary["operational_tasks"] = (
        db.query(OperationalTask)
        .filter(OperationalTask.organization_id == organization_id, OperationalTask.origin_workflow_id == wf.id)
        .delete(synchronize_session=False)
    )

    # 4. Remove finance, procurement, schedule, and notification artifacts linked to workflow
    purged_summary["receipts"] = (
        db.query(Receipt)
        .filter(Receipt.organization_id == organization_id, Receipt.origin_workflow_id == wf.id)
        .delete(synchronize_session=False)
    )
    purged_summary["invoices"] = (
        db.query(Invoice)
        .filter(Invoice.organization_id == organization_id, Invoice.origin_workflow_id == wf.id)
        .delete(synchronize_session=False)
    )
    purged_summary["expenses"] = (
        db.query(Expense)
        .filter(Expense.organization_id == organization_id, Expense.origin_workflow_id == wf.id)
        .delete(synchronize_session=False)
    )
    purged_summary["transactions"] = (
        db.query(Transaction)
        .filter(Transaction.organization_id == organization_id, Transaction.origin_workflow_id == wf.id)
        .delete(synchronize_session=False)
    )
    purged_summary["purchase_orders"] = (
        db.query(PurchaseOrder)
        .filter(PurchaseOrder.organization_id == organization_id, PurchaseOrder.origin_workflow_id == wf.id)
        .delete(synchronize_session=False)
    )
    purged_summary["purchase_requests"] = (
        db.query(PurchaseRequest)
        .filter(PurchaseRequest.organization_id == organization_id, PurchaseRequest.origin_workflow_id == wf.id)
        .delete(synchronize_session=False)
    )
    purged_summary["schedules"] = (
        db.query(Schedule)
        .filter(Schedule.organization_id == organization_id, Schedule.origin_workflow_id == wf.id)
        .delete(synchronize_session=False)
    )
    purged_summary["notifications"] = (
        db.query(Notification)
        .filter(Notification.organization_id == organization_id, Notification.origin_workflow_id == wf.id)
        .delete(synchronize_session=False)
    )

    # 5. Remove logistics records (assignments -> deliveries -> shipments -> order_items -> orders)
    purged_summary["delivery_assignments"] = (
        db.query(DeliveryAssignment)
        .filter(DeliveryAssignment.organization_id == organization_id, DeliveryAssignment.origin_workflow_id == wf.id)
        .delete(synchronize_session=False)
    )
    purged_summary["deliveries"] = (
        db.query(Delivery)
        .filter(Delivery.organization_id == organization_id, Delivery.origin_workflow_id == wf.id)
        .delete(synchronize_session=False)
    )
    purged_summary["shipments"] = (
        db.query(Shipment)
        .filter(Shipment.organization_id == organization_id, Shipment.origin_workflow_id == wf.id)
        .delete(synchronize_session=False)
    )
    wf_orders = db.query(Order.id).filter(Order.organization_id == organization_id, Order.origin_workflow_id == wf.id).all()
    wf_order_ids = [row[0] for row in wf_orders]
    if wf_order_ids:
        db.query(OrderItem).filter(OrderItem.order_id.in_(wf_order_ids)).delete(synchronize_session=False)
    purged_summary["orders"] = (
        db.query(Order)
        .filter(Order.organization_id == organization_id, Order.origin_workflow_id == wf.id)
        .delete(synchronize_session=False)
    )

    # 6. Reset agents pointing at this workflow
    locked_agents = (
        db.query(Agent)
        .filter(Agent.organization_id == organization_id, Agent.current_workflow_id == wf.id)
        .all()
    )
    for ag in locked_agents:
        ag.status = "idle"
        ag.current_task = None
        ag.current_workflow_id = None

    # 7. Purge workflow AI execution tables
    db.query(WorkflowDependency).filter(WorkflowDependency.workflow_id == wf.id).delete(synchronize_session=False)
    db.query(AgentMessage).filter(AgentMessage.workflow_id == wf.id).delete(synchronize_session=False)
    db.query(AgentExecution).filter(AgentExecution.workflow_id == wf.id).delete(synchronize_session=False)
    db.query(WorkflowEvent).filter(WorkflowEvent.workflow_id == wf.id).delete(synchronize_session=False)
    db.query(WorkflowCheckpoint).filter(WorkflowCheckpoint.workflow_id == wf.id).delete(synchronize_session=False)
    db.query(Approval).filter(Approval.workflow_id == wf.id).delete(synchronize_session=False)
    db.query(WorkflowMemory).filter(WorkflowMemory.workflow_id == wf.id).delete(synchronize_session=False)
    db.query(WorkflowTask).filter(WorkflowTask.workflow_id == wf.id).delete(synchronize_session=False)
    db.delete(wf)

    # Remove from MongoDB mirror if configured
    mongo_db = get_mongo_db()
    if mongo_db is not None:
        try:
            mongo_db["workflows"].delete_one({"_id": workflow_id})
            mongo_db["agent_messages"].delete_many({"workflow_id": workflow_id})
        except Exception:
            pass

    record_audit_log(
        db,
        organization_id=organization_id,
        actor_type="user",
        actor_id=actor_id,
        action="workflow.terminated_and_purged",
        resource_type="workflow",
        resource_id=workflow_id,
        details={"workflow_code": wf_code, "purged": purged_summary},
    )
    db.commit()

    event_bus.publish(
        organization_id,
        "workflow.purged",
        {"workflow_id": workflow_id, "workflow_code": wf_code, "purged": purged_summary},
    )
    return {"terminated_and_purged": True, "workflow_id": workflow_id, "workflow_code": wf_code, "purged": purged_summary}

