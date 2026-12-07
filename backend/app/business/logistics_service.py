from __future__ import annotations

from datetime import datetime
import uuid
from typing import Any
from sqlalchemy.orm import Session

from app.models.business import Customer, Product
from app.models.operations import Delivery, DeliveryAssignment, Order, OrderItem, Shipment


def _code(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:6].upper()}"


def create_batch_delivery_operation(
    db: Session,
    organization_id: str,
    warehouse_id: str,
    customers: list[Customer],
    product: Product,
    total_units: int,
    scheduled_date: datetime,
    vehicle_allocations: list[dict[str, Any]],
    employees: list[dict[str, Any]],
    workflow_id: str | None = None,
) -> dict[str, Any]:
    if not customers:
        raise ValueError("At least one target customer is required.")
    if total_units <= 0:
        raise ValueError("Total units must be positive.")

    n_clients = len(customers)
    base_qty = total_units // n_clients
    remainder = total_units % n_clients

    shipment = Shipment(
        organization_id=organization_id,
        shipment_code=_code("SHP-BLR"),
        warehouse_id=warehouse_id,
        origin_workflow_id=workflow_id,
        route_summary=f"Multi-client dispatch across {n_clients} client(s)",
        total_units=total_units,
        status="assigned" if vehicle_allocations else "planned",
    )
    db.add(shipment)
    db.flush()

    created_orders: list[Order] = []
    created_deliveries: list[Delivery] = []

    for idx, cust in enumerate(customers):
        qty = base_qty + (1 if idx < remainder else 0)
        if qty == 0:
            qty = 1
        line_total = round(qty * product.unit_price, 2)

        order = Order(
            organization_id=organization_id,
            order_number=_code("ORD"),
            customer_id=cust.id,
            origin_warehouse_id=warehouse_id,
            origin_workflow_id=workflow_id,
            status="planned",
            total_units=qty,
            total_amount=line_total,
            requested_date=scheduled_date,
            notes=f"Auto-created by Agentic OS workflow {workflow_id or ''}".strip(),
        )
        db.add(order)
        db.flush()
        db.add(
            OrderItem(
                organization_id=organization_id,
                order_id=order.id,
                product_id=product.id,
                quantity=qty,
                unit_price=product.unit_price,
                subtotal=line_total,
            )
        )

        alloc = vehicle_allocations[idx % len(vehicle_allocations)] if vehicle_allocations else {}
        emp = employees[idx % len(employees)] if employees else {}

        delivery = Delivery(
            organization_id=organization_id,
            delivery_code=_code("DEL"),
            order_id=order.id,
            customer_id=cust.id,
            warehouse_id=warehouse_id,
            origin_workflow_id=workflow_id,
            route_zone=cust.zone or cust.city or "Standard",
            product_units=qty,
            distance_km=round(12.0 + (idx % 6) * 4.2, 1),
            scheduled_date=scheduled_date,
            status="assigned" if alloc else "planned",
            tracking_code=_code("TRK"),
            confirmation_notes="Scheduled via multi-agent orchestration",
        )
        db.add(delivery)
        db.flush()

        if alloc or emp:
            db.add(
                DeliveryAssignment(
                    organization_id=organization_id,
                    delivery_id=delivery.id,
                    shipment_id=shipment.id,
                    vehicle_id=alloc.get("vehicle_id"),
                    driver_id=alloc.get("driver_id"),
                    employee_id=emp.get("employee_id"),
                    origin_workflow_id=workflow_id,
                    status="assigned",
                )
            )

        created_orders.append(order)
        created_deliveries.append(delivery)

    db.flush()
    return {
        "shipment": shipment,
        "orders": created_orders,
        "deliveries": created_deliveries,
    }

