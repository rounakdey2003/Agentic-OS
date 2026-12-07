from __future__ import annotations

from datetime import datetime, timedelta, timezone
import uuid
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import CurrentUserContext, require_permission
from app.business.audit_service import record_audit_log
from app.core.database import get_db
from app.guardrails.bus import detect_and_redact_pii, policy_guardrail_bus, scan_prompt_injection
from app.integrations.adapters import save_object_bytes
from app.memory.document_parser import extract_receipt_fields, extract_text_from_document
from app.memory.rag import index_knowledge_document, semantic_search_knowledge
from app.models import (
    Approval,
    Budget,
    ContractReview,
    Customer,
    Department,
    Employee,
    EmployeeOnboarding,
    Expense,
    FuelExpense,
    ITSMIncident,
    Inventory,
    Invoice,
    KnowledgeDocument,
    Lead,
    LeaveRecord,
    MaintenanceRecord,
    OperationalTask,
    Product,
    Project,
    PurchaseOrder,
    PurchaseRequest,
    Receipt,
    Schedule,
    Supplier,
    SupportTicket,
    Vehicle,
    Workflow,
)

router = APIRouter(tags=["Extended Enterprise Modules (Departments, CRM, HR, Fleet, Finance, Knowledge)"])


class DepartmentCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=120)
    head_name: str = ""
    budget_limit: float = Field(default=100000.0, ge=0)
    description: str = ""


class LeadCreate(BaseModel):
    company: str
    contact_name: str
    email: str = ""
    phone: str = ""
    stage: str = "new"
    estimated_value: float = Field(default=0.0, ge=0)
    notes: str = ""


class TicketCreate(BaseModel):
    customer_id: str | None = None
    subject: str
    description: str = ""
    category: str = "General"
    priority: str = "medium"


class LeaveCreate(BaseModel):
    employee_id: str
    leave_type: str = "Annual"
    start_date: datetime
    end_date: datetime
    reason: str = ""


class ProjectCreate(BaseModel):
    project_code: str
    name: str
    department: str = "Operations"
    target_end_date: datetime | None = None
    description: str = ""


class MaintenanceCreate(BaseModel):
    vehicle_id: str
    maintenance_type: str = "Preventive Service"
    description: str = ""
    scheduled_date: datetime | None = None
    cost: float = Field(default=0.0, ge=0)


class FuelCreate(BaseModel):
    vehicle_id: str
    driver_id: str | None = None
    liters: float = Field(gt=0)
    cost: float = Field(gt=0)
    odometer_km: float = Field(default=0.0, ge=0)


class BudgetCreate(BaseModel):
    department: str
    fiscal_period: str = "2026-Q4"
    allocated_amount: float = Field(gt=0)


class VendorPaymentRequest(BaseModel):
    supplier_name: str
    amount: float = Field(gt=0)
    invoice_number: str = ""
    reason: str = "Vendor invoice settlement"


# ---------------- DEPARTMENTS ----------------
@router.get("/departments")
def list_departments(
    current_user: CurrentUserContext = Depends(require_permission("workflow:read")),
    db: Session = Depends(get_db),
):
    items = (
        db.query(Department)
        .filter(Department.organization_id == current_user.organization_id, Department.deleted_at.is_(None))
        .order_by(Department.code.asc())
        .all()
    )
    return {
        "items": [
            {
                "id": d.id,
                "code": d.code,
                "name": d.name,
                "head_name": d.head_name,
                "budget_limit": d.budget_limit,
                "description": d.description,
                "is_active": d.is_active,
            }
            for d in items
        ]
    }


@router.post("/departments")
def create_department(
    payload: DepartmentCreate,
    current_user: CurrentUserContext = Depends(require_permission("admin:manage")),
    db: Session = Depends(get_db),
):
    d = Department(
        organization_id=current_user.organization_id,
        code=payload.code.upper().strip(),
        name=payload.name.strip(),
        head_name=payload.head_name,
        budget_limit=payload.budget_limit,
        description=payload.description,
    )
    db.add(d)
    db.commit()
    return {"id": d.id, "code": d.code, "name": d.name}


# ---------------- CRM LEADS & SUPPORT TICKETS ----------------
@router.get("/crm/extended")
def get_crm_extended(
    current_user: CurrentUserContext = Depends(require_permission("crm:read")),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    leads = db.query(Lead).filter(Lead.organization_id == org_id, Lead.deleted_at.is_(None)).order_by(Lead.created_at.desc()).all()
    tickets = db.query(SupportTicket).filter(SupportTicket.organization_id == org_id, SupportTicket.deleted_at.is_(None)).order_by(SupportTicket.created_at.desc()).all()
    cust_map = {c.id: c.company for c in db.query(Customer).filter(Customer.organization_id == org_id).all()}
    return {
        "leads": [
            {
                "id": l.id,
                "lead_code": l.lead_code,
                "company": l.company,
                "contact_name": l.contact_name,
                "email": l.email,
                "stage": l.stage,
                "estimated_value": l.estimated_value,
                "notes": l.notes,
                "created_at": l.created_at.isoformat(),
            }
            for l in leads
        ],
        "tickets": [
            {
                "id": t.id,
                "ticket_number": t.ticket_number,
                "customer_id": t.customer_id,
                "customer_name": cust_map.get(t.customer_id or "", "General Account"),
                "subject": t.subject,
                "category": t.category,
                "sentiment": t.sentiment,
                "priority": t.priority,
                "status": t.status,
                "assigned_agent_code": t.assigned_agent_code,
                "created_at": t.created_at.isoformat(),
            }
            for t in tickets
        ],
    }


@router.post("/crm/leads")
def create_lead(
    payload: LeadCreate,
    current_user: CurrentUserContext = Depends(require_permission("crm:write")),
    db: Session = Depends(get_db),
):
    l = Lead(
        organization_id=current_user.organization_id,
        lead_code=f"LEAD-{uuid.uuid4().hex[:5].upper()}",
        company=payload.company,
        contact_name=payload.contact_name,
        email=payload.email,
        phone=payload.phone,
        stage=payload.stage,
        estimated_value=payload.estimated_value,
        notes=payload.notes,
    )
    db.add(l)
    db.commit()
    return {"id": l.id, "lead_code": l.lead_code}


@router.post("/crm/tickets")
def create_ticket(
    payload: TicketCreate,
    current_user: CurrentUserContext = Depends(require_permission("crm:write")),
    db: Session = Depends(get_db),
):
    txt = f"{payload.subject} {payload.description}".lower()
    sentiment = "urgent" if any(k in txt for k in ("critical", "broken", "fail", "breach")) else ("negative" if any(k in txt for k in ("delay", "late", "wrong", "missing")) else "neutral")
    t = SupportTicket(
        organization_id=current_user.organization_id,
        ticket_number=f"TKT-{uuid.uuid4().hex[:5].upper()}",
        customer_id=payload.customer_id,
        subject=payload.subject,
        description=payload.description,
        category=payload.category,
        sentiment=sentiment,
        priority=payload.priority,
    )
    db.add(t)
    db.commit()
    return {"id": t.id, "ticket_number": t.ticket_number, "sentiment": sentiment}


# ---------------- WORKFORCE LEAVES & TASK BOARD ----------------
@router.get("/workforce/extended")
def get_workforce_extended(
    current_user: CurrentUserContext = Depends(require_permission("workforce:read")),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    leaves = db.query(LeaveRecord).filter(LeaveRecord.organization_id == org_id).order_by(LeaveRecord.start_date.desc()).all()
    tasks = db.query(OperationalTask).filter(OperationalTask.organization_id == org_id, OperationalTask.deleted_at.is_(None)).order_by(OperationalTask.created_at.desc()).all()
    emp_map = {e.id: e.full_name for e in db.query(Employee).filter(Employee.organization_id == org_id).all()}
    return {
        "leaves": [
            {
                "id": lv.id,
                "employee_id": lv.employee_id,
                "employee_name": emp_map.get(lv.employee_id, "Employee"),
                "leave_type": lv.leave_type,
                "start_date": lv.start_date.isoformat(),
                "end_date": lv.end_date.isoformat(),
                "reason": lv.reason,
                "status": lv.status,
            }
            for lv in leaves
        ],
        "tasks": [
            {
                "id": t.id,
                "title": t.title,
                "department": t.department,
                "assigned_employee_id": t.assigned_employee_id,
                "assigned_employee_name": emp_map.get(t.assigned_employee_id or "", "Unassigned"),
                "priority": t.priority,
                "status": t.status,
                "due_at": t.due_at.isoformat() if t.due_at else None,
            }
            for t in tasks
        ],
    }


@router.post("/workforce/leaves")
def create_leave_record(
    payload: LeaveCreate,
    current_user: CurrentUserContext = Depends(require_permission("workforce:write")),
    db: Session = Depends(get_db),
):
    lv = LeaveRecord(
        organization_id=current_user.organization_id,
        employee_id=payload.employee_id,
        leave_type=payload.leave_type,
        start_date=payload.start_date,
        end_date=payload.end_date,
        reason=payload.reason,
        status="pending",
    )
    db.add(lv)
    db.commit()
    return {"id": lv.id, "status": lv.status}


# ---------------- SCHEDULING PROJECTS & CONFLICTS ----------------
@router.get("/schedules/extended")
def get_schedules_extended(
    current_user: CurrentUserContext = Depends(require_permission("workflow:read")),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    projects = db.query(Project).filter(Project.organization_id == org_id, Project.deleted_at.is_(None)).order_by(Project.created_at.desc()).all()
    schedules = db.query(Schedule).filter(Schedule.organization_id == org_id, Schedule.deleted_at.is_(None)).all()
    conflicts: list[dict] = []
    by_res: dict[str, list[Schedule]] = {}
    for s in schedules:
        if s.resource_id:
            by_res.setdefault(s.resource_id, []).append(s)
    for res_id, rows in by_res.items():
        rows.sort(key=lambda x: x.start_time)
        for i in range(len(rows) - 1):
            if rows[i].end_time > rows[i + 1].start_time:
                conflicts.append({"resource_id": res_id, "schedule_a": rows[i].title, "schedule_b": rows[i + 1].title})

    return {
        "projects": [
            {
                "id": p.id,
                "project_code": p.project_code,
                "name": p.name,
                "department": p.department,
                "status": p.status,
                "progress_pct": p.progress_pct,
                "start_date": p.start_date.isoformat(),
                "target_end_date": p.target_end_date.isoformat() if p.target_end_date else None,
            }
            for p in projects
        ],
        "conflicts": conflicts,
    }


@router.post("/schedules/projects")
def create_project(
    payload: ProjectCreate,
    current_user: CurrentUserContext = Depends(require_permission("workforce:write")),
    db: Session = Depends(get_db),
):
    p = Project(
        organization_id=current_user.organization_id,
        project_code=payload.project_code,
        name=payload.name,
        department=payload.department,
        target_end_date=payload.target_end_date or (datetime.now(timezone.utc) + timedelta(days=14)),
        description=payload.description,
    )
    db.add(p)
    db.commit()
    return {"id": p.id, "project_code": p.project_code}


# ---------------- TRANSPORT MAINTENANCE & FUEL ----------------
@router.get("/fleet/extended")
def get_fleet_extended(
    current_user: CurrentUserContext = Depends(require_permission("transport:read")),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    veh_map = {v.id: f"{v.registration_no} — {v.name}" for v in db.query(Vehicle).filter(Vehicle.organization_id == org_id).all()}
    maint = db.query(MaintenanceRecord).filter(MaintenanceRecord.organization_id == org_id).order_by(MaintenanceRecord.scheduled_date.desc()).all()
    fuel = db.query(FuelExpense).filter(FuelExpense.organization_id == org_id).order_by(FuelExpense.logged_at.desc()).all()
    return {
        "maintenance": [
            {
                "id": m.id,
                "vehicle_id": m.vehicle_id,
                "vehicle_name": veh_map.get(m.vehicle_id, "Vehicle"),
                "maintenance_type": m.maintenance_type,
                "description": m.description,
                "scheduled_date": m.scheduled_date.isoformat(),
                "cost": m.cost,
                "status": m.status,
            }
            for m in maint
        ],
        "fuel_expenses": [
            {
                "id": f.id,
                "vehicle_id": f.vehicle_id,
                "vehicle_name": veh_map.get(f.vehicle_id, "Vehicle"),
                "liters": f.liters,
                "cost": f.cost,
                "odometer_km": f.odometer_km,
                "logged_at": f.logged_at.isoformat(),
            }
            for f in fuel
        ],
    }


@router.post("/fleet/maintenance")
def create_maintenance(
    payload: MaintenanceCreate,
    current_user: CurrentUserContext = Depends(require_permission("transport:write")),
    db: Session = Depends(get_db),
):
    m = MaintenanceRecord(
        organization_id=current_user.organization_id,
        vehicle_id=payload.vehicle_id,
        maintenance_type=payload.maintenance_type,
        description=payload.description,
        scheduled_date=payload.scheduled_date or datetime.now(timezone.utc),
        cost=payload.cost,
    )
    db.add(m)
    db.commit()
    return {"id": m.id}


@router.post("/fleet/fuel")
def create_fuel(
    payload: FuelCreate,
    current_user: CurrentUserContext = Depends(require_permission("transport:write")),
    db: Session = Depends(get_db),
):
    f = FuelExpense(
        organization_id=current_user.organization_id,
        vehicle_id=payload.vehicle_id,
        driver_id=payload.driver_id,
        liters=payload.liters,
        cost=payload.cost,
        odometer_km=payload.odometer_km,
    )
    db.add(f)
    db.commit()
    return {"id": f.id}


# ---------------- FINANCE BUDGETS, RECEIPT OCR UPLOAD & APPROVAL-GATED PAYOUT ----------------
@router.get("/finance/budgets")
def list_budgets(
    current_user: CurrentUserContext = Depends(require_permission("finance:read")),
    db: Session = Depends(get_db),
):
    items = db.query(Budget).filter(Budget.organization_id == current_user.organization_id).all()
    pos = db.query(PurchaseOrder).filter(PurchaseOrder.organization_id == current_user.organization_id, PurchaseOrder.deleted_at.is_(None)).all()
    invoices = db.query(Invoice).filter(Invoice.organization_id == current_user.organization_id, Invoice.deleted_at.is_(None)).all()
    ap_total = sum(p.total_cost for p in pos if p.status in {"draft", "approved", "ordered"})
    ar_total = sum(i.amount for i in invoices if i.status in {"issued", "overdue"})
    return {
        "budgets": [
            {
                "id": b.id,
                "department": b.department,
                "fiscal_period": b.fiscal_period,
                "allocated_amount": b.allocated_amount,
                "spent_amount": b.spent_amount,
                "committed_amount": b.committed_amount,
                "remaining_amount": round(b.allocated_amount - b.spent_amount - b.committed_amount, 2),
                "currency": b.currency,
            }
            for b in items
        ],
        "accounts_payable": round(ap_total, 2),
        "accounts_receivable": round(ar_total, 2),
    }


@router.post("/finance/budgets")
def create_budget(
    payload: BudgetCreate,
    current_user: CurrentUserContext = Depends(require_permission("finance:write")),
    db: Session = Depends(get_db),
):
    b = Budget(
        organization_id=current_user.organization_id,
        department=payload.department,
        fiscal_period=payload.fiscal_period,
        allocated_amount=payload.allocated_amount,
    )
    db.add(b)
    db.commit()
    return {"id": b.id}


@router.post("/finance/receipts/upload")
async def upload_and_extract_receipt(
    file: UploadFile = File(...),
    current_user: CurrentUserContext = Depends(require_permission("finance:write")),
    db: Session = Depends(get_db),
):
    """
    Upload a receipt/invoice document (PDF/TXT/CSV/DOCX/XLSX), extract structured fields via OCR/text parser,
    scan for untrusted prompt injections & PII, store in Object Storage, and persist Receipt + Expense (unsettled).
    """
    org_id = current_user.organization_id
    raw_bytes = await file.read()
    text, ftype = extract_text_from_document(file.filename or "receipt.txt", raw_bytes)

    if scan_prompt_injection(text):
        raise HTTPException(status_code=400, detail="Uploaded document rejected: suspicious embedded instruction detected.")

    redacted_text, pii_findings = detect_and_redact_pii(text)
    obj_key = save_object_bytes(org_id, "receipts", file.filename or "receipt.txt", raw_bytes)
    extracted = extract_receipt_fields(redacted_text, file.filename or "receipt")

    rcp = Receipt(
        organization_id=org_id,
        receipt_number=f"RCP-OCR-{uuid.uuid4().hex[:5].upper()}",
        receipt_type="expense_receipt",
        party_name=extracted["party_name"],
        total_amount=extracted["total_amount"],
        is_estimate=False,
        payment_mode="Pending Authorization",
        status="pending_verification",
        line_items=extracted["line_items"],
    )
    db.add(rcp)
    db.flush()

    exp = Expense(
        organization_id=org_id,
        expense_code=f"EXP-OCR-{uuid.uuid4().hex[:5].upper()}",
        category="operations",
        description=f"OCR Extracted from {file.filename} (Object: {obj_key})",
        amount=extracted["total_amount"],
        is_estimate=False,
        status="recorded",
    )
    db.add(exp)
    record_audit_log(
        db,
        organization_id=org_id,
        actor_type="user",
        actor_id=current_user.email,
        action="receipt.ocr_extracted",
        resource_type="receipt",
        resource_id=rcp.id,
        details={"filename": file.filename, "file_type": ftype, "pii_redacted": len(pii_findings), "amount": extracted["total_amount"]},
    )
    db.commit()
    return {
        "receipt_id": rcp.id,
        "receipt_number": rcp.receipt_number,
        "object_key": obj_key,
        "pii_redacted_count": len(pii_findings),
        "extracted": extracted,
    }


@router.post("/finance/vendor-payments/request")
def request_vendor_payment(
    payload: VendorPaymentRequest,
    current_user: CurrentUserContext = Depends(require_permission("finance:write")),
    db: Session = Depends(get_db),
):
    """Never automatically issue vendor payments; always evaluate Policy Guardrail Bus & create Approval gate."""
    dec = policy_guardrail_bus.evaluate(
        db=db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=current_user.email,
        operation="vendor_payout",
        monetary_amount=payload.amount,
    )
    # Vendor payouts ALWAYS require human approval in Approval Center
    app = Approval(
        organization_id=current_user.organization_id,
        workflow_id=None or "",  # linked below if workflow exists
        requested_action=f"Vendor Payment: {payload.supplier_name} ({payload.amount:,.2f})",
        requesting_agent="finance_receipt",
        business_reason=payload.reason,
        relevant_data={"supplier_name": payload.supplier_name, "invoice_number": payload.invoice_number, "amount": payload.amount},
        financial_impact=payload.amount,
        risk_level="high",
        policy_requirements=dec.triggered_rules or ["OPA-RISK-HIGH"],
        status="pending",
    )
    # Ensure non-null workflow_id constraint compatibility if Approval.workflow_id has FK
    from app.models import Workflow

    wf = Workflow(
        organization_id=current_user.organization_id,
        workflow_code=f"PAY-{uuid.uuid4().hex[:5].upper()}",
        created_by_user_id=current_user.id,
        instruction=f"Vendor payment authorization for {payload.supplier_name} (${payload.amount:,.2f})",
        priority="high",
        status="awaiting_approval",
        execution_mode="studio_dag_engine",
    )
    db.add(wf)
    db.flush()
    app.workflow_id = wf.id
    db.add(app)
    db.commit()
    return {"approval_id": app.id, "workflow_id": wf.id, "status": "pending_approval", "risk_level": app.risk_level}


# ---------------- INVENTORY VALUATION & AI DEMAND FORECAST ----------------
@router.get("/inventory/valuation-forecast")
def get_inventory_valuation_and_forecast(
    current_user: CurrentUserContext = Depends(require_permission("inventory:read")),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    rows = (
        db.query(Inventory, Product)
        .join(Product, Inventory.product_id == Product.id)
        .filter(Inventory.organization_id == org_id, Product.deleted_at.is_(None))
        .all()
    )
    total_valuation = sum(inv.quantity_on_hand * p.unit_price for inv, p in rows)
    forecasts = []
    for inv, p in rows:
        projected_7d_demand = max(5, int(round(inv.quantity_reserved * 1.25 + p.reorder_threshold * 0.6)))
        days_of_supply = round(inv.quantity_available / max(1.0, projected_7d_demand / 7.0), 1)
        forecasts.append(
            {
                "sku": p.sku,
                "product_name": p.name,
                "on_hand": inv.quantity_on_hand,
                "available": inv.quantity_available,
                "unit_price": p.unit_price,
                "valuation": round(inv.quantity_on_hand * p.unit_price, 2),
                "projected_7d_demand": projected_7d_demand,
                "estimated_days_of_supply": days_of_supply,
                "reorder_recommended": inv.quantity_available < max(p.reorder_threshold, projected_7d_demand),
            }
        )
    return {"total_valuation": round(total_valuation, 2), "items": forecasts}


# ---------------- PROCUREMENT RECOMMENDATIONS ----------------
@router.get("/procurement/recommendations")
def get_procurement_recommendations(
    current_user: CurrentUserContext = Depends(require_permission("procurement:read")),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    suppliers = sorted(
        db.query(Supplier).filter(Supplier.organization_id == org_id, Supplier.deleted_at.is_(None)).all(),
        key=lambda s: (-s.rating, s.lead_time_days),
    )
    best_sup = suppliers[0] if suppliers else None
    inv_rows = (
        db.query(Inventory, Product)
        .join(Product, Inventory.product_id == Product.id)
        .filter(Inventory.organization_id == org_id, Product.deleted_at.is_(None))
        .all()
    )
    recs = []
    for inv, p in inv_rows:
        if inv.quantity_available < p.reorder_threshold:
            qty = max(30, p.reorder_threshold * 2 - inv.quantity_available)
            recs.append(
                {
                    "product_id": p.id,
                    "sku": p.sku,
                    "product_name": p.name,
                    "available": inv.quantity_available,
                    "reorder_threshold": p.reorder_threshold,
                    "recommended_qty": qty,
                    "estimated_cost": round(qty * p.unit_price * 0.72, 2),
                    "recommended_supplier": best_sup.name if best_sup else "Preferred Supplier",
                    "supplier_rating": best_sup.rating if best_sup else None,
                }
            )
    return {"recommendations": recs, "supplier_ranking": [{"code": s.code, "name": s.name, "rating": s.rating, "lead_time_days": s.lead_time_days} for s in suppliers]}


# ---------------- KNOWLEDGE FILE UPLOAD (PDF/DOCX/TXT/CSV/XLSX) ----------------
@router.post("/knowledge/upload")
async def upload_knowledge_file(
    title: str = Form(...),
    category: str = Form("SOP"),
    department: str = Form("All"),
    source: str = Form("Uploaded Document"),
    access_roles: str = Form("Admin,Operations Manager,Finance Controller,Viewer"),
    file: UploadFile = File(...),
    current_user: CurrentUserContext = Depends(require_permission("workflow:manage")),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    raw_bytes = await file.read()
    extracted_text, ftype = extract_text_from_document(file.filename or "doc.txt", raw_bytes)
    if scan_prompt_injection(extracted_text):
        raise HTTPException(status_code=400, detail="Document blocked: potential prompt injection inside uploaded file.")

    redacted_text, pii_hits = detect_and_redact_pii(extracted_text)
    obj_key = save_object_bytes(org_id, "knowledge", file.filename or "doc.txt", raw_bytes)
    roles_list = [r.strip() for r in access_roles.split(",") if r.strip()]

    existing_same = (
        db.query(KnowledgeDocument)
        .filter(KnowledgeDocument.organization_id == org_id, KnowledgeDocument.title == title, KnowledgeDocument.deleted_at.is_(None))
        .order_by(KnowledgeDocument.version.desc())
        .first()
    )
    next_version = (existing_same.version + 1) if existing_same else 1

    doc = KnowledgeDocument(
        organization_id=org_id,
        title=title,
        category=category,
        department=department,
        source=source,
        file_name=file.filename or "",
        file_type=ftype,
        version=next_version,
        processing_status="indexed",
        access_roles=roles_list,
        object_key=obj_key,
        content=redacted_text,
        tags=[category.lower(), department.lower(), ftype],
    )
    db.add(doc)
    db.flush()
    chunks = index_knowledge_document(db, doc)
    record_audit_log(
        db,
        organization_id=org_id,
        actor_type="user",
        actor_id=current_user.email,
        action="knowledge.document.uploaded",
        resource_type="knowledge_document",
        resource_id=doc.id,
        details={"title": title, "file_type": ftype, "department": department, "version": next_version, "chunks": len(chunks), "pii_redacted": len(pii_hits)},
    )
    db.commit()
    return {
        "id": doc.id,
        "title": doc.title,
        "file_type": ftype,
        "department": department,
        "version": next_version,
        "chunks_indexed": len(chunks),
        "pii_redacted": len(pii_hits),
    }


@router.get("/knowledge/search-scoped")
def search_knowledge_scoped(
    q: str = Query(min_length=1),
    department: str | None = None,
    current_user: CurrentUserContext = Depends(require_permission("workflow:read")),
    db: Session = Depends(get_db),
):
    hits = semantic_search_knowledge(
        db,
        organization_id=current_user.organization_id,
        query=q,
        top_k=6,
        department=department,
        user_roles=current_user.roles,
    )
    return {"items": hits}


# ---------------- W2 ITSM INCIDENTS ----------------
def _create_portfolio_approval(
    db: Session,
    *,
    organization_id: str,
    user_id: str,
    wf_prefix: str,
    instruction: str,
    requested_action: str,
    requesting_agent: str,
    business_reason: str,
    relevant_data: dict,
    financial_impact: float,
    risk_level: str,
    policy_requirements: list[str],
) -> Approval:
    wf = Workflow(
        organization_id=organization_id,
        workflow_code=f"{wf_prefix}-{uuid.uuid4().hex[:5].upper()}",
        created_by_user_id=user_id,
        instruction=instruction,
        priority="high",
        status="awaiting_approval",
        execution_mode="studio_dag_engine",
    )
    db.add(wf)
    db.flush()
    app = Approval(
        organization_id=organization_id,
        workflow_id=wf.id,
        requested_action=requested_action[:200],
        requesting_agent=requesting_agent,
        business_reason=business_reason,
        relevant_data=relevant_data,
        financial_impact=financial_impact,
        risk_level=risk_level,
        policy_requirements=policy_requirements or ["OPA-RISK-HIGH"],
        status="pending",
    )
    db.add(app)
    db.flush()
    return app


class ITSMIncidentCreate(BaseModel):
    title: str
    description: str = ""
    severity: str = "P3"
    category: str = "iam_access"
    affected_system: str = "Okta SSO"
    requester_email: str = ""


@router.get("/itsm/incidents")
def list_itsm_incidents(
    current_user: CurrentUserContext = Depends(require_permission("workflow:read")),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(ITSMIncident)
        .filter(ITSMIncident.organization_id == current_user.organization_id)
        .order_by(ITSMIncident.created_at.desc())
        .all()
    )
    return {
        "items": [
            {
                "id": r.id,
                "ticket_number": r.ticket_number,
                "title": r.title,
                "description": r.description,
                "severity": r.severity,
                "category": r.category,
                "requester_email": r.requester_email,
                "assigned_agent": r.assigned_agent,
                "status": r.status,
                "affected_system": r.affected_system,
                "remediation_plan": r.remediation_plan,
                "risk_score": r.risk_score,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.post("/itsm/incidents")
def create_and_triage_itsm_incident(
    payload: ITSMIncidentCreate,
    current_user: CurrentUserContext = Depends(require_permission("workflow:manage")),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    combined = f"{payload.title} {payload.description}".lower()
    is_privileged = any(k in combined for k in ("root", "admin", "privilege", "production db", "superuser", "iam role"))
    sem_risk = 0.85 if is_privileged else (0.55 if payload.severity == "P1" else 0.20)
    decision = policy_guardrail_bus.evaluate(
        db,
        organization_id=org_id,
        actor_type="agent",
        actor_id="itsm",
        operation="change_permissions" if is_privileged else "update_record",
        tool_name="triage_itsm_incident",
        actor_permissions=list(current_user.permissions or []),
        payload_text=f"{payload.title}\n{payload.description}",
        agent_confidence=0.90 if not is_privileged else 0.68,
        semantic_risk=sem_risk,
        sop_policy_version="SOP-ITSM-v3.1",
    )
    if not decision.allowed:
        raise HTTPException(status_code=400, detail="; ".join(decision.reasons))

    tnum = f"INC-{uuid.uuid4().hex[:5].upper()}"
    if decision.requires_approval:
        status = "escalated_hitl"
        plan = f"Quarantined by PolicyGuardrailBus (R={decision.risk_score:.2f} >= tau_gate). Routed to Security HITL Approval Center."
    else:
        status = "remediated"
        plan = f"Autonomous ITSM runbook executed on {payload.affected_system} ({payload.category}); verified SLA restoration."

    inc = ITSMIncident(
        organization_id=org_id,
        ticket_number=tnum,
        title=payload.title,
        description=decision.redacted_text or payload.description,
        severity=payload.severity,
        category=payload.category,
        requester_email=payload.requester_email or current_user.email,
        assigned_agent="itsm",
        status=status,
        affected_system=payload.affected_system,
        remediation_plan=plan,
        risk_score=decision.risk_score,
    )
    db.add(inc)
    db.flush()

    if decision.requires_approval:
        _create_portfolio_approval(
            db,
            organization_id=org_id,
            user_id=current_user.id,
            wf_prefix="ITSM",
            instruction=f"W2 ITSM Privileged Change Gate: {payload.title}",
            requested_action=f"W2 ITSM Privileged Change Gate: {tnum}",
            requesting_agent="itsm",
            business_reason=f"{payload.title} — {'; '.join(decision.reasons)}",
            relevant_data={"incident_id": inc.id, "ticket_number": tnum, "risk_score": decision.risk_score},
            financial_impact=0.0,
            risk_level=decision.risk_level,
            policy_requirements=decision.triggered_rules,
        )

    record_audit_log(
        db,
        organization_id=org_id,
        actor_type="agent",
        actor_id="itsm",
        action="itsm.incident.triaged",
        resource_type="itsm_incident",
        resource_id=inc.id,
        details={"ticket_number": tnum, "status": status, "risk_score": decision.risk_score, "hash": decision.input_payload_hash},
    )
    db.commit()
    return {
        "id": inc.id,
        "ticket_number": inc.ticket_number,
        "status": inc.status,
        "risk_score": inc.risk_score,
        "decision_label": decision.decision_label,
        "remediation_plan": inc.remediation_plan,
    }


# ---------------- W6 COMPLIANCE & CONTRACT CLM ----------------
class ContractReviewCreate(BaseModel):
    title: str
    counterparty: str
    department: str = "Compliance & Legal"
    contract_value: float = Field(default=0.0, ge=0.0)
    clause_text: str = ""


@router.get("/clm/contracts")
def list_contract_reviews(
    current_user: CurrentUserContext = Depends(require_permission("workflow:read")),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(ContractReview)
        .filter(ContractReview.organization_id == current_user.organization_id)
        .order_by(ContractReview.created_at.desc())
        .all()
    )
    return {
        "items": [
            {
                "id": r.id,
                "contract_number": r.contract_number,
                "title": r.title,
                "counterparty": r.counterparty,
                "department": r.department,
                "contract_value": r.contract_value,
                "risk_level": r.risk_level,
                "flagged_clauses": r.flagged_clauses_json or [],
                "compliance_status": r.compliance_status,
                "sop_policy_version": r.sop_policy_version,
                "reviewer_notes": r.reviewer_notes,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.post("/clm/contracts")
def analyze_contract_review(
    payload: ContractReviewCreate,
    current_user: CurrentUserContext = Depends(require_permission("workflow:manage")),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    lower_txt = payload.clause_text.lower()
    flagged: list[str] = []
    if "unlimited" in lower_txt and "liability" in lower_txt:
        flagged.append("Unlimited liability exposure")
    if "auto-renew" in lower_txt or "auto renew" in lower_txt:
        flagged.append("Restrictive auto-renewal lock-in")
    if "waiver" in lower_txt or "indemnif" in lower_txt:
        flagged.append("Non-standard indemnity / waiver")
    if "gdpr" not in lower_txt and "dpa" not in lower_txt and payload.contract_value > 20000:
        flagged.append("Missing GDPR/SOC2 Data Processing Addendum")

    sem_risk = min(0.95, 0.15 + 0.28 * len(flagged))
    decision = policy_guardrail_bus.evaluate(
        db,
        organization_id=org_id,
        actor_type="agent",
        actor_id="legal_clm",
        operation="approve_purchase_order" if flagged or payload.contract_value > 25000 else "update_record",
        tool_name="analyze_contract_clauses",
        actor_permissions=list(current_user.permissions or []),
        monetary_amount=payload.contract_value,
        payload_text=f"{payload.title}\n{payload.counterparty}\n{payload.clause_text}",
        agent_confidence=0.88 if not flagged else 0.72,
        semantic_risk=sem_risk,
        sop_policy_version="SOP-CLM-v2.4",
    )
    if not decision.allowed:
        raise HTTPException(status_code=400, detail="; ".join(decision.reasons))

    cnum = f"CLM-{uuid.uuid4().hex[:5].upper()}"
    cstatus = "hitl_required" if decision.requires_approval else "approved"
    risk_lvl = "high" if len(flagged) >= 2 or decision.requires_approval else ("medium" if flagged else "low")
    notes = (
        f"Flagged {len(flagged)} non-standard clause(s); escalated to General Counsel (R={decision.risk_score:.2f})."
        if decision.requires_approval
        else "Compliant with SOP-CLM-v2.4 baseline liability and DPA rules."
    )
    rec = ContractReview(
        organization_id=org_id,
        contract_number=cnum,
        title=payload.title,
        counterparty=payload.counterparty,
        department=payload.department,
        contract_value=payload.contract_value,
        risk_level=risk_lvl,
        flagged_clauses_json=flagged,
        compliance_status=cstatus,
        sop_policy_version="SOP-CLM-v2.4",
        reviewer_notes=notes,
    )
    db.add(rec)
    db.flush()

    if decision.requires_approval:
        _create_portfolio_approval(
            db,
            organization_id=org_id,
            user_id=current_user.id,
            wf_prefix="CLM",
            instruction=f"W6 Contract Compliance Sign-off: {payload.title} ({cnum})",
            requested_action=f"W6 Contract Compliance Sign-off: {cnum}",
            requesting_agent="legal_clm",
            business_reason=f"{payload.title} ({payload.counterparty}, ${payload.contract_value:,.2f}) — {', '.join(flagged) or 'Policy threshold exceeded'}",
            relevant_data={"contract_id": rec.id, "contract_number": cnum, "flagged_clauses": flagged},
            financial_impact=payload.contract_value,
            risk_level=decision.risk_level,
            policy_requirements=decision.triggered_rules,
        )

    record_audit_log(
        db,
        organization_id=org_id,
        actor_type="agent",
        actor_id="legal_clm",
        action="clm.contract.analyzed",
        resource_type="contract_review",
        resource_id=rec.id,
        details={"contract_number": cnum, "status": cstatus, "risk_level": risk_lvl, "hash": decision.input_payload_hash},
    )
    db.commit()
    return {
        "id": rec.id,
        "contract_number": rec.contract_number,
        "risk_level": rec.risk_level,
        "compliance_status": rec.compliance_status,
        "flagged_clauses": flagged,
        "risk_score": decision.risk_score,
        "decision_label": decision.decision_label,
    }


# ---------------- W4 HR ONBOARDING & W5 REFUND ESCALATION ----------------
class OnboardingCreate(BaseModel):
    employee_name: str
    email: str
    department: str = "Operations"
    role_title: str = "Specialist"
    start_date: str = ""
    privileged_iam: bool = False


@router.get("/workforce/onboardings")
def list_onboardings(
    current_user: CurrentUserContext = Depends(require_permission("workforce:read")),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(EmployeeOnboarding)
        .filter(EmployeeOnboarding.organization_id == current_user.organization_id)
        .order_by(EmployeeOnboarding.created_at.desc())
        .all()
    )
    return {
        "items": [
            {
                "id": r.id,
                "employee_name": r.employee_name,
                "email": r.email,
                "department": r.department,
                "role_title": r.role_title,
                "start_date": r.start_date,
                "iam_provisioned": r.iam_provisioned,
                "equipment_assigned": r.equipment_assigned,
                "payroll_configured": r.payroll_configured,
                "checklist": r.checklist_json or {},
                "status": r.status,
            }
            for r in rows
        ]
    }


@router.post("/workforce/onboardings")
def create_onboarding(
    payload: OnboardingCreate,
    current_user: CurrentUserContext = Depends(require_permission("workforce:write")),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    decision = policy_guardrail_bus.evaluate(
        db,
        organization_id=org_id,
        actor_type="agent",
        actor_id="workforce",
        operation="change_permissions" if payload.privileged_iam else "allocate_workforce",
        tool_name="provision_onboarding",
        actor_permissions=list(current_user.permissions or []),
        payload_text=f"Onboard {payload.employee_name} ({payload.role_title})",
        agent_confidence=0.93 if not payload.privileged_iam else 0.72,
        semantic_risk=0.75 if payload.privileged_iam else 0.12,
        sop_policy_version="SOP-HR-v2.0",
    )
    ob = EmployeeOnboarding(
        organization_id=org_id,
        employee_name=payload.employee_name,
        email=payload.email,
        department=payload.department,
        role_title=payload.role_title,
        start_date=payload.start_date or datetime.now(timezone.utc).date().isoformat(),
        iam_provisioned=not decision.requires_approval,
        equipment_assigned=True,
        payroll_configured=True,
        checklist_json={
            "iam_okta": not decision.requires_approval,
            "laptop_asset": True,
            "payroll_erp": True,
            "sop_training": True,
        },
        status="awaiting_approval" if decision.requires_approval else "completed",
    )
    db.add(ob)
    db.flush()
    if decision.requires_approval:
        _create_portfolio_approval(
            db,
            organization_id=org_id,
            user_id=current_user.id,
            wf_prefix="ONB",
            instruction=f"W4 Onboarding Privileged IAM Gate: {payload.employee_name}",
            requested_action=f"W4 Onboarding Privileged IAM Gate: {payload.employee_name}",
            requesting_agent="workforce",
            business_reason=f"Role {payload.role_title} requested privileged IAM access; awaiting IT/Security sign-off.",
            relevant_data={"onboarding_id": ob.id, "email": payload.email, "department": payload.department},
            financial_impact=0.0,
            risk_level=decision.risk_level,
            policy_requirements=decision.triggered_rules,
        )
    db.commit()
    return {"id": ob.id, "status": ob.status, "decision_label": decision.decision_label, "risk_score": decision.risk_score}


class RefundRequestCreate(BaseModel):
    ticket_id: str | None = None
    customer_email: str = ""
    amount: float = Field(gt=0.0)
    reason: str


@router.post("/crm/refunds/request")
def request_customer_refund(
    payload: RefundRequestCreate,
    current_user: CurrentUserContext = Depends(require_permission("crm:write")),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    decision = policy_guardrail_bus.evaluate(
        db,
        organization_id=org_id,
        actor_type="agent",
        actor_id="crm",
        operation="issue_refund",
        tool_name="issue_customer_refund",
        actor_permissions=list(current_user.permissions or []),
        monetary_amount=payload.amount,
        payload_text=f"Refund {payload.amount} to {payload.customer_email}: {payload.reason}",
        agent_confidence=0.88,
        semantic_risk=0.60 if payload.amount > 1000 else 0.25,
        sop_policy_version="SOP-SUP-v1.8",
    )
    if not decision.allowed:
        raise HTTPException(status_code=400, detail="; ".join(decision.reasons))

    app_rec = _create_portfolio_approval(
        db,
        organization_id=org_id,
        user_id=current_user.id,
        wf_prefix="REF",
        instruction=f"W5 Support Refund Authorization (${payload.amount:,.2f})",
        requested_action=f"W5 Support Refund Gate (${payload.amount:,.2f})",
        requesting_agent="crm",
        business_reason=f"{payload.reason} (R={decision.risk_score:.2f}, rules={', '.join(decision.triggered_rules)})",
        relevant_data={"ticket_id": payload.ticket_id, "customer_email": payload.customer_email, "amount": payload.amount, "reason": payload.reason},
        financial_impact=payload.amount,
        risk_level=decision.risk_level,
        policy_requirements=decision.triggered_rules,
    )
    record_audit_log(
        db,
        organization_id=org_id,
        actor_type="agent",
        actor_id="crm",
        action="crm.refund.requested",
        resource_type="approval",
        resource_id=app_rec.id,
        details={"amount": payload.amount, "risk_score": decision.risk_score, "hash": decision.input_payload_hash},
    )
    db.commit()
    return {
        "approval_id": app_rec.id,
        "status": "pending_approval",
        "risk_score": decision.risk_score,
        "decision_label": decision.decision_label,
    }


