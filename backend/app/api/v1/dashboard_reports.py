from __future__ import annotations

import asyncio
import json
from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import CurrentUserContext, get_current_user, require_permission
from app.core.database import get_db
from app.core.security import decode_access_token
from app.events.bus import event_bus
from app.models import (
    Agent,
    Approval,
    AuditLog,
    Delivery,
    Department,
    Employee,
    Expense,
    Inventory,
    OperationalTask,
    Order,
    Payment,
    Product,
    PurchaseOrder,
    PurchaseRequest,
    Vehicle,
    Workflow,
    WorkflowEvent,
    WorkflowTask,
)

router = APIRouter(tags=["Dashboard, Reports & Realtime Events"])


@router.get("/dashboard/overview")
def get_dashboard_overview(
    current_user: CurrentUserContext = Depends(require_permission("workflow:read")),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    total_orders = db.query(Order).filter(Order.organization_id == org_id, Order.deleted_at.is_(None)).count()
    total_deliveries = db.query(Delivery).filter(Delivery.organization_id == org_id, Delivery.deleted_at.is_(None)).count()
    successful_deliveries = (
        db.query(Delivery)
        .filter(Delivery.organization_id == org_id, Delivery.deleted_at.is_(None), Delivery.status == "delivered")
        .count()
    )
    pending_deliveries = (
        db.query(Delivery)
        .filter(
            Delivery.organization_id == org_id,
            Delivery.deleted_at.is_(None),
            Delivery.status.in_(["pending", "planned", "assigned", "in_transit"]),
        )
        .count()
    )
    active_workflows = (
        db.query(Workflow)
        .filter(Workflow.organization_id == org_id, Workflow.status.in_(["understanding", "planned", "awaiting_approval", "running", "replanning"]))
        .count()
    )
    total_workflows = db.query(Workflow).filter(Workflow.organization_id == org_id).count()
    completed_workflows = db.query(Workflow).filter(Workflow.organization_id == org_id, Workflow.status == "completed").count()
    failed_workflows = db.query(Workflow).filter(Workflow.organization_id == org_id, Workflow.status == "failed").count()
    pending_approvals = db.query(Approval).filter(Approval.organization_id == org_id, Approval.status == "pending").count()

    active_agents = (
        db.query(Agent)
        .filter(Agent.organization_id == org_id, Agent.status.in_(["thinking", "planning", "working", "waiting_for_approval"]))
        .count()
    )

    total_expenses = float(
        db.query(func.coalesce(func.sum(Expense.amount), 0.0))
        .filter(Expense.organization_id == org_id, Expense.deleted_at.is_(None))
        .scalar()
        or 0.0
    )
    actual_expenses = float(
        db.query(func.coalesce(func.sum(Expense.amount), 0.0))
        .filter(Expense.organization_id == org_id, Expense.deleted_at.is_(None), Expense.is_estimate.is_(False))
        .scalar()
        or 0.0
    )
    estimated_expenses = float(
        db.query(func.coalesce(func.sum(Expense.amount), 0.0))
        .filter(Expense.organization_id == org_id, Expense.deleted_at.is_(None), Expense.is_estimate.is_(True))
        .scalar()
        or 0.0
    )
    settled_revenue = float(
        db.query(func.coalesce(func.sum(Payment.amount), 0.0))
        .filter(Payment.organization_id == org_id, Payment.status == "settled")
        .scalar()
        or 0.0
    )

    employees = db.query(Employee).filter(Employee.organization_id == org_id, Employee.deleted_at.is_(None)).all()
    employee_util = round(sum(e.current_workload_pct for e in employees) / len(employees), 1) if employees else 0.0

    vehicles = db.query(Vehicle).filter(Vehicle.organization_id == org_id, Vehicle.deleted_at.is_(None)).all()
    busy_vehicles = sum(1 for v in vehicles if v.status in {"assigned", "in_transit"})
    vehicle_util = round((busy_vehicles / len(vehicles)) * 100.0, 1) if vehicles else 0.0

    avg_duration = float(
        db.query(func.coalesce(func.avg(Workflow.duration_ms), 0.0))
        .filter(Workflow.organization_id == org_id, Workflow.duration_ms.isnot(None))
        .scalar()
        or 0.0
    )

    # Charts backed by real DB groupings
    delivery_by_status = [
        {"status": s, "count": c}
        for s, c in db.query(Delivery.status, func.count(Delivery.id))
        .filter(Delivery.organization_id == org_id, Delivery.deleted_at.is_(None))
        .group_by(Delivery.status)
        .all()
    ]
    delivery_by_zone = [
        {"zone": z or "Metro", "units": int(u or 0), "deliveries": int(c or 0)}
        for z, u, c in db.query(Delivery.route_zone, func.sum(Delivery.product_units), func.count(Delivery.id))
        .filter(Delivery.organization_id == org_id, Delivery.deleted_at.is_(None))
        .group_by(Delivery.route_zone)
        .all()
    ]
    agent_perf = [
        {
            "agent": a.name.replace(" Agent", ""),
            "executions": a.execution_count,
            "success": a.success_count,
            "errors": a.error_count,
        }
        for a in db.query(Agent).filter(Agent.organization_id == org_id).order_by(Agent.execution_count.desc()).all()
    ]
    employee_workload = [
        {"name": e.full_name.split()[0], "department": e.department, "workload": e.current_workload_pct}
        for e in employees
    ]
    expense_breakdown = [
        {"category": cat, "amount": round(float(amt or 0.0), 2)}
        for cat, amt in db.query(Expense.category, func.sum(Expense.amount))
        .filter(Expense.organization_id == org_id, Expense.deleted_at.is_(None))
        .group_by(Expense.category)
        .all()
    ]

    recent_events = (
        db.query(WorkflowEvent)
        .filter(WorkflowEvent.organization_id == org_id)
        .order_by(WorkflowEvent.created_at.desc())
        .limit(12)
        .all()
    )
    recent_audits = (
        db.query(AuditLog)
        .filter(AuditLog.organization_id == org_id)
        .order_by(AuditLog.created_at.desc())
        .limit(10)
        .all()
    )

    active_orders = db.query(Order).filter(Order.organization_id == org_id, Order.deleted_at.is_(None), Order.status.in_(["planned", "confirmed", "in_transit"])).count()
    pending_pos = db.query(PurchaseOrder).filter(PurchaseOrder.organization_id == org_id, PurchaseOrder.deleted_at.is_(None), PurchaseOrder.status.in_(["draft", "approved", "ordered"])).count()
    inv_rows_val = (
        db.query(Inventory, Product)
        .join(Product, Inventory.product_id == Product.id)
        .filter(Inventory.organization_id == org_id, Product.deleted_at.is_(None))
        .all()
    )
    inventory_value = round(sum(i.quantity_on_hand * p.unit_price for i, p in inv_rows_val), 2)
    available_employees = sum(1 for e in employees if e.availability_status == "available" and e.current_workload_pct < 85.0)
    pending_tasks_count = db.query(OperationalTask).filter(OperationalTask.organization_id == org_id, OperationalTask.deleted_at.is_(None), OperationalTask.status.in_(["pending", "assigned"])).count()
    completed_tasks_count = db.query(OperationalTask).filter(OperationalTask.organization_id == org_id, OperationalTask.deleted_at.is_(None), OperationalTask.status == "completed").count()
    total_agents = db.query(Agent).filter(Agent.organization_id == org_id).count()
    wf_success_rate = round((completed_workflows / max(1, completed_workflows + failed_workflows)) * 100.0, 1) if (completed_workflows + failed_workflows) > 0 else 100.0
    delivery_rate = round((successful_deliveries / max(1, total_deliveries)) * 100.0, 1) if total_deliveries > 0 else 100.0
    operational_efficiency = round((wf_success_rate * 0.6) + (delivery_rate * 0.4), 1)

    dept_perf_map: dict[str, dict] = {}
    for e in employees:
        d = dept_perf_map.setdefault(e.department, {"department": e.department, "staff": 0, "avg_workload": 0.0, "tasks_completed": 0})
        d["staff"] += 1
        d["avg_workload"] += e.current_workload_pct
        d["tasks_completed"] += e.tasks_completed
    dept_performance = [
        {"department": v["department"], "staff": v["staff"], "avg_workload": round(v["avg_workload"] / v["staff"], 1), "tasks_completed": v["tasks_completed"]}
        for v in dept_perf_map.values()
    ]
    workflow_by_status = [
        {"status": s, "count": c}
        for s, c in db.query(Workflow.status, func.count(Workflow.id))
        .filter(Workflow.organization_id == org_id)
        .group_by(Workflow.status)
        .all()
    ]
    inventory_status_chart = [
        {"sku": p.sku, "available": i.quantity_available, "reserved": i.quantity_reserved, "reorder": p.reorder_threshold}
        for i, p in inv_rows_val[:10]
    ]

    return {
        "kpis": {
            "total_orders": total_orders,
            "active_orders": active_orders,
            "pending_purchase_orders": pending_pos,
            "inventory_value": inventory_value,
            "total_deliveries": total_deliveries,
            "successful_deliveries": successful_deliveries,
            "pending_deliveries": pending_deliveries,
            "active_workflows": active_workflows,
            "total_workflows": total_workflows,
            "completed_workflows": completed_workflows,
            "failed_workflows": failed_workflows,
            "workflow_success_rate": wf_success_rate,
            "operational_efficiency": operational_efficiency,
            "pending_approvals": pending_approvals,
            "active_agents": active_agents,
            "total_agents": total_agents,
            "available_employees": available_employees,
            "total_employees": len(employees),
            "pending_tasks": pending_tasks_count,
            "completed_tasks": completed_tasks_count,
            "total_expenses": round(total_expenses, 2),
            "actual_expenses": round(actual_expenses, 2),
            "estimated_expenses": round(estimated_expenses, 2),
            "revenue": round(settled_revenue, 2),
            "employee_utilization": employee_util,
            "vehicle_utilization": vehicle_util,
            "avg_workflow_duration_ms": round(avg_duration, 1),
        },
        "charts": {
            "delivery_by_status": delivery_by_status,
            "delivery_by_zone": delivery_by_zone,
            "agent_performance": agent_perf,
            "employee_workload": employee_workload,
            "expense_breakdown": expense_breakdown,
            "department_performance": dept_performance,
            "workflow_by_status": workflow_by_status,
            "inventory_status": inventory_status_chart,
            "revenue_vs_expenses": [
                {"metric": "Settled Revenue", "amount": round(settled_revenue, 2)},
                {"metric": "Actual Expenses", "amount": round(actual_expenses, 2)},
                {"metric": "Estimated Expenses", "amount": round(estimated_expenses, 2)},
            ],
        },
        "activity_feed": [
            {
                "id": ev.id,
                "type": ev.event_type,
                "actor": ev.agent_code or "orchestrator",
                "message": ev.message,
                "workflow_id": ev.workflow_id,
                "created_at": ev.created_at.isoformat(),
            }
            for ev in recent_events
        ]
        + [
            {
                "id": au.id,
                "type": au.action,
                "actor": au.actor_id,
                "message": f"{au.action} on {au.resource_type}",
                "workflow_id": au.workflow_id,
                "created_at": au.created_at.isoformat(),
            }
            for au in recent_audits
        ],
    }


@router.get("/reports/summary")
def get_operational_reports(
    report_type: str = Query(default="all"),
    current_user: CurrentUserContext = Depends(require_permission("workflow:read")),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    overview = get_dashboard_overview(current_user=current_user, db=db)

    inv_rows = (
        db.query(Inventory, Product)
        .join(Product, Inventory.product_id == Product.id)
        .filter(Inventory.organization_id == org_id, Product.deleted_at.is_(None))
        .all()
    )
    inventory_report = [
        {
            "sku": p.sku,
            "product_name": p.name,
            "on_hand": i.quantity_on_hand,
            "reserved": i.quantity_reserved,
            "available": i.quantity_available,
            "low_stock": i.quantity_available < i.min_stock_level,
        }
        for i, p in inv_rows
    ]
    fleet_report = [
        {
            "registration_no": v.registration_no,
            "name": v.name,
            "vehicle_type": v.vehicle_type,
            "capacity_units": v.capacity_units,
            "status": v.status,
            "cost_per_km": v.cost_per_km,
        }
        for v in db.query(Vehicle).filter(Vehicle.organization_id == org_id, Vehicle.deleted_at.is_(None)).all()
    ]
    pr_count = db.query(PurchaseRequest).filter(PurchaseRequest.organization_id == org_id, PurchaseRequest.deleted_at.is_(None)).count()
    task_total = db.query(WorkflowTask).filter(WorkflowTask.organization_id == org_id).count()
    task_done = db.query(WorkflowTask).filter(WorkflowTask.organization_id == org_id, WorkflowTask.status == "completed").count()

    return {
        "report_type": report_type,
        "overview": overview,
        "inventory_report": inventory_report,
        "fleet_report": fleet_report,
        "procurement_requests_count": pr_count,
        "task_completion_rate": round((task_done / task_total) * 100.0, 1) if task_total else 100.0,
    }


@router.get("/events/stream")
async def stream_events(current_user: CurrentUserContext = Depends(get_current_user)):
    event_bus.bind_loop(asyncio.get_running_loop())
    queue = event_bus.subscribe(current_user.organization_id)

    async def generator():
        try:
            yield f"data: {json.dumps({'event_type': 'connected', 'organization_id': current_user.organization_id})}\n\n"
            while True:
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=20.0)
                    yield f"data: {json.dumps(msg, default=str)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            event_bus.unsubscribe(current_user.organization_id, queue)

    return StreamingResponse(generator(), media_type="text/event-stream")


@router.websocket("/events/ws")
async def websocket_events(websocket: WebSocket, token: str = Query(...)):
    try:
        payload = decode_access_token(token)
        org_id = payload.get("org_id")
        if not org_id:
            await websocket.close(code=4001)
            return
    except Exception:
        await websocket.close(code=4001)
        return

    await websocket.accept()
    event_bus.bind_loop(asyncio.get_running_loop())
    queue = event_bus.subscribe(org_id)
    try:
        await websocket.send_json({"event_type": "connected", "organization_id": org_id})
        while True:
            msg = await queue.get()
            await websocket.send_json(msg)
    except WebSocketDisconnect:
        pass
    finally:
        event_bus.unsubscribe(org_id, queue)

