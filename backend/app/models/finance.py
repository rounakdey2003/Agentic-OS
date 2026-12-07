from datetime import datetime
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import JSONType, OrgScopedMixin, SoftDeleteMixin, TimestampMixin, new_uuid, utcnow


class Receipt(Base, TimestampMixin, SoftDeleteMixin, OrgScopedMixin):
    __tablename__ = "receipts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    receipt_number: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    receipt_type: Mapped[str] = mapped_column(String(40), default="delivery_receipt")  # delivery_receipt, expense_receipt, payment_receipt
    customer_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("customers.id"), nullable=True)
    order_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("orders.id"), nullable=True)
    delivery_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("deliveries.id"), nullable=True)
    origin_workflow_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    party_name: Mapped[str] = mapped_column(String(160), nullable=False)
    total_amount: Mapped[float] = mapped_column(Float, default=0.0)
    currency: Mapped[str] = mapped_column(String(10), default="INR")
    is_estimate: Mapped[bool] = mapped_column(Boolean, default=True)
    payment_mode: Mapped[str] = mapped_column(String(60), default="Pending Settlement")
    status: Mapped[str] = mapped_column(String(40), default="issued", index=True)
    line_items: Mapped[list] = mapped_column(JSONType, default=list)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Invoice(Base, TimestampMixin, SoftDeleteMixin, OrgScopedMixin):
    __tablename__ = "invoices"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    invoice_number: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    customer_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("customers.id"), nullable=True)
    order_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("orders.id"), nullable=True)
    origin_workflow_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    amount: Mapped[float] = mapped_column(Float, default=0.0)
    currency: Mapped[str] = mapped_column(String(10), default="INR")
    status: Mapped[str] = mapped_column(String(40), default="issued", index=True)  # draft, issued, paid, overdue
    due_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Expense(Base, TimestampMixin, SoftDeleteMixin, OrgScopedMixin):
    __tablename__ = "expenses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    expense_code: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(80), nullable=False, index=True)  # transportation, fuel, labor, procurement, operations
    description: Mapped[str] = mapped_column(Text, default="")
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="INR")
    is_estimate: Mapped[bool] = mapped_column(Boolean, default=True)
    origin_workflow_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    vehicle_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("vehicles.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="estimated", index=True)  # estimated, approved, recorded, paid
    incurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Transaction(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "transactions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    reference_code: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    transaction_type: Mapped[str] = mapped_column(String(40), nullable=False)  # credit, debit, estimate_hold
    category: Mapped[str] = mapped_column(String(60), default="operations")
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="INR")
    is_actual_payment: Mapped[bool] = mapped_column(Boolean, default=False)
    origin_workflow_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    description: Mapped[str] = mapped_column(Text, default="")


class Payment(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "payments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    payment_reference: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    invoice_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("invoices.id"), nullable=True)
    customer_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("customers.id"), nullable=True)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="INR")
    method: Mapped[str] = mapped_column(String(40), default="Bank Transfer")
    status: Mapped[str] = mapped_column(String(40), default="settled", index=True)
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PurchaseRequest(Base, TimestampMixin, SoftDeleteMixin, OrgScopedMixin):
    __tablename__ = "purchase_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    request_number: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    product_id: Mapped[str] = mapped_column(String(36), ForeignKey("products.id"), nullable=False)
    supplier_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("suppliers.id"), nullable=True)
    warehouse_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("warehouses.id"), nullable=True)
    origin_workflow_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    estimated_cost: Mapped[float] = mapped_column(Float, default=0.0)
    reason: Mapped[str] = mapped_column(Text, default="")
    approval_status: Mapped[str] = mapped_column(String(40), default="pending", index=True)  # pending, approved, rejected, converted


class PurchaseOrder(Base, TimestampMixin, SoftDeleteMixin, OrgScopedMixin):
    __tablename__ = "purchase_orders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    po_number: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    supplier_id: Mapped[str] = mapped_column(String(36), ForeignKey("suppliers.id"), nullable=False)
    product_id: Mapped[str] = mapped_column(String(36), ForeignKey("products.id"), nullable=False)
    purchase_request_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("purchase_requests.id"), nullable=True)
    origin_workflow_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    total_cost: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(40), default="draft", index=True)  # draft, approved, ordered, received, cancelled
    expected_delivery_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

