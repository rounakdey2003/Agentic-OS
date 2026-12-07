from __future__ import annotations

from datetime import datetime, timedelta, timezone
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import CurrentUserContext, require_permission
from app.business.audit_service import record_audit_log
from app.business.inventory_service import InsufficientStockError, adjust_inventory
from app.business.scheduling_service import create_schedule_entry
from app.core.database import get_db
from app.models import (
    Customer,
    Delivery,
    DeliveryAssignment,
    Driver,
    Employee,
    EmployeeAssignment,
    Inventory,
    InventoryMovement,
    OperationalTask,
    Order,
    Product,
    Schedule,
    Shipment,
    Vehicle,
    VehicleAssignment,
    Warehouse,
)

router = APIRouter(tags=["Operations Modules (Logistics, Inventory, Fleet, Workforce, Scheduling)"])


class DeliveryCreate(BaseModel):
    customer_id: str
    warehouse_id: str
    product_units: int = Field(gt=0)
    route_zone: str = "Standard"
    distance_km: float = Field(default=15.0, gt=0)
    scheduled_date: datetime | None = None


class WarehouseCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=160)
    city: str = Field(min_length=2, max_length=80)
    address: str = ""
    capacity_units: int = Field(default=5000, gt=0)


class DeliveryStatusUpdate(BaseModel):
    status: str = Field(pattern="^(pending|planned|assigned|in_transit|delivered|failed|cancelled)$")
    confirmation_notes: str = ""


class StockAdjustRequest(BaseModel):
    delta: int
    notes: str = "Manual inventory adjustment"


class ProductCreate(BaseModel):
    sku: str = Field(min_length=2, max_length=60)
    name: str = Field(min_length=2, max_length=160)
    category: str = "Industrial Goods"
    unit_price: float = Field(gt=0)
    unit_weight_kg: float = Field(default=2.0, gt=0)
    reorder_threshold: int = Field(default=30, ge=0)
    warehouse_id: str | None = None
    initial_quantity: int = Field(default=50, ge=0)


class VehicleCreate(BaseModel):
    registration_no: str
    name: str
    vehicle_type: str = "Cargo Van"
    capacity_units: int = Field(gt=0)
    capacity_kg: float = Field(default=1200.0, gt=0)
    cost_per_km: float = Field(default=20.0, gt=0)
    fuel_type: str = "Diesel"
    home_city: str = ""


class DriverCreate(BaseModel):
    driver_code: str = Field(min_length=2, max_length=40)
    full_name: str = Field(min_length=2, max_length=140)
    phone: str = ""
    license_number: str = Field(min_length=3, max_length=60)
    home_city: str = ""
    assigned_vehicle_id: str | None = None


class VehicleUpdate(BaseModel):
    status: str | None = None
    maintenance_notes: str | None = None
    capacity_units: int | None = None


class EmployeeCreate(BaseModel):
    employee_code: str
    full_name: str
    email: str
    department: str
    role_title: str
    skills: list[str] = Field(default_factory=list)
    city: str = ""


class EmployeeUpdate(BaseModel):
    availability_status: str | None = None
    current_workload_pct: float | None = None
    attendance_status: str | None = None


class ScheduleCreate(BaseModel):
    title: str
    schedule_type: str = "delivery"
    resource_type: str = "delivery"
    resource_id: str | None = None
    start_time: datetime
    end_time: datetime
    location: str = ""


# ---------------- LOGISTICS ----------------
@router.get("/logistics/overview")
def get_logistics_overview(
    status: str | None = None,
    search: str | None = None,
    current_user: CurrentUserContext = Depends(require_permission("logistics:read")),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    q = db.query(Delivery).filter(Delivery.organization_id == org_id, Delivery.deleted_at.is_(None))
    if status and status != "all":
        q = q.filter(Delivery.status == status)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter((Delivery.delivery_code.ilike(like)) | (Delivery.route_zone.ilike(like)) | (Delivery.tracking_code.ilike(like)))
    deliveries = q.order_by(Delivery.created_at.desc()).all()

    cust_map = {c.id: c for c in db.query(Customer).filter(Customer.organization_id == org_id).all()}
    wh_map = {w.id: w for w in db.query(Warehouse).filter(Warehouse.organization_id == org_id).all()}
    shipments = db.query(Shipment).filter(Shipment.organization_id == org_id).order_by(Shipment.created_at.desc()).all()

    return {
        "deliveries": [
            {
                "id": d.id,
                "delivery_code": d.delivery_code,
                "tracking_code": d.tracking_code,
                "customer_id": d.customer_id,
                "customer_name": cust_map[d.customer_id].company if d.customer_id in cust_map else "Client",
                "warehouse_id": d.warehouse_id,
                "warehouse_name": wh_map[d.warehouse_id].name if d.warehouse_id in wh_map else "Warehouse",
                "route_zone": d.route_zone,
                "product_units": d.product_units,
                "distance_km": d.distance_km,
                "status": d.status,
                "scheduled_date": d.scheduled_date.isoformat() if d.scheduled_date else None,
                "origin_workflow_id": d.origin_workflow_id,
                "created_at": d.created_at.isoformat(),
            }
            for d in deliveries
        ],
        "shipments": [
            {
                "id": s.id,
                "shipment_code": s.shipment_code,
                "route_summary": s.route_summary,
                "total_units": s.total_units,
                "status": s.status,
                "origin_workflow_id": s.origin_workflow_id,
                "created_at": s.created_at.isoformat(),
            }
            for s in shipments
        ],
    }


@router.post("/logistics/deliveries")
def create_delivery(
    payload: DeliveryCreate,
    current_user: CurrentUserContext = Depends(require_permission("logistics:write")),
    db: Session = Depends(get_db),
):
    d = Delivery(
        organization_id=current_user.organization_id,
        delivery_code=f"DEL-{uuid.uuid4().hex[:6].upper()}",
        customer_id=payload.customer_id,
        warehouse_id=payload.warehouse_id,
        route_zone=payload.route_zone,
        product_units=payload.product_units,
        distance_km=payload.distance_km,
        scheduled_date=payload.scheduled_date or (datetime.now(timezone.utc) + timedelta(days=1)),
        status="planned",
        tracking_code=f"TRK-{uuid.uuid4().hex[:6].upper()}",
    )
    db.add(d)
    record_audit_log(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=current_user.email,
        action="logistics.delivery.created",
        resource_type="delivery",
        resource_id=d.id,
    )
    db.commit()
    return {"id": d.id, "delivery_code": d.delivery_code, "status": d.status}


@router.get("/logistics/deliveries/{delivery_id}")
def get_delivery_detail(
    delivery_id: str,
    current_user: CurrentUserContext = Depends(require_permission("logistics:read")),
    db: Session = Depends(get_db),
):
    d = (
        db.query(Delivery)
        .filter(Delivery.id == delivery_id, Delivery.organization_id == current_user.organization_id)
        .first()
    )
    if not d:
        raise HTTPException(status_code=404, detail="Delivery not found.")
    customer = db.query(Customer).filter(Customer.id == d.customer_id).first()
    warehouse = db.query(Warehouse).filter(Warehouse.id == d.warehouse_id).first()
    order = db.query(Order).filter(Order.id == d.order_id).first() if d.order_id else None
    assigns = db.query(DeliveryAssignment).filter(DeliveryAssignment.delivery_id == d.id).all()
    veh_map = {v.id: v for v in db.query(Vehicle).filter(Vehicle.organization_id == current_user.organization_id).all()}
    drv_map = {dr.id: dr for dr in db.query(Driver).filter(Driver.organization_id == current_user.organization_id).all()}
    emp_map = {e.id: e for e in db.query(Employee).filter(Employee.organization_id == current_user.organization_id).all()}

    return {
        "delivery": {
            "id": d.id,
            "delivery_code": d.delivery_code,
            "tracking_code": d.tracking_code,
            "route_zone": d.route_zone,
            "product_units": d.product_units,
            "distance_km": d.distance_km,
            "status": d.status,
            "scheduled_date": d.scheduled_date.isoformat() if d.scheduled_date else None,
            "confirmation_notes": d.confirmation_notes,
            "origin_workflow_id": d.origin_workflow_id,
        },
        "customer": {"id": customer.id, "name": customer.name, "company": customer.company, "address": customer.address, "phone": customer.phone} if customer else None,
        "warehouse": {"id": warehouse.id, "code": warehouse.code, "name": warehouse.name, "city": warehouse.city} if warehouse else None,
        "order": {"id": order.id, "order_number": order.order_number, "total_amount": order.total_amount} if order else None,
        "assignments": [
            {
                "id": a.id,
                "vehicle": veh_map[a.vehicle_id].name if a.vehicle_id in veh_map else None,
                "registration_no": veh_map[a.vehicle_id].registration_no if a.vehicle_id in veh_map else None,
                "driver": drv_map[a.driver_id].full_name if a.driver_id in drv_map else None,
                "employee": emp_map[a.employee_id].full_name if a.employee_id in emp_map else None,
                "status": a.status,
            }
            for a in assigns
        ],
    }


@router.patch("/logistics/deliveries/{delivery_id}")
def update_delivery_status(
    delivery_id: str,
    payload: DeliveryStatusUpdate,
    current_user: CurrentUserContext = Depends(require_permission("logistics:write")),
    db: Session = Depends(get_db),
):
    d = (
        db.query(Delivery)
        .filter(Delivery.id == delivery_id, Delivery.organization_id == current_user.organization_id)
        .first()
    )
    if not d:
        raise HTTPException(status_code=404, detail="Delivery not found.")
    d.status = payload.status
    if payload.confirmation_notes:
        d.confirmation_notes = payload.confirmation_notes
    record_audit_log(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=current_user.email,
        action="logistics.delivery.status_updated",
        resource_type="delivery",
        resource_id=d.id,
        details={"status": d.status},
    )
    db.commit()
    return {"id": d.id, "status": d.status}


# ---------------- INVENTORY ----------------
@router.get("/inventory/overview")
def get_inventory_overview(
    warehouse_id: str | None = None,
    search: str | None = None,
    current_user: CurrentUserContext = Depends(require_permission("inventory:read")),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    warehouses = db.query(Warehouse).filter(Warehouse.organization_id == org_id, Warehouse.deleted_at.is_(None)).all()
    wh_map = {w.id: w for w in warehouses}

    q = (
        db.query(Inventory, Product)
        .join(Product, Inventory.product_id == Product.id)
        .filter(Inventory.organization_id == org_id, Product.deleted_at.is_(None))
    )
    if warehouse_id and warehouse_id != "all":
        q = q.filter(Inventory.warehouse_id == warehouse_id)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter((Product.name.ilike(like)) | (Product.sku.ilike(like)))

    rows = q.all()
    items = []
    for inv, prod in rows:
        avail = inv.quantity_available
        items.append(
            {
                "inventory_id": inv.id,
                "product_id": prod.id,
                "sku": prod.sku,
                "product_name": prod.name,
                "category": prod.category,
                "unit_price": prod.unit_price,
                "warehouse_id": inv.warehouse_id,
                "warehouse_name": wh_map[inv.warehouse_id].name if inv.warehouse_id in wh_map else "Warehouse",
                "on_hand": inv.quantity_on_hand,
                "reserved": inv.quantity_reserved,
                "available": avail,
                "min_stock_level": inv.min_stock_level,
                "low_stock": avail < inv.min_stock_level,
            }
        )

    movements = (
        db.query(InventoryMovement)
        .filter(InventoryMovement.organization_id == org_id)
        .order_by(InventoryMovement.created_at.desc())
        .limit(40)
        .all()
    )
    return {
        "warehouses": [
            {"id": w.id, "code": w.code, "name": w.name, "city": w.city, "capacity_units": w.capacity_units}
            for w in warehouses
        ],
        "items": items,
        "movements": [
            {
                "id": m.id,
                "product_id": m.product_id,
                "movement_type": m.movement_type,
                "quantity": m.quantity,
                "reference_type": m.reference_type,
                "reference_id": m.reference_id,
                "notes": m.notes,
                "created_at": m.created_at.isoformat(),
            }
            for m in movements
        ],
    }


@router.post("/inventory/warehouses")
def create_warehouse(
    payload: WarehouseCreate,
    current_user: CurrentUserContext = Depends(require_permission("inventory:write")),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    w = Warehouse(
        organization_id=org_id,
        code=payload.code.strip(),
        name=payload.name.strip(),
        city=payload.city.strip(),
        address=payload.address.strip(),
        capacity_units=payload.capacity_units,
        status="active",
        is_synthetic_demo=False,
    )
    db.add(w)
    record_audit_log(
        db,
        organization_id=org_id,
        actor_type="user",
        actor_id=current_user.email,
        action="inventory.warehouse.created",
        resource_type="warehouse",
        resource_id=w.id,
    )
    db.commit()
    return {"id": w.id, "code": w.code, "name": w.name, "city": w.city}


@router.post("/inventory/products")
def create_product(
    payload: ProductCreate,
    current_user: CurrentUserContext = Depends(require_permission("inventory:write")),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    wh = (
        db.query(Warehouse).filter(Warehouse.id == payload.warehouse_id, Warehouse.organization_id == org_id).first()
        if payload.warehouse_id
        else db.query(Warehouse).filter(Warehouse.organization_id == org_id, Warehouse.deleted_at.is_(None)).first()
    )
    if not wh:
        raise HTTPException(
            status_code=400,
            detail="Please create at least one warehouse before adding product inventory.",
        )

    p = Product(
        organization_id=org_id,
        sku=payload.sku.strip(),
        name=payload.name.strip(),
        category=payload.category,
        unit_price=payload.unit_price,
        unit_weight_kg=payload.unit_weight_kg,
        reorder_threshold=payload.reorder_threshold,
        is_synthetic_demo=False,
    )
    db.add(p)
    db.flush()

    inv = Inventory(
        organization_id=org_id,
        warehouse_id=wh.id,
        product_id=p.id,
        quantity_on_hand=payload.initial_quantity,
        quantity_reserved=0,
        min_stock_level=payload.reorder_threshold,
    )
    db.add(inv)
    db.flush()
    if payload.initial_quantity > 0:
        db.add(
            InventoryMovement(
                organization_id=org_id,
                inventory_id=inv.id,
                warehouse_id=wh.id,
                product_id=p.id,
                movement_type="inbound",
                quantity=payload.initial_quantity,
                reference_type="manual",
                notes="Initial stock entered by user",
            )
        )
    record_audit_log(
        db,
        organization_id=org_id,
        actor_type="user",
        actor_id=current_user.email,
        action="inventory.product.created",
        resource_type="product",
        resource_id=p.id,
    )
    db.commit()
    return {"id": p.id, "sku": p.sku, "name": p.name}


@router.get("/inventory/products/{product_id}")
def get_product_detail(
    product_id: str,
    current_user: CurrentUserContext = Depends(require_permission("inventory:read")),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    prod = db.query(Product).filter(Product.id == product_id, Product.organization_id == org_id).first()
    if not prod:
        raise HTTPException(status_code=404, detail="Product not found.")
    invs = db.query(Inventory).filter(Inventory.product_id == prod.id, Inventory.organization_id == org_id).all()
    wh_map = {w.id: w for w in db.query(Warehouse).filter(Warehouse.organization_id == org_id).all()}
    moves = (
        db.query(InventoryMovement)
        .filter(InventoryMovement.product_id == prod.id, InventoryMovement.organization_id == org_id)
        .order_by(InventoryMovement.created_at.desc())
        .limit(50)
        .all()
    )
    return {
        "product": {
            "id": prod.id,
            "sku": prod.sku,
            "name": prod.name,
            "category": prod.category,
            "unit_price": prod.unit_price,
            "unit_weight_kg": prod.unit_weight_kg,
            "reorder_threshold": prod.reorder_threshold,
            "description": prod.description,
        },
        "stock_locations": [
            {
                "inventory_id": i.id,
                "warehouse_id": i.warehouse_id,
                "warehouse_name": wh_map[i.warehouse_id].name if i.warehouse_id in wh_map else "Warehouse",
                "on_hand": i.quantity_on_hand,
                "reserved": i.quantity_reserved,
                "available": i.quantity_available,
            }
            for i in invs
        ],
        "movements": [
            {
                "id": m.id,
                "movement_type": m.movement_type,
                "quantity": m.quantity,
                "reference_id": m.reference_id,
                "notes": m.notes,
                "created_at": m.created_at.isoformat(),
            }
            for m in moves
        ],
    }


@router.post("/inventory/{inventory_id}/adjust")
def adjust_stock(
    inventory_id: str,
    payload: StockAdjustRequest,
    current_user: CurrentUserContext = Depends(require_permission("inventory:write")),
    db: Session = Depends(get_db),
):
    try:
        inv = adjust_inventory(db, current_user.organization_id, inventory_id, payload.delta, payload.notes)
    except (ValueError, InsufficientStockError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    record_audit_log(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=current_user.email,
        action="inventory.adjusted",
        resource_type="inventory",
        resource_id=inv.id,
        details={"delta": payload.delta, "new_on_hand": inv.quantity_on_hand},
    )
    db.commit()
    return {"inventory_id": inv.id, "on_hand": inv.quantity_on_hand, "available": inv.quantity_available}


# ---------------- TRANSPORT & FLEET ----------------
@router.get("/transport/overview")
def get_transport_overview(
    status: str | None = None,
    current_user: CurrentUserContext = Depends(require_permission("transport:read")),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    vq = db.query(Vehicle).filter(Vehicle.organization_id == org_id, Vehicle.deleted_at.is_(None))
    if status and status != "all":
        vq = vq.filter(Vehicle.status == status)
    vehicles = vq.order_by(Vehicle.capacity_units.desc()).all()
    drivers = db.query(Driver).filter(Driver.organization_id == org_id, Driver.deleted_at.is_(None)).all()
    assignments = (
        db.query(VehicleAssignment)
        .filter(VehicleAssignment.organization_id == org_id)
        .order_by(VehicleAssignment.created_at.desc())
        .limit(50)
        .all()
    )
    return {
        "vehicles": [
            {
                "id": v.id,
                "registration_no": v.registration_no,
                "name": v.name,
                "vehicle_type": v.vehicle_type,
                "capacity_units": v.capacity_units,
                "capacity_kg": v.capacity_kg,
                "cost_per_km": v.cost_per_km,
                "fuel_type": v.fuel_type,
                "home_city": v.home_city,
                "status": v.status,
                "maintenance_notes": v.maintenance_notes,
            }
            for v in vehicles
        ],
        "drivers": [
            {
                "id": d.id,
                "driver_code": d.driver_code,
                "full_name": d.full_name,
                "phone": d.phone,
                "license_number": d.license_number,
                "home_city": d.home_city,
                "status": d.status,
                "assigned_vehicle_id": d.assigned_vehicle_id,
            }
            for d in drivers
        ],
        "assignments": [
            {
                "id": a.id,
                "vehicle_id": a.vehicle_id,
                "driver_id": a.driver_id,
                "route_name": a.route_name,
                "allocated_units": a.allocated_units,
                "estimated_cost": a.estimated_cost,
                "status": a.status,
                "origin_workflow_id": a.origin_workflow_id,
                "start_time": a.start_time.isoformat(),
                "end_time": a.end_time.isoformat(),
            }
            for a in assignments
        ],
    }


@router.post("/transport/vehicles")
def create_vehicle(
    payload: VehicleCreate,
    current_user: CurrentUserContext = Depends(require_permission("transport:write")),
    db: Session = Depends(get_db),
):
    v = Vehicle(
        organization_id=current_user.organization_id,
        registration_no=payload.registration_no,
        name=payload.name,
        vehicle_type=payload.vehicle_type,
        capacity_units=payload.capacity_units,
        capacity_kg=payload.capacity_kg,
        cost_per_km=payload.cost_per_km,
        fuel_type=payload.fuel_type,
        home_city=payload.home_city,
        status="available",
        is_synthetic_demo=False,
    )
    db.add(v)
    record_audit_log(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=current_user.email,
        action="transport.vehicle.created",
        resource_type="vehicle",
        resource_id=v.id,
    )
    db.commit()
    return {"id": v.id, "registration_no": v.registration_no}


@router.post("/transport/drivers")
def create_driver(
    payload: DriverCreate,
    current_user: CurrentUserContext = Depends(require_permission("transport:write")),
    db: Session = Depends(get_db),
):
    d = Driver(
        organization_id=current_user.organization_id,
        driver_code=payload.driver_code.strip(),
        full_name=payload.full_name.strip(),
        phone=payload.phone.strip(),
        license_number=payload.license_number.strip(),
        home_city=payload.home_city.strip(),
        status="available",
        assigned_vehicle_id=payload.assigned_vehicle_id or None,
        is_synthetic_demo=False,
    )
    db.add(d)
    record_audit_log(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=current_user.email,
        action="transport.driver.created",
        resource_type="driver",
        resource_id=d.id,
    )
    db.commit()
    return {"id": d.id, "driver_code": d.driver_code, "full_name": d.full_name}


@router.get("/transport/vehicles/{vehicle_id}")
def get_vehicle_detail(
    vehicle_id: str,
    current_user: CurrentUserContext = Depends(require_permission("transport:read")),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    v = db.query(Vehicle).filter(Vehicle.id == vehicle_id, Vehicle.organization_id == org_id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Vehicle not found.")
    drivers = db.query(Driver).filter(Driver.assigned_vehicle_id == v.id).all()
    assigns = (
        db.query(VehicleAssignment)
        .filter(VehicleAssignment.vehicle_id == v.id, VehicleAssignment.organization_id == org_id)
        .order_by(VehicleAssignment.created_at.desc())
        .all()
    )
    return {
        "vehicle": {
            "id": v.id,
            "registration_no": v.registration_no,
            "name": v.name,
            "vehicle_type": v.vehicle_type,
            "capacity_units": v.capacity_units,
            "capacity_kg": v.capacity_kg,
            "cost_per_km": v.cost_per_km,
            "fuel_type": v.fuel_type,
            "home_city": v.home_city,
            "status": v.status,
            "maintenance_notes": v.maintenance_notes,
        },
        "drivers": [{"id": d.id, "full_name": d.full_name, "phone": d.phone, "status": d.status} for d in drivers],
        "assignments": [
            {
                "id": a.id,
                "route_name": a.route_name,
                "allocated_units": a.allocated_units,
                "estimated_cost": a.estimated_cost,
                "status": a.status,
                "origin_workflow_id": a.origin_workflow_id,
                "start_time": a.start_time.isoformat(),
            }
            for a in assigns
        ],
    }


@router.patch("/transport/vehicles/{vehicle_id}")
def update_vehicle(
    vehicle_id: str,
    payload: VehicleUpdate,
    current_user: CurrentUserContext = Depends(require_permission("transport:write")),
    db: Session = Depends(get_db),
):
    v = db.query(Vehicle).filter(Vehicle.id == vehicle_id, Vehicle.organization_id == current_user.organization_id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Vehicle not found.")
    if payload.status:
        v.status = payload.status
    if payload.maintenance_notes is not None:
        v.maintenance_notes = payload.maintenance_notes
    if payload.capacity_units is not None:
        v.capacity_units = payload.capacity_units
    db.commit()
    return {"id": v.id, "status": v.status}


# ---------------- WORKFORCE ----------------
@router.get("/employees/overview")
def get_employees_overview(
    department: str | None = None,
    current_user: CurrentUserContext = Depends(require_permission("workforce:read")),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    q = db.query(Employee).filter(Employee.organization_id == org_id, Employee.deleted_at.is_(None))
    if department and department != "all":
        q = q.filter(Employee.department == department)
    emps = q.order_by(Employee.current_workload_pct.asc()).all()
    tasks = db.query(OperationalTask).filter(OperationalTask.organization_id == org_id).order_by(OperationalTask.created_at.desc()).limit(40).all()
    return {
        "employees": [
            {
                "id": e.id,
                "employee_code": e.employee_code,
                "full_name": e.full_name,
                "email": e.email,
                "department": e.department,
                "role_title": e.role_title,
                "skills": e.skills,
                "availability_status": e.availability_status,
                "current_workload_pct": e.current_workload_pct,
                "attendance_status": e.attendance_status,
                "tasks_completed": e.tasks_completed,
                "city": e.city,
            }
            for e in emps
        ],
        "tasks": [
            {
                "id": t.id,
                "title": t.title,
                "department": t.department,
                "assigned_employee_id": t.assigned_employee_id,
                "priority": t.priority,
                "status": t.status,
                "origin_workflow_id": t.origin_workflow_id,
            }
            for t in tasks
        ],
    }


@router.post("/employees")
def create_employee(
    payload: EmployeeCreate,
    current_user: CurrentUserContext = Depends(require_permission("workforce:write")),
    db: Session = Depends(get_db),
):
    e = Employee(
        organization_id=current_user.organization_id,
        employee_code=payload.employee_code,
        full_name=payload.full_name,
        email=payload.email,
        department=payload.department,
        role_title=payload.role_title,
        skills=payload.skills,
        city=payload.city,
        is_synthetic_demo=False,
    )
    db.add(e)
    db.commit()
    return {"id": e.id, "full_name": e.full_name}


@router.get("/employees/{employee_id}")
def get_employee_detail(
    employee_id: str,
    current_user: CurrentUserContext = Depends(require_permission("workforce:read")),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    e = db.query(Employee).filter(Employee.id == employee_id, Employee.organization_id == org_id).first()
    if not e:
        raise HTTPException(status_code=404, detail="Employee not found.")
    assigns = db.query(EmployeeAssignment).filter(EmployeeAssignment.employee_id == e.id).order_by(EmployeeAssignment.created_at.desc()).all()
    tasks = db.query(OperationalTask).filter(OperationalTask.assigned_employee_id == e.id).order_by(OperationalTask.created_at.desc()).all()
    return {
        "employee": {
            "id": e.id,
            "employee_code": e.employee_code,
            "full_name": e.full_name,
            "email": e.email,
            "department": e.department,
            "role_title": e.role_title,
            "skills": e.skills,
            "availability_status": e.availability_status,
            "current_workload_pct": e.current_workload_pct,
            "attendance_status": e.attendance_status,
            "tasks_completed": e.tasks_completed,
            "city": e.city,
        },
        "assignments": [
            {
                "id": a.id,
                "role_in_operation": a.role_in_operation,
                "workload_pct": a.workload_pct,
                "status": a.status,
                "origin_workflow_id": a.origin_workflow_id,
                "assigned_date": a.assigned_date.isoformat(),
            }
            for a in assigns
        ],
        "tasks": [{"id": t.id, "title": t.title, "status": t.status, "priority": t.priority} for t in tasks],
    }


@router.patch("/employees/{employee_id}")
def update_employee(
    employee_id: str,
    payload: EmployeeUpdate,
    current_user: CurrentUserContext = Depends(require_permission("workforce:write")),
    db: Session = Depends(get_db),
):
    e = db.query(Employee).filter(Employee.id == employee_id, Employee.organization_id == current_user.organization_id).first()
    if not e:
        raise HTTPException(status_code=404, detail="Employee not found.")
    if payload.availability_status:
        e.availability_status = payload.availability_status
    if payload.current_workload_pct is not None:
        e.current_workload_pct = payload.current_workload_pct
    if payload.attendance_status:
        e.attendance_status = payload.attendance_status
    db.commit()
    return {"id": e.id, "availability_status": e.availability_status}


# ---------------- SCHEDULING ----------------
@router.get("/schedules")
def list_schedules(
    schedule_type: str | None = None,
    current_user: CurrentUserContext = Depends(require_permission("workforce:read")),
    db: Session = Depends(get_db),
):
    q = db.query(Schedule).filter(Schedule.organization_id == current_user.organization_id, Schedule.deleted_at.is_(None))
    if schedule_type and schedule_type != "all":
        q = q.filter(Schedule.schedule_type == schedule_type)
    items = q.order_by(Schedule.start_time.asc()).all()
    return {
        "items": [
            {
                "id": s.id,
                "title": s.title,
                "schedule_type": s.schedule_type,
                "resource_type": s.resource_type,
                "resource_id": s.resource_id,
                "origin_workflow_id": s.origin_workflow_id,
                "start_time": s.start_time.isoformat(),
                "end_time": s.end_time.isoformat(),
                "location": s.location,
                "status": s.status,
                "metadata": s.metadata_json,
            }
            for s in items
        ]
    }


@router.post("/schedules")
def create_schedule(
    payload: ScheduleCreate,
    current_user: CurrentUserContext = Depends(require_permission("workforce:write")),
    db: Session = Depends(get_db),
):
    sched, shifted = create_schedule_entry(
        db=db,
        organization_id=current_user.organization_id,
        title=payload.title,
        schedule_type=payload.schedule_type,
        start_time=payload.start_time,
        end_time=payload.end_time,
        resource_type=payload.resource_type,
        resource_id=payload.resource_id,
        location=payload.location,
    )
    db.commit()
    return {"id": sched.id, "auto_shifted": shifted, "start_time": sched.start_time.isoformat()}

