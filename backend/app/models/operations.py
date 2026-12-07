from datetime import datetime
from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import JSONType, OrgScopedMixin, SoftDeleteMixin, TimestampMixin, new_uuid


class Order(Base, TimestampMixin, SoftDeleteMixin, OrgScopedMixin):
    __tablename__ = "orders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    order_number: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    customer_id: Mapped[str] = mapped_column(String(36), ForeignKey("customers.id"), nullable=False, index=True)
    origin_warehouse_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("warehouses.id"), nullable=True)
    origin_workflow_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(40), default="planned", index=True)
    total_units: Mapped[int] = mapped_column(Integer, default=0)
    total_amount: Mapped[float] = mapped_column(Float, default=0.0)
    requested_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")


class OrderItem(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "order_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    order_id: Mapped[str] = mapped_column(String(36), ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id: Mapped[str] = mapped_column(String(36), ForeignKey("products.id"), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[float] = mapped_column(Float, default=0.0)
    subtotal: Mapped[float] = mapped_column(Float, default=0.0)


class Delivery(Base, TimestampMixin, SoftDeleteMixin, OrgScopedMixin):
    __tablename__ = "deliveries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    delivery_code: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    order_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("orders.id"), nullable=True)
    customer_id: Mapped[str] = mapped_column(String(36), ForeignKey("customers.id"), nullable=False, index=True)
    warehouse_id: Mapped[str] = mapped_column(String(36), ForeignKey("warehouses.id"), nullable=False, index=True)
    origin_workflow_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    route_zone: Mapped[str] = mapped_column(String(80), default="Standard")
    product_units: Mapped[int] = mapped_column(Integer, default=0)
    distance_km: Mapped[float] = mapped_column(Float, default=15.0)
    scheduled_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="pending", index=True)  # pending, planned, assigned, in_transit, delivered, failed, cancelled
    tracking_code: Mapped[str] = mapped_column(String(60), default="")
    confirmation_notes: Mapped[str] = mapped_column(Text, default="")


class Shipment(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "shipments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    shipment_code: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    warehouse_id: Mapped[str] = mapped_column(String(36), ForeignKey("warehouses.id"), nullable=False)
    origin_workflow_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    route_summary: Mapped[str] = mapped_column(String(200), default="")
    total_units: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(40), default="planned", index=True)
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DeliveryAssignment(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "delivery_assignments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    delivery_id: Mapped[str] = mapped_column(String(36), ForeignKey("deliveries.id", ondelete="CASCADE"), nullable=False, index=True)
    shipment_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("shipments.id"), nullable=True)
    vehicle_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("vehicles.id"), nullable=True)
    driver_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("drivers.id"), nullable=True)
    employee_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("employees.id"), nullable=True)
    origin_workflow_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(40), default="assigned")


class Schedule(Base, TimestampMixin, SoftDeleteMixin, OrgScopedMixin):
    __tablename__ = "schedules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    schedule_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)  # delivery, employee, vehicle, appointment
    resource_type: Mapped[str] = mapped_column(String(50), default="delivery")
    resource_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    origin_workflow_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    end_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    location: Mapped[str] = mapped_column(String(160), default="")
    status: Mapped[str] = mapped_column(String(40), default="scheduled", index=True)
    metadata_json: Mapped[dict] = mapped_column(JSONType, default=dict)


class OperationalTask(Base, TimestampMixin, SoftDeleteMixin, OrgScopedMixin):
    __tablename__ = "tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    department: Mapped[str] = mapped_column(String(80), default="Operations")
    assigned_employee_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("employees.id"), nullable=True)
    origin_workflow_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    priority: Mapped[str] = mapped_column(String(30), default="normal")
    status: Mapped[str] = mapped_column(String(40), default="pending", index=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EmployeeAssignment(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "employee_assignments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    employee_id: Mapped[str] = mapped_column(String(36), ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True)
    origin_workflow_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    role_in_operation: Mapped[str] = mapped_column(String(100), default="Dispatch Coordinator")
    workload_pct: Mapped[float] = mapped_column(Float, default=20.0)
    assigned_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="assigned")


class VehicleAssignment(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "vehicle_assignments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    vehicle_id: Mapped[str] = mapped_column(String(36), ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, index=True)
    driver_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("drivers.id"), nullable=True)
    origin_workflow_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    route_name: Mapped[str] = mapped_column(String(120), default="")
    allocated_units: Mapped[int] = mapped_column(Integer, default=0)
    estimated_distance_km: Mapped[float] = mapped_column(Float, default=25.0)
    estimated_cost: Mapped[float] = mapped_column(Float, default=0.0)
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="assigned")

