from datetime import datetime
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import OrgScopedMixin, SoftDeleteMixin, TimestampMixin, new_uuid, utcnow


class Lead(Base, TimestampMixin, SoftDeleteMixin, OrgScopedMixin):
    __tablename__ = "crm_leads"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    lead_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    company: Mapped[str] = mapped_column(String(160), nullable=False)
    contact_name: Mapped[str] = mapped_column(String(140), nullable=False)
    email: Mapped[str] = mapped_column(String(180), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    stage: Mapped[str] = mapped_column(String(40), default="new", index=True)  # new, qualified, proposal, negotiation, won, lost
    estimated_value: Mapped[float] = mapped_column(Float, default=0.0)
    source: Mapped[str] = mapped_column(String(60), default="Inbound")
    owner_employee_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("employees.id"), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")


class SupportTicket(Base, TimestampMixin, SoftDeleteMixin, OrgScopedMixin):
    __tablename__ = "support_tickets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    ticket_number: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    customer_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("customers.id"), nullable=True, index=True)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(60), default="General")  # delivery_delay, billing, quality, inventory, general
    sentiment: Mapped[str] = mapped_column(String(40), default="neutral")  # positive, neutral, negative, urgent
    priority: Mapped[str] = mapped_column(String(30), default="medium")
    status: Mapped[str] = mapped_column(String(40), default="open", index=True)  # open, in_progress, resolved, escalated
    assigned_agent_code: Mapped[str] = mapped_column(String(80), default="crm")
    resolution_notes: Mapped[str] = mapped_column(Text, default="")


class LeaveRecord(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "leave_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    employee_id: Mapped[str] = mapped_column(String(36), ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True)
    leave_type: Mapped[str] = mapped_column(String(40), default="Annual")  # Annual, Sick, Emergency, Training
    start_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reason: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(40), default="pending", index=True)  # pending, approved, rejected


class Project(Base, TimestampMixin, SoftDeleteMixin, OrgScopedMixin):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    project_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    department: Mapped[str] = mapped_column(String(80), default="Operations")
    owner_employee_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("employees.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="active", index=True)  # planning, active, at_risk, completed
    start_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    target_end_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    progress_pct: Mapped[float] = mapped_column(Float, default=0.0)
    description: Mapped[str] = mapped_column(Text, default="")


class MaintenanceRecord(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "maintenance_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    vehicle_id: Mapped[str] = mapped_column(String(36), ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, index=True)
    maintenance_type: Mapped[str] = mapped_column(String(80), default="Preventive Service")
    description: Mapped[str] = mapped_column(Text, default="")
    scheduled_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    cost: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(40), default="scheduled", index=True)  # scheduled, in_progress, completed


class FuelExpense(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "fuel_expenses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    vehicle_id: Mapped[str] = mapped_column(String(36), ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, index=True)
    driver_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("drivers.id"), nullable=True)
    liters: Mapped[float] = mapped_column(Float, default=0.0)
    cost: Mapped[float] = mapped_column(Float, default=0.0)
    odometer_km: Mapped[float] = mapped_column(Float, default=0.0)
    logged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Budget(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "budgets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    department: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    fiscal_period: Mapped[str] = mapped_column(String(40), default="2026-Q4")
    allocated_amount: Mapped[float] = mapped_column(Float, default=0.0)
    spent_amount: Mapped[float] = mapped_column(Float, default=0.0)
    committed_amount: Mapped[float] = mapped_column(Float, default=0.0)
    currency: Mapped[str] = mapped_column(String(10), default="USD")


class ITSMIncident(Base, TimestampMixin, OrgScopedMixin):
    """W2 Portfolio: IT Service Management & IAM remediation incident."""

    __tablename__ = "itsm_incidents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    ticket_number: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(220), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    severity: Mapped[str] = mapped_column(String(16), default="P3", index=True)  # P1, P2, P3, P4
    category: Mapped[str] = mapped_column(String(60), default="iam_access", index=True)
    requester_email: Mapped[str] = mapped_column(String(180), default="")
    assigned_agent: Mapped[str] = mapped_column(String(80), default="itsm")
    status: Mapped[str] = mapped_column(String(40), default="open", index=True)  # open, triaging, remediated, escalated_hitl, closed
    affected_system: Mapped[str] = mapped_column(String(120), default="Okta SSO")
    remediation_plan: Mapped[str] = mapped_column(Text, default="")
    risk_score: Mapped[float] = mapped_column(Float, default=0.0)
    workflow_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("workflows.id"), nullable=True)


class ContractReview(Base, TimestampMixin, OrgScopedMixin):
    """W6 Portfolio: Legal / Compliance Contract Lifecycle Management (CLM) clause review."""

    __tablename__ = "contract_reviews"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    contract_number: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(220), nullable=False)
    counterparty: Mapped[str] = mapped_column(String(180), nullable=False)
    department: Mapped[str] = mapped_column(String(80), default="Compliance & Legal")
    contract_value: Mapped[float] = mapped_column(Float, default=0.0)
    risk_level: Mapped[str] = mapped_column(String(30), default="medium", index=True)  # low, medium, high, critical
    flagged_clauses_json: Mapped[list] = mapped_column(JSON, default=list)
    compliance_status: Mapped[str] = mapped_column(String(40), default="pending_review", index=True)  # pending_review, approved, hitl_required, rejected
    sop_policy_version: Mapped[str] = mapped_column(String(40), default="SOP-CLM-v2.4")
    reviewer_notes: Mapped[str] = mapped_column(Text, default="")
    workflow_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("workflows.id"), nullable=True)


class EmployeeOnboarding(Base, TimestampMixin, OrgScopedMixin):
    """W4 Portfolio: Cross-departmental HR Onboarding, IAM provisioning, Equipment & Payroll setup."""

    __tablename__ = "employee_onboardings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    employee_name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[str] = mapped_column(String(180), nullable=False)
    department: Mapped[str] = mapped_column(String(80), default="Operations")
    role_title: Mapped[str] = mapped_column(String(120), default="Specialist")
    start_date: Mapped[str] = mapped_column(String(40), default="")
    iam_provisioned: Mapped[bool] = mapped_column(Boolean, default=False)
    equipment_assigned: Mapped[bool] = mapped_column(Boolean, default=False)
    payroll_configured: Mapped[bool] = mapped_column(Boolean, default=False)
    checklist_json: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(40), default="initiated", index=True)
    workflow_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("workflows.id"), nullable=True)


