from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from sqlalchemy.orm import Session

from app.business.finance_service import (
    create_customer_invoice,
    create_operational_receipt,
    record_estimated_transport_expense,
)
from app.business.inventory_service import (
    check_stock_availability,
    find_warehouse_by_location,
    reserve_inventory_units,
)
from app.business.logistics_service import create_batch_delivery_operation
from app.business.notification_service import send_notification
from app.business.procurement_service import create_low_stock_purchase_request
from app.business.scheduling_service import create_schedule_entry
from app.business.transport_service import evaluate_fleet_capacity, persist_vehicle_assignments
from app.business.workforce_service import evaluate_workforce_allocation, persist_employee_allocations
from app.memory.rag import retrieve_relevant_policies_and_sops
from app.models import (
    Approval,
    Customer,
    Delivery,
    EmployeeAssignment,
    Expense,
    InventoryMovement,
    Notification,
    Order,
    Product,
    PurchaseRequest,
    Receipt,
    Schedule,
    Shipment,
    VehicleAssignment,
)
from app.policies.guard import evaluate_operation_policies
from app.tools.registry import tool_registry


@tool_registry.register(
    name="retrieve_sop_context",
    description="Retrieve relevant company policies and SOPs via RAG semantic search.",
    permission_required="command:execute",
)
def tool_retrieve_sop_context(db: Session, organization_id: str, query: str) -> dict[str, Any]:
    return retrieve_relevant_policies_and_sops(db, organization_id, query)


@tool_registry.register(
    name="check_warehouse_stock",
    description="Locate warehouse and validate available inventory without over-allocation.",
    permission_required="inventory:write",
)
def tool_check_warehouse_stock(
    db: Session,
    organization_id: str,
    location_hint: str,
    required_units: int,
    product_hint: str | None = None,
) -> dict[str, Any]:
    wh = find_warehouse_by_location(db, organization_id, location_hint)
    if not wh:
        return {"found": False, "sufficient": False, "error": f"No active warehouse matched '{location_hint}'."}
    stock = check_stock_availability(db, organization_id, wh.id, required_units)

    chosen_item = None
    if product_hint:
        hint = product_hint.lower()
        for item in stock["items"]:
            if hint in item["product_name"].lower() or hint in item["sku"].lower():
                chosen_item = item
                break
    if not chosen_item and stock["items"]:
        # Prefer the top item that alone satisfies required_units, or top item overall
        chosen_item = next((i for i in stock["items"] if i["available"] >= required_units), stock["items"][0])

    return {
        "found": True,
        "warehouse_id": wh.id,
        "warehouse_code": wh.code,
        "warehouse_name": wh.name,
        "warehouse_city": wh.city,
        "sufficient_for_single_sku": bool(chosen_item and chosen_item["available"] >= required_units),
        "sufficient_total": stock["sufficient"],
        "total_available": stock["total_available"],
        "chosen_product": chosen_item,
        "low_stock_items": stock["low_stock_items"],
    }


@tool_registry.register(
    name="reserve_inventory",
    description="Atomically reserve product inventory units for a workflow.",
    permission_required="inventory:write",
)
def tool_reserve_inventory(
    db: Session,
    organization_id: str,
    warehouse_id: str,
    product_id: str,
    quantity: int,
    workflow_id: str,
) -> dict[str, Any]:
    inv = reserve_inventory_units(
        db=db,
        organization_id=organization_id,
        warehouse_id=warehouse_id,
        product_id=product_id,
        quantity=quantity,
        workflow_id=workflow_id,
        notes=f"Reserved by Inventory Agent for workflow {workflow_id}",
    )
    return {
        "inventory_id": inv.id,
        "warehouse_id": inv.warehouse_id,
        "product_id": inv.product_id,
        "reserved_quantity": quantity,
        "remaining_available": inv.quantity_available,
        "low_stock_triggered": inv.quantity_available < inv.min_stock_level,
    }


@tool_registry.register(
    name="fetch_target_customers",
    description="Select active enterprise customers matching city/count requirements.",
    permission_required="crm:write",
)
def tool_fetch_target_customers(
    db: Session,
    organization_id: str,
    city: str | None,
    count: int,
) -> dict[str, Any]:
    q = db.query(Customer).filter(
        Customer.organization_id == organization_id,
        Customer.deleted_at.is_(None),
        Customer.status == "active",
    )
    if city:
        matched = q.filter(Customer.city.ilike(f"%{city}%")).limit(count).all()
        customers = matched if matched else q.limit(count).all()
    else:
        customers = q.limit(count).all()

    return {
        "requested_count": count,
        "matched_count": len(customers),
        "shortfall": max(0, count - len(customers)),
        "customers": [
            {
                "id": c.id,
                "code": c.code,
                "name": c.name,
                "company": c.company,
                "email": c.email,
                "phone": c.phone,
                "city": c.city,
                "zone": c.zone,
                "address": c.address,
            }
            for c in customers
        ],
    }


@tool_registry.register(
    name="check_fleet_capacity",
    description="Evaluate available vehicles and drivers against required delivery volume and detect capacity constraints.",
    permission_required="transport:write",
)
def tool_check_fleet_capacity(
    db: Session,
    organization_id: str,
    required_units: int,
    city: str | None,
    window_start: datetime,
    window_end: datetime,
) -> dict[str, Any]:
    return evaluate_fleet_capacity(
        db=db,
        organization_id=organization_id,
        required_units=required_units,
        city=city,
        window_start=window_start,
        window_end=window_end,
    )


@tool_registry.register(
    name="assign_vehicles_and_drivers",
    description="Persist vehicle and driver assignments for the workflow.",
    permission_required="transport:write",
)
def tool_assign_vehicles_and_drivers(
    db: Session,
    organization_id: str,
    allocations: list[dict[str, Any]],
    start_time: datetime,
    end_time: datetime,
    workflow_id: str,
) -> dict[str, Any]:
    created = persist_vehicle_assignments(
        db=db,
        organization_id=organization_id,
        allocations=allocations,
        start_time=start_time,
        end_time=end_time,
        workflow_id=workflow_id,
    )
    return {
        "assigned_count": len(created),
        "vehicle_assignment_ids": [va.id for va in created],
    }


@tool_registry.register(
    name="check_employee_availability",
    description="Evaluate staff availability, skills, and workload caps.",
    permission_required="workforce:write",
)
def tool_check_employee_availability(
    db: Session,
    organization_id: str,
    departments: list[str] | None,
    needed_count: int = 4,
) -> dict[str, Any]:
    return evaluate_workforce_allocation(
        db=db,
        organization_id=organization_id,
        departments=departments,
        needed_count=needed_count,
    )


@tool_registry.register(
    name="allocate_employees",
    description="Persist employee assignments and operational tasks.",
    permission_required="workforce:write",
)
def tool_allocate_employees(
    db: Session,
    organization_id: str,
    selected: list[dict[str, Any]],
    assigned_date: datetime,
    workflow_id: str,
) -> dict[str, Any]:
    created = persist_employee_allocations(
        db=db,
        organization_id=organization_id,
        selected=selected,
        assigned_date=assigned_date,
        workflow_id=workflow_id,
    )
    return {
        "allocated_count": len(created),
        "employee_assignment_ids": [ea.id for ea in created],
    }


@tool_registry.register(
    name="create_delivery_orders",
    description="Create persistent orders, shipment, deliveries, and resource assignments.",
    permission_required="logistics:write",
)
def tool_create_delivery_orders(
    db: Session,
    organization_id: str,
    warehouse_id: str,
    customer_ids: list[str],
    product_id: str,
    total_units: int,
    scheduled_date: datetime,
    vehicle_allocations: list[dict[str, Any]],
    employees: list[dict[str, Any]],
    workflow_id: str,
) -> dict[str, Any]:
    customers = (
        db.query(Customer)
        .filter(Customer.organization_id == organization_id, Customer.id.in_(customer_ids))
        .all()
    )
    product = db.query(Product).filter(Product.id == product_id, Product.organization_id == organization_id).first()
    if not product:
        raise ValueError("Target product not found.")

    res = create_batch_delivery_operation(
        db=db,
        organization_id=organization_id,
        warehouse_id=warehouse_id,
        customers=customers,
        product=product,
        total_units=total_units,
        scheduled_date=scheduled_date,
        vehicle_allocations=vehicle_allocations,
        employees=employees,
        workflow_id=workflow_id,
    )
    return {
        "shipment_id": res["shipment"].id,
        "shipment_code": res["shipment"].shipment_code,
        "orders_created": len(res["orders"]),
        "deliveries_created": len(res["deliveries"]),
        "order_ids": [o.id for o in res["orders"]],
        "delivery_ids": [d.id for d in res["deliveries"]],
    }


@tool_registry.register(
    name="create_operational_schedules",
    description="Create conflict-free delivery, vehicle, and employee schedule entries.",
    permission_required="workforce:write",
)
def tool_create_operational_schedules(
    db: Session,
    organization_id: str,
    vehicle_allocations: list[dict[str, Any]],
    employees: list[dict[str, Any]],
    start_time: datetime,
    end_time: datetime,
    location: str,
    workflow_id: str,
) -> dict[str, Any]:
    created_ids: list[str] = []
    shifted_count = 0

    for idx, va in enumerate(vehicle_allocations):
        sched, shifted = create_schedule_entry(
            db=db,
            organization_id=organization_id,
            title=f"Dispatch Wave #{idx + 1}: {va.get('vehicle_name')} ({va.get('allocated_units')} units)",
            schedule_type="vehicle",
            start_time=start_time,
            end_time=end_time,
            resource_type="vehicle",
            resource_id=va.get("vehicle_id"),
            location=location,
            workflow_id=workflow_id,
            metadata_json={"driver_name": va.get("driver_name"), "registration_no": va.get("registration_no")},
        )
        created_ids.append(sched.id)
        if shifted:
            shifted_count += 1

    for emp in employees:
        sched, shifted = create_schedule_entry(
            db=db,
            organization_id=organization_id,
            title=f"Ops Shift: {emp.get('full_name')} ({emp.get('role_title')})",
            schedule_type="employee",
            start_time=start_time - timedelta(minutes=30),
            end_time=end_time,
            resource_type="employee",
            resource_id=emp.get("employee_id"),
            location=location,
            workflow_id=workflow_id,
        )
        created_ids.append(sched.id)
        if shifted:
            shifted_count += 1

    return {
        "schedules_created": len(created_ids),
        "conflicts_auto_shifted": shifted_count,
        "schedule_ids": created_ids,
    }


@tool_registry.register(
    name="record_estimated_expense",
    description="Record estimated transportation expense and itemized delivery/transport receipts.",
    permission_required="finance:write",
)
def tool_record_estimated_expense_and_receipts(
    db: Session,
    organization_id: str,
    estimated_transport_cost: float,
    vehicle_allocations: list[dict[str, Any]],
    order_ids: list[str],
    workflow_id: str,
) -> dict[str, Any]:
    exp = record_estimated_transport_expense(
        db=db,
        organization_id=organization_id,
        amount=estimated_transport_cost,
        description=f"Estimated multi-vehicle fleet transportation cost across {len(vehicle_allocations)} vehicle(s)",
        workflow_id=workflow_id,
        vehicle_id=vehicle_allocations[0]["vehicle_id"] if vehicle_allocations else None,
        category="transportation",
    )

    transport_receipt = create_operational_receipt(
        db=db,
        organization_id=organization_id,
        party_name="Internal Fleet Operations (Transport Estimate)",
        total_amount=estimated_transport_cost,
        receipt_type="expense_receipt",
        workflow_id=workflow_id,
        is_estimate=True,
        payment_mode="Estimated Operational Cost (Unsettled)",
        line_items=[
            {
                "description": f"{va.get('vehicle_name')} ({va.get('registration_no')}) — {va.get('estimated_distance_km')} km",
                "quantity": 1,
                "unit_price": va.get("estimated_cost", 0.0),
                "amount": va.get("estimated_cost", 0.0),
            }
            for va in vehicle_allocations
        ],
    )

    customer_receipt_ids: list[str] = []
    invoice_ids: list[str] = []
    orders = db.query(Order).filter(Order.id.in_(order_ids)).all()
    for ord_obj in orders:
        cust = db.query(Customer).filter(Customer.id == ord_obj.customer_id).first()
        rcpt = create_operational_receipt(
            db=db,
            organization_id=organization_id,
            party_name=cust.company if cust else "Enterprise Client",
            total_amount=ord_obj.total_amount,
            receipt_type="delivery_receipt",
            customer_id=ord_obj.customer_id,
            order_id=ord_obj.id,
            workflow_id=workflow_id,
            is_estimate=False,
            payment_mode="Issued Against Delivery Order (Net 15)",
            line_items=[
                {
                    "description": f"Order {ord_obj.order_number} ({ord_obj.total_units} units)",
                    "quantity": ord_obj.total_units,
                    "unit_price": round(ord_obj.total_amount / max(1, ord_obj.total_units), 2),
                    "amount": ord_obj.total_amount,
                }
            ],
        )
        inv = create_customer_invoice(
            db=db,
            organization_id=organization_id,
            customer_id=ord_obj.customer_id,
            order_id=ord_obj.id,
            amount=ord_obj.total_amount,
            workflow_id=workflow_id,
            due_date=datetime.now(timezone.utc) + timedelta(days=15),
        )
        customer_receipt_ids.append(rcpt.id)
        invoice_ids.append(inv.id)

    return {
        "expense_id": exp.id,
        "expense_code": exp.expense_code,
        "estimated_transport_cost": estimated_transport_cost,
        "is_estimate": True,
        "transport_receipt_id": transport_receipt.id,
        "customer_receipts_created": len(customer_receipt_ids),
        "customer_receipt_ids": customer_receipt_ids,
        "invoices_created": len(invoice_ids),
    }


@tool_registry.register(
    name="evaluate_company_policies",
    description="Evaluate compliance rules and determine whether human approval is required.",
    permission_required="approvals:decide",
)
def tool_evaluate_company_policies(
    db: Session,
    organization_id: str,
    estimated_cost: float,
    customer_count: int,
    total_units: int,
    max_assigned_workload_pct: float,
) -> dict[str, Any]:
    res = evaluate_operation_policies(
        db=db,
        organization_id=organization_id,
        estimated_cost=estimated_cost,
        customer_count=customer_count,
        total_units=total_units,
        max_assigned_workload_pct=max_assigned_workload_pct,
    )
    return {
        "requires_approval": res.requires_approval,
        "risk_level": res.risk_level,
        "triggered_policies": res.triggered_policies,
        "reasons": res.reasons,
    }


@tool_registry.register(
    name="create_purchase_request",
    description="Create low-stock-triggered purchase request with preferred supplier.",
    permission_required="procurement:write",
    is_sensitive=True,
)
def tool_create_purchase_request(
    db: Session,
    organization_id: str,
    product_id: str,
    warehouse_id: str,
    quantity: int,
    reason: str,
    workflow_id: str,
) -> dict[str, Any]:
    pr = create_low_stock_purchase_request(
        db=db,
        organization_id=organization_id,
        product_id=product_id,
        warehouse_id=warehouse_id,
        quantity=quantity,
        reason=reason,
        workflow_id=workflow_id,
    )
    return {
        "purchase_request_id": pr.id,
        "request_number": pr.request_number,
        "estimated_cost": pr.estimated_cost,
        "approval_status": pr.approval_status,
    }


@tool_registry.register(
    name="dispatch_notifications",
    description="Send tracked notifications to customers and operators across configured channels.",
    permission_required="crm:write",
    is_sensitive=True,
)
def tool_dispatch_notifications(
    db: Session,
    organization_id: str,
    customers: list[dict[str, Any]],
    scheduled_label: str,
    warehouse_name: str,
    workflow_id: str,
) -> dict[str, Any]:
    in_app_count = 0
    email_status_counts: dict[str, int] = {}
    notification_ids: list[str] = []

    for cust in customers:
        title = f"Scheduled Delivery Confirmation — {cust.get('company')}"
        msg = (
            f"Dear {cust.get('name')}, your scheduled delivery from {warehouse_name} "
            f"is planned for {scheduled_label}. Zone: {cust.get('zone')}."
        )
        n_in = send_notification(
            db=db,
            organization_id=organization_id,
            recipient_type="customer",
            recipient_id=cust.get("id"),
            recipient_name=cust.get("company") or cust.get("name", "Customer"),
            recipient_contact=cust.get("email", ""),
            channel="in_app",
            title=title,
            message=msg,
            workflow_id=workflow_id,
        )
        notification_ids.append(n_in.id)
        in_app_count += 1

        n_email = send_notification(
            db=db,
            organization_id=organization_id,
            recipient_type="customer",
            recipient_id=cust.get("id"),
            recipient_name=cust.get("company") or cust.get("name", "Customer"),
            recipient_contact=cust.get("email", ""),
            channel="email",
            title=title,
            message=msg,
            workflow_id=workflow_id,
        )
        notification_ids.append(n_email.id)
        email_status_counts[n_email.delivery_status] = email_status_counts.get(n_email.delivery_status, 0) + 1

    return {
        "customers_targeted": len(customers),
        "in_app_notifications_created": in_app_count,
        "external_email_status_breakdown": email_status_counts,
        "notification_ids": notification_ids,
    }


@tool_registry.register(
    name="verify_persisted_records",
    description="Query database tables to verify every record created by a workflow before reporting.",
    permission_required="workflow:read",
)
def tool_verify_persisted_records(db: Session, organization_id: str, workflow_id: str) -> dict[str, Any]:
    orders = db.query(Order).filter(Order.organization_id == organization_id, Order.origin_workflow_id == workflow_id).count()
    shipments = db.query(Shipment).filter(Shipment.organization_id == organization_id, Shipment.origin_workflow_id == workflow_id).count()
    deliveries = db.query(Delivery).filter(Delivery.organization_id == organization_id, Delivery.origin_workflow_id == workflow_id).count()
    veh_assigns = db.query(VehicleAssignment).filter(VehicleAssignment.organization_id == organization_id, VehicleAssignment.origin_workflow_id == workflow_id).count()
    emp_assigns = db.query(EmployeeAssignment).filter(EmployeeAssignment.organization_id == organization_id, EmployeeAssignment.origin_workflow_id == workflow_id).count()
    schedules = db.query(Schedule).filter(Schedule.organization_id == organization_id, Schedule.origin_workflow_id == workflow_id).count()
    expenses = db.query(Expense).filter(Expense.organization_id == organization_id, Expense.origin_workflow_id == workflow_id).count()
    receipts = db.query(Receipt).filter(Receipt.organization_id == organization_id, Receipt.origin_workflow_id == workflow_id).count()
    movements = db.query(InventoryMovement).filter(InventoryMovement.organization_id == organization_id, InventoryMovement.reference_id == workflow_id).count()
    prs = db.query(PurchaseRequest).filter(PurchaseRequest.organization_id == organization_id, PurchaseRequest.origin_workflow_id == workflow_id).count()
    notifs = db.query(Notification).filter(Notification.organization_id == organization_id, Notification.origin_workflow_id == workflow_id).count()
    approvals = db.query(Approval).filter(Approval.organization_id == organization_id, Approval.workflow_id == workflow_id).count()

    return {
        "orders": orders,
        "shipments": shipments,
        "deliveries": deliveries,
        "vehicle_assignments": veh_assigns,
        "employee_assignments": emp_assigns,
        "schedules": schedules,
        "expenses": expenses,
        "receipts": receipts,
        "inventory_movements": movements,
        "purchase_requests": prs,
        "notifications": notifs,
        "approvals": approvals,
    }

