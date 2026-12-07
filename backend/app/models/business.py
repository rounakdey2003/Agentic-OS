from sqlalchemy import Boolean, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import JSONType, OrgScopedMixin, SoftDeleteMixin, TimestampMixin, new_uuid


class Customer(Base, TimestampMixin, SoftDeleteMixin, OrgScopedMixin):
    __tablename__ = "customers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    company: Mapped[str] = mapped_column(String(160), default="")
    email: Mapped[str] = mapped_column(String(180), nullable=False)
    phone: Mapped[str] = mapped_column(String(40), default="")
    address: Mapped[str] = mapped_column(Text, default="")
    city: Mapped[str] = mapped_column(String(80), default="")
    zone: Mapped[str] = mapped_column(String(60), default="General")
    tier: Mapped[str] = mapped_column(String(40), default="Enterprise")
    status: Mapped[str] = mapped_column(String(40), default="active", index=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    is_synthetic_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class Employee(Base, TimestampMixin, SoftDeleteMixin, OrgScopedMixin):
    __tablename__ = "employees"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    employee_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(140), nullable=False)
    email: Mapped[str] = mapped_column(String(180), nullable=False)
    department: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    role_title: Mapped[str] = mapped_column(String(100), nullable=False)
    skills: Mapped[list] = mapped_column(JSONType, default=list)
    availability_status: Mapped[str] = mapped_column(String(40), default="available", index=True)
    current_workload_pct: Mapped[float] = mapped_column(Float, default=0.0)
    attendance_status: Mapped[str] = mapped_column(String(40), default="present")
    tasks_completed: Mapped[int] = mapped_column(Integer, default=0)
    city: Mapped[str] = mapped_column(String(80), default="")
    is_synthetic_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class Product(Base, TimestampMixin, SoftDeleteMixin, OrgScopedMixin):
    __tablename__ = "products"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    sku: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(80), default="Industrial Goods")
    unit_price: Mapped[float] = mapped_column(Float, default=0.0)
    unit_weight_kg: Mapped[float] = mapped_column(Float, default=2.5)
    reorder_threshold: Mapped[int] = mapped_column(Integer, default=30)
    description: Mapped[str] = mapped_column(Text, default="")
    is_synthetic_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class Warehouse(Base, TimestampMixin, SoftDeleteMixin, OrgScopedMixin):
    __tablename__ = "warehouses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    city: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    address: Mapped[str] = mapped_column(Text, default="")
    capacity_units: Mapped[int] = mapped_column(Integer, default=5000)
    status: Mapped[str] = mapped_column(String(40), default="active")
    is_synthetic_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class Inventory(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "inventory"
    __table_args__ = (UniqueConstraint("warehouse_id", "product_id", name="uq_inventory_wh_prod"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    warehouse_id: Mapped[str] = mapped_column(String(36), ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id: Mapped[str] = mapped_column(String(36), ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    quantity_on_hand: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    quantity_reserved: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    min_stock_level: Mapped[int] = mapped_column(Integer, default=25, nullable=False)

    @property
    def quantity_available(self) -> int:
        return max(0, self.quantity_on_hand - self.quantity_reserved)


class InventoryMovement(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "inventory_movements"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    inventory_id: Mapped[str] = mapped_column(String(36), ForeignKey("inventory.id", ondelete="CASCADE"), nullable=False, index=True)
    warehouse_id: Mapped[str] = mapped_column(String(36), ForeignKey("warehouses.id"), nullable=False)
    product_id: Mapped[str] = mapped_column(String(36), ForeignKey("products.id"), nullable=False)
    movement_type: Mapped[str] = mapped_column(String(40), nullable=False)  # reserve, release, outbound, inbound, adjustment
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    reference_type: Mapped[str] = mapped_column(String(60), default="workflow")
    reference_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    notes: Mapped[str] = mapped_column(Text, default="")


class Vehicle(Base, TimestampMixin, SoftDeleteMixin, OrgScopedMixin):
    __tablename__ = "vehicles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    registration_no: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    vehicle_type: Mapped[str] = mapped_column(String(60), default="Cargo Van")
    capacity_units: Mapped[int] = mapped_column(Integer, default=40)
    capacity_kg: Mapped[float] = mapped_column(Float, default=1200.0)
    cost_per_km: Mapped[float] = mapped_column(Float, default=22.0)
    fuel_type: Mapped[str] = mapped_column(String(40), default="Diesel")
    home_city: Mapped[str] = mapped_column(String(80), default="")
    status: Mapped[str] = mapped_column(String(40), default="available", index=True)  # available, assigned, in_transit, maintenance
    maintenance_notes: Mapped[str] = mapped_column(Text, default="")
    is_synthetic_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class Driver(Base, TimestampMixin, SoftDeleteMixin, OrgScopedMixin):
    __tablename__ = "drivers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    driver_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(140), nullable=False)
    phone: Mapped[str] = mapped_column(String(40), default="")
    license_number: Mapped[str] = mapped_column(String(60), nullable=False)
    home_city: Mapped[str] = mapped_column(String(80), default="")
    status: Mapped[str] = mapped_column(String(40), default="available", index=True)
    assigned_vehicle_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("vehicles.id"), nullable=True)
    is_synthetic_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class Supplier(Base, TimestampMixin, SoftDeleteMixin, OrgScopedMixin):
    __tablename__ = "suppliers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    contact_email: Mapped[str] = mapped_column(String(180), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    city: Mapped[str] = mapped_column(String(80), default="")
    lead_time_days: Mapped[int] = mapped_column(Integer, default=3)
    rating: Mapped[float] = mapped_column(Float, default=4.5)
    status: Mapped[str] = mapped_column(String(40), default="active")
    is_synthetic_demo: Mapped[bool] = mapped_column(Boolean, default=False)

