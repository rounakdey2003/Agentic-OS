from __future__ import annotations

import csv
import io
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import CurrentUserContext, get_current_user, require_permission
from app.business.audit_service import record_audit_log
from app.business.finance_service import record_actual_payment
from app.business.notification_service import send_notification
from app.business.procurement_service import convert_request_to_po, create_low_stock_purchase_request
from app.core.database import get_db
from app.core.llm import get_llm_provider, get_llm_status
from app.core.mongo import get_mongo_db, mirror_to_mongo, ping_mongodb
from app.core.pdf import generate_receipt_pdf
from app.core.security import verify_password
from app.events.bus import event_bus
from app.memory.rag import index_knowledge_document, semantic_search_knowledge
from app.models import (
    Agent,
    AgentExecution,
    AgentMessage,
    AgentTool,
    Approval,
    AuditLog,
    Budget,
    CompanyPolicy,
    ContractReview,
    Customer,
    Delivery,
    DeliveryAssignment,
    Department,
    Driver,
    Employee,
    EmployeeAssignment,
    EmployeeOnboarding,
    EnterpriseEvent,
    EvaluationCaseResult,
    EvaluationRun,
    Expense,
    FuelExpense,
    ITSMIncident,
    IdempotencyRecord,
    IntegrationConnector,
    Inventory,
    InventoryMovement,
    Invoice,
    KnowledgeChunk,
    KnowledgeDocument,
    Lead,
    LeaveRecord,
    MaintenanceRecord,
    ModelRoutingPolicy,
    ModelUsageRecord,
    Notification,
    OperationalTask,
    Order,
    OrderItem,
    Organization,
    Payment,
    PolicyDecisionLog,
    Product,
    Project,
    PurchaseOrder,
    PurchaseRequest,
    Receipt,
    Role,
    RolePermission,
    Schedule,
    Shipment,
    StandardOperatingProcedure,
    Supplier,
    SupportTicket,
    Transaction,
    User,
    UserRole,
    Vehicle,
    VehicleAssignment,
    Warehouse,
    Workflow,
    WorkflowCheckpoint,
    WorkflowDefinition,
    WorkflowDependency,
    WorkflowEvent,
    WorkflowMemory,
    WorkflowTask,
)

router = APIRouter(tags=["Finance, Receipts, Customers, Procurement, Notifications, Knowledge & Settings"])


class CustomerCreate(BaseModel):
    code: str
    name: str
    company: str
    email: str
    phone: str = ""
    address: str = ""
    city: str = ""
    zone: str = "General"
    tier: str = "Enterprise"


class SupplierCreate(BaseModel):
    code: str
    name: str
    contact_email: str = ""
    phone: str = ""
    city: str = ""
    lead_time_days: int = Field(default=3, ge=1)
    rating: float = Field(default=4.5, ge=1.0, le=5.0)


class PaymentCreate(BaseModel):
    invoice_id: str | None = None
    customer_id: str | None = None
    amount: float = Field(gt=0)
    method: str = "Bank Transfer"


class PurchaseRequestCreate(BaseModel):
    product_id: str
    warehouse_id: str | None = None
    quantity: int = Field(gt=0)
    reason: str = "Manual replenishment request"


class KnowledgeDocCreate(BaseModel):
    title: str
    category: str = "SOP"
    source: str = "Operations Manual"
    content: str
    tags: list[str] = Field(default_factory=list)


class PolicyToggleRequest(BaseModel):
    is_active: bool
    requires_human_approval: bool | None = None
    threshold_amount: float | None = None


class OrgSettingsUpdate(BaseModel):
    auto_approval_limit_inr: float | None = None
    max_employee_workload_pct: float | None = None
    require_approval_for_customer_notifications: bool | None = None


class ResetWorkspaceRequest(BaseModel):
    password: str = Field(min_length=6)
    include_accounts: bool = False


# ---------------- FINANCE & RECEIPTS ----------------
@router.get("/finance/overview")
def get_finance_overview(
    current_user: CurrentUserContext = Depends(require_permission("finance:read")),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    expenses = db.query(Expense).filter(Expense.organization_id == org_id, Expense.deleted_at.is_(None)).order_by(Expense.created_at.desc()).all()
    invoices = db.query(Invoice).filter(Invoice.organization_id == org_id, Invoice.deleted_at.is_(None)).order_by(Invoice.created_at.desc()).all()
    payments = db.query(Payment).filter(Payment.organization_id == org_id).order_by(Payment.created_at.desc()).all()
    transactions = db.query(Transaction).filter(Transaction.organization_id == org_id).order_by(Transaction.created_at.desc()).limit(50).all()

    settled_rev = sum(p.amount for p in payments if p.status == "settled")
    actual_exp = sum(e.amount for e in expenses if not e.is_estimate)
    estimated_exp = sum(e.amount for e in expenses if e.is_estimate)
    outstanding = sum(i.amount for i in invoices if i.status in {"issued", "overdue"})

    return {
        "summary": {
            "settled_revenue": round(settled_rev, 2),
            "actual_expenses": round(actual_exp, 2),
            "estimated_expenses": round(estimated_exp, 2),
            "outstanding_invoices": round(outstanding, 2),
        },
        "expenses": [
            {
                "id": e.id,
                "expense_code": e.expense_code,
                "category": e.category,
                "description": e.description,
                "amount": e.amount,
                "is_estimate": e.is_estimate,
                "status": e.status,
                "origin_workflow_id": e.origin_workflow_id,
                "incurred_at": e.incurred_at.isoformat(),
            }
            for e in expenses
        ],
        "invoices": [
            {
                "id": i.id,
                "invoice_number": i.invoice_number,
                "customer_id": i.customer_id,
                "amount": i.amount,
                "status": i.status,
                "origin_workflow_id": i.origin_workflow_id,
                "due_date": i.due_date.isoformat() if i.due_date else None,
            }
            for i in invoices
        ],
        "payments": [
            {
                "id": p.id,
                "payment_reference": p.payment_reference,
                "amount": p.amount,
                "method": p.method,
                "status": p.status,
                "paid_at": p.paid_at.isoformat(),
            }
            for p in payments
        ],
        "transactions": [
            {
                "id": t.id,
                "reference_code": t.reference_code,
                "transaction_type": t.transaction_type,
                "category": t.category,
                "amount": t.amount,
                "is_actual_payment": t.is_actual_payment,
                "description": t.description,
                "origin_workflow_id": t.origin_workflow_id,
                "created_at": t.created_at.isoformat(),
            }
            for t in transactions
        ],
    }


@router.post("/finance/payments")
def record_payment(
    payload: PaymentCreate,
    current_user: CurrentUserContext = Depends(require_permission("finance:write")),
    db: Session = Depends(get_db),
):
    pay = record_actual_payment(
        db=db,
        organization_id=current_user.organization_id,
        amount=payload.amount,
        invoice_id=payload.invoice_id,
        customer_id=payload.customer_id,
        method=payload.method,
    )
    db.commit()
    return {"id": pay.id, "payment_reference": pay.payment_reference, "status": pay.status}


@router.get("/receipts")
def list_receipts(
    current_user: CurrentUserContext = Depends(require_permission("finance:read")),
    db: Session = Depends(get_db),
):
    items = (
        db.query(Receipt)
        .filter(Receipt.organization_id == current_user.organization_id, Receipt.deleted_at.is_(None))
        .order_by(Receipt.issued_at.desc())
        .all()
    )
    return {
        "items": [
            {
                "id": r.id,
                "receipt_number": r.receipt_number,
                "receipt_type": r.receipt_type,
                "party_name": r.party_name,
                "total_amount": r.total_amount,
                "currency": r.currency,
                "is_estimate": r.is_estimate,
                "payment_mode": r.payment_mode,
                "status": r.status,
                "origin_workflow_id": r.origin_workflow_id,
                "issued_at": r.issued_at.isoformat(),
            }
            for r in items
        ]
    }


@router.get("/receipts/{receipt_id}")
def get_receipt_detail(
    receipt_id: str,
    current_user: CurrentUserContext = Depends(require_permission("finance:read")),
    db: Session = Depends(get_db),
):
    r = (
        db.query(Receipt)
        .filter(Receipt.id == receipt_id, Receipt.organization_id == current_user.organization_id)
        .first()
    )
    if not r:
        raise HTTPException(status_code=404, detail="Receipt not found.")
    return {
        "id": r.id,
        "receipt_number": r.receipt_number,
        "receipt_type": r.receipt_type,
        "party_name": r.party_name,
        "total_amount": r.total_amount,
        "currency": r.currency,
        "is_estimate": r.is_estimate,
        "payment_mode": r.payment_mode,
        "status": r.status,
        "line_items": r.line_items,
        "origin_workflow_id": r.origin_workflow_id,
        "issued_at": r.issued_at.isoformat(),
    }


@router.get("/receipts/{receipt_id}/pdf")
def download_receipt_pdf(
    receipt_id: str,
    current_user: CurrentUserContext = Depends(require_permission("finance:read")),
    db: Session = Depends(get_db),
):
    r = (
        db.query(Receipt)
        .filter(Receipt.id == receipt_id, Receipt.organization_id == current_user.organization_id)
        .first()
    )
    if not r:
        raise HTTPException(status_code=404, detail="Receipt not found.")
    pdf_bytes = generate_receipt_pdf(
        {
            "receipt_number": r.receipt_number,
            "receipt_type": r.receipt_type,
            "status": r.status,
            "issued_at": r.issued_at.strftime("%Y-%m-%d %H:%M UTC"),
            "party_name": r.party_name,
            "workflow_id": r.origin_workflow_id,
            "currency": r.currency,
            "total_amount": r.total_amount,
            "payment_mode": r.payment_mode,
            "is_estimate": r.is_estimate,
            "line_items": r.line_items,
        }
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{r.receipt_number}.pdf"'},
    )


# ---------------- CUSTOMERS ----------------
@router.get("/customers")
def list_customers(
    search: str | None = None,
    zone: str | None = None,
    current_user: CurrentUserContext = Depends(require_permission("crm:read")),
    db: Session = Depends(get_db),
):
    q = db.query(Customer).filter(Customer.organization_id == current_user.organization_id, Customer.deleted_at.is_(None))
    if zone and zone != "all":
        q = q.filter(Customer.zone == zone)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter((Customer.name.ilike(like)) | (Customer.company.ilike(like)) | (Customer.code.ilike(like)))
    customers = q.order_by(Customer.code.asc()).all()
    return {
        "items": [
            {
                "id": c.id,
                "code": c.code,
                "name": c.name,
                "company": c.company,
                "email": c.email,
                "phone": c.phone,
                "address": c.address,
                "city": c.city,
                "zone": c.zone,
                "tier": c.tier,
                "status": c.status,
            }
            for c in customers
        ]
    }


@router.post("/customers")
def create_customer(
    payload: CustomerCreate,
    current_user: CurrentUserContext = Depends(require_permission("crm:write")),
    db: Session = Depends(get_db),
):
    c = Customer(
        organization_id=current_user.organization_id,
        code=payload.code,
        name=payload.name,
        company=payload.company,
        email=payload.email,
        phone=payload.phone,
        address=payload.address,
        city=payload.city,
        zone=payload.zone,
        tier=payload.tier,
        is_synthetic_demo=False,
    )
    db.add(c)
    db.commit()
    return {"id": c.id, "code": c.code}


@router.get("/customers/{customer_id}")
def get_customer_detail(
    customer_id: str,
    current_user: CurrentUserContext = Depends(require_permission("crm:read")),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    c = db.query(Customer).filter(Customer.id == customer_id, Customer.organization_id == org_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer not found.")
    orders = db.query(Order).filter(Order.customer_id == c.id, Order.organization_id == org_id).order_by(Order.created_at.desc()).all()
    deliveries = db.query(Delivery).filter(Delivery.customer_id == c.id, Delivery.organization_id == org_id).order_by(Delivery.created_at.desc()).all()
    notifs = db.query(Notification).filter(Notification.recipient_id == c.id, Notification.organization_id == org_id).order_by(Notification.created_at.desc()).all()
    return {
        "customer": {
            "id": c.id,
            "code": c.code,
            "name": c.name,
            "company": c.company,
            "email": c.email,
            "phone": c.phone,
            "address": c.address,
            "city": c.city,
            "zone": c.zone,
            "tier": c.tier,
            "status": c.status,
        },
        "orders": [{"id": o.id, "order_number": o.order_number, "total_units": o.total_units, "total_amount": o.total_amount, "status": o.status} for o in orders],
        "deliveries": [{"id": d.id, "delivery_code": d.delivery_code, "status": d.status, "product_units": d.product_units} for d in deliveries],
        "notifications": [{"id": n.id, "channel": n.channel, "title": n.title, "delivery_status": n.delivery_status, "sent_at": n.sent_at.isoformat()} for n in notifs],
    }


# ---------------- PROCUREMENT ----------------
@router.get("/procurement/overview")
def get_procurement_overview(
    current_user: CurrentUserContext = Depends(require_permission("procurement:read")),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    suppliers = db.query(Supplier).filter(Supplier.organization_id == org_id, Supplier.deleted_at.is_(None)).all()
    prs = db.query(PurchaseRequest).filter(PurchaseRequest.organization_id == org_id, PurchaseRequest.deleted_at.is_(None)).order_by(PurchaseRequest.created_at.desc()).all()
    pos = db.query(PurchaseOrder).filter(PurchaseOrder.organization_id == org_id, PurchaseOrder.deleted_at.is_(None)).order_by(PurchaseOrder.created_at.desc()).all()
    prod_map = {p.id: p for p in db.query(Product).filter(Product.organization_id == org_id).all()}
    sup_map = {s.id: s for s in suppliers}

    # Low-stock recommendations
    low_stock_recs = []
    for inv in db.query(Inventory).filter(Inventory.organization_id == org_id).all():
        if inv.quantity_available < inv.min_stock_level and inv.product_id in prod_map:
            p = prod_map[inv.product_id]
            low_stock_recs.append(
                {
                    "product_id": p.id,
                    "product_name": p.name,
                    "sku": p.sku,
                    "warehouse_id": inv.warehouse_id,
                    "available": inv.quantity_available,
                    "min_stock_level": inv.min_stock_level,
                    "recommended_order_qty": max(40, inv.min_stock_level * 2 - inv.quantity_available),
                }
            )

    return {
        "suppliers": [
            {
                "id": s.id,
                "code": s.code,
                "name": s.name,
                "contact_email": s.contact_email,
                "city": s.city,
                "lead_time_days": s.lead_time_days,
                "rating": s.rating,
                "status": s.status,
            }
            for s in suppliers
        ],
        "purchase_requests": [
            {
                "id": r.id,
                "request_number": r.request_number,
                "product_id": r.product_id,
                "product_name": prod_map[r.product_id].name if r.product_id in prod_map else "Product",
                "supplier_name": sup_map[r.supplier_id].name if r.supplier_id in sup_map else "TBD",
                "quantity": r.quantity,
                "estimated_cost": r.estimated_cost,
                "reason": r.reason,
                "approval_status": r.approval_status,
                "origin_workflow_id": r.origin_workflow_id,
            }
            for r in prs
        ],
        "purchase_orders": [
            {
                "id": po.id,
                "po_number": po.po_number,
                "product_name": prod_map[po.product_id].name if po.product_id in prod_map else "Product",
                "supplier_name": sup_map[po.supplier_id].name if po.supplier_id in sup_map else "Supplier",
                "quantity": po.quantity,
                "total_cost": po.total_cost,
                "status": po.status,
                "expected_delivery_at": po.expected_delivery_at.isoformat() if po.expected_delivery_at else None,
            }
            for po in pos
        ],
        "low_stock_recommendations": low_stock_recs,
    }


@router.post("/procurement/requests")
def create_pr(
    payload: PurchaseRequestCreate,
    current_user: CurrentUserContext = Depends(require_permission("procurement:write")),
    db: Session = Depends(get_db),
):
    pr = create_low_stock_purchase_request(
        db=db,
        organization_id=current_user.organization_id,
        product_id=payload.product_id,
        warehouse_id=payload.warehouse_id,
        quantity=payload.quantity,
        reason=payload.reason,
    )
    db.commit()
    return {"id": pr.id, "request_number": pr.request_number}


@router.post("/procurement/suppliers")
def create_supplier(
    payload: SupplierCreate,
    current_user: CurrentUserContext = Depends(require_permission("procurement:write")),
    db: Session = Depends(get_db),
):
    sup = Supplier(
        organization_id=current_user.organization_id,
        code=payload.code.strip(),
        name=payload.name.strip(),
        contact_email=payload.contact_email.strip(),
        phone=payload.phone.strip(),
        city=payload.city.strip(),
        lead_time_days=payload.lead_time_days,
        rating=payload.rating,
        status="active",
        is_synthetic_demo=False,
    )
    db.add(sup)
    db.commit()
    return {"id": sup.id, "code": sup.code, "name": sup.name}


@router.post("/procurement/requests/{pr_id}/convert")
def convert_pr_to_po(
    pr_id: str,
    current_user: CurrentUserContext = Depends(require_permission("procurement:write")),
    db: Session = Depends(get_db),
):
    try:
        po = convert_request_to_po(db, current_user.organization_id, pr_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    record_audit_log(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=current_user.email,
        action="procurement.po.created",
        resource_type="purchase_order",
        resource_id=po.id,
    )
    db.commit()
    return {"id": po.id, "po_number": po.po_number, "status": po.status}


# ---------------- NOTIFICATIONS ----------------
@router.get("/notifications")
def list_notifications(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = (
        db.query(Notification)
        .filter(Notification.organization_id == current_user.organization_id)
        .order_by(Notification.sent_at.desc())
        .limit(limit)
        .all()
    )
    unread_count = (
        db.query(Notification)
        .filter(Notification.organization_id == current_user.organization_id, Notification.is_read.is_(False))
        .count()
    )
    return {
        "unread_count": unread_count,
        "items": [
            {
                "id": n.id,
                "recipient_type": n.recipient_type,
                "recipient_name": n.recipient_name,
                "channel": n.channel,
                "title": n.title,
                "message": n.message,
                "delivery_status": n.delivery_status,
                "error_reason": n.error_reason,
                "is_read": n.is_read,
                "origin_workflow_id": n.origin_workflow_id,
                "sent_at": n.sent_at.isoformat(),
            }
            for n in items
        ],
    }


@router.post("/notifications/{notif_id}/read")
def mark_notification_read(
    notif_id: str,
    current_user: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    n = (
        db.query(Notification)
        .filter(Notification.id == notif_id, Notification.organization_id == current_user.organization_id)
        .first()
    )
    if n:
        n.is_read = True
        db.commit()
    return {"status": "ok"}


# ---------------- KNOWLEDGE & POLICIES ----------------
@router.get("/knowledge")
def get_knowledge_base(
    q: str | None = None,
    current_user: CurrentUserContext = Depends(require_permission("workflow:read")),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id
    docs = (
        db.query(KnowledgeDocument)
        .filter(KnowledgeDocument.organization_id == org_id, KnowledgeDocument.deleted_at.is_(None))
        .order_by(KnowledgeDocument.created_at.desc())
        .all()
    )
    policies = (
        db.query(CompanyPolicy)
        .filter(CompanyPolicy.organization_id == org_id, CompanyPolicy.deleted_at.is_(None))
        .all()
    )
    sops = (
        db.query(StandardOperatingProcedure)
        .filter(StandardOperatingProcedure.organization_id == org_id, StandardOperatingProcedure.deleted_at.is_(None))
        .all()
    )
    search_hits = semantic_search_knowledge(db, org_id, q, top_k=5) if q and q.strip() else []
    return {
        "documents": [
            {"id": d.id, "title": d.title, "category": d.category, "source": d.source, "content": d.content, "tags": d.tags}
            for d in docs
        ],
        "policies": [
            {
                "id": p.id,
                "policy_code": p.policy_code,
                "name": p.name,
                "department": p.department,
                "rule_description": p.rule_description,
                "threshold_amount": p.threshold_amount,
                "requires_human_approval": p.requires_human_approval,
                "is_active": p.is_active,
            }
            for p in policies
        ],
        "sops": [
            {"id": s.id, "sop_code": s.sop_code, "title": s.title, "department": s.department, "steps": s.steps, "owner_agent": s.owner_agent}
            for s in sops
        ],
        "search_hits": search_hits,
    }


@router.post("/knowledge/documents")
def add_knowledge_document(
    payload: KnowledgeDocCreate,
    current_user: CurrentUserContext = Depends(require_permission("admin:manage")),
    db: Session = Depends(get_db),
):
    doc = KnowledgeDocument(
        organization_id=current_user.organization_id,
        title=payload.title,
        category=payload.category,
        source=payload.source,
        content=payload.content,
        tags=payload.tags,
    )
    db.add(doc)
    db.flush()
    chunks = index_knowledge_document(db, doc)
    mirror_to_mongo(
        "knowledge_documents",
        doc.id,
        {
            "organization_id": doc.organization_id,
            "title": doc.title,
            "category": doc.category,
            "source": doc.source,
            "content": doc.content,
            "tags": doc.tags,
        },
    )
    db.commit()
    return {"id": doc.id, "chunks_indexed": len(chunks)}


@router.patch("/knowledge/policies/{policy_id}")
def update_policy(
    policy_id: str,
    payload: PolicyToggleRequest,
    current_user: CurrentUserContext = Depends(require_permission("admin:manage")),
    db: Session = Depends(get_db),
):
    p = (
        db.query(CompanyPolicy)
        .filter(CompanyPolicy.id == policy_id, CompanyPolicy.organization_id == current_user.organization_id)
        .first()
    )
    if not p:
        raise HTTPException(status_code=404, detail="Policy not found.")
    p.is_active = payload.is_active
    if payload.requires_human_approval is not None:
        p.requires_human_approval = payload.requires_human_approval
    if payload.threshold_amount is not None:
        p.threshold_amount = payload.threshold_amount
    db.commit()
    return {"id": p.id, "is_active": p.is_active}


# ---------------- SETTINGS & AUDIT ----------------
@router.get("/settings/overview")
def get_settings_overview(
    current_user: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = db.query(Organization).filter(Organization.id == current_user.organization_id).first()
    llm_info = get_llm_status()
    mongo_info = ping_mongodb()
    audits = (
        db.query(AuditLog)
        .filter(AuditLog.organization_id == current_user.organization_id)
        .order_by(AuditLog.created_at.desc())
        .limit(40)
        .all()
    )
    return {
        "organization": {
            "id": org.id,
            "name": org.name,
            "slug": org.slug,
            "industry": org.industry,
            "headquarters": org.headquarters,
            "currency": org.currency,
            "settings": org.settings_json,
        }
        if org
        else None,
        "mongodb": mongo_info,
        "llm": {
            "provider": llm_info.provider,
            "model": llm_info.model,
            "configured": llm_info.configured,
            "mode": llm_info.mode,
            "allow_dev_fallback": llm_info.allow_dev_fallback,
        },
        "audit_logs": [
            {
                "id": a.id,
                "actor_type": a.actor_type,
                "actor_id": a.actor_id,
                "action": a.action,
                "resource_type": a.resource_type,
                "resource_id": a.resource_id,
                "workflow_id": a.workflow_id,
                "details": a.details_json,
                "created_at": a.created_at.isoformat(),
            }
            for a in audits
        ],
    }


@router.patch("/settings/organization")
def update_org_settings(
    payload: OrgSettingsUpdate,
    current_user: CurrentUserContext = Depends(require_permission("admin:manage")),
    db: Session = Depends(get_db),
):
    org = db.query(Organization).filter(Organization.id == current_user.organization_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found.")
    updated = dict(org.settings_json or {})
    if payload.auto_approval_limit_inr is not None:
        updated["auto_approval_limit_inr"] = payload.auto_approval_limit_inr
    if payload.max_employee_workload_pct is not None:
        updated["max_employee_workload_pct"] = payload.max_employee_workload_pct
    if payload.require_approval_for_customer_notifications is not None:
        updated["require_approval_for_customer_notifications"] = payload.require_approval_for_customer_notifications
    org.settings_json = updated
    db.commit()
    return {"settings": org.settings_json}


@router.post("/settings/llm/test")
def test_llm_connectivity(current_user: CurrentUserContext = Depends(get_current_user)):
    provider = get_llm_provider()
    return provider.health_check()


@router.post("/settings/mongodb/test")
def test_mongodb_connectivity(current_user: CurrentUserContext = Depends(get_current_user)):
    return ping_mongodb()


@router.post("/settings/reset-workspace")
def reset_workspace_data(
    payload: ResetWorkspaceRequest,
    current_user: CurrentUserContext = Depends(require_permission("admin:manage")),
    db: Session = Depends(get_db),
):
    """
    Danger Zone: Verify the Admin user's password and wipe all organization business,
    operational, financial, knowledge, and workflow data to start fresh.
    """
    user = db.query(User).filter(User.id == current_user.id, User.deleted_at.is_(None)).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Incorrect password. Reset aborted.")

    org_id = current_user.organization_id

    # Delete AI orchestration, evaluation & governance records
    db.query(EvaluationCaseResult).filter(EvaluationCaseResult.organization_id == org_id).delete(synchronize_session=False)
    db.query(EvaluationRun).filter(EvaluationRun.organization_id == org_id).delete(synchronize_session=False)
    db.query(EnterpriseEvent).filter(EnterpriseEvent.organization_id == org_id).delete(synchronize_session=False)
    db.query(ModelUsageRecord).filter(ModelUsageRecord.organization_id == org_id).delete(synchronize_session=False)
    db.query(PolicyDecisionLog).filter(PolicyDecisionLog.organization_id == org_id).delete(synchronize_session=False)
    db.query(IdempotencyRecord).filter(IdempotencyRecord.organization_id == org_id).delete(synchronize_session=False)
    db.query(WorkflowDefinition).filter(WorkflowDefinition.organization_id == org_id).delete(synchronize_session=False)
    db.query(WorkflowDependency).filter(WorkflowDependency.organization_id == org_id).delete(synchronize_session=False)
    db.query(AgentMessage).filter(AgentMessage.organization_id == org_id).delete(synchronize_session=False)
    db.query(AgentExecution).filter(AgentExecution.organization_id == org_id).delete(synchronize_session=False)
    db.query(WorkflowEvent).filter(WorkflowEvent.organization_id == org_id).delete(synchronize_session=False)
    db.query(WorkflowCheckpoint).filter(WorkflowCheckpoint.organization_id == org_id).delete(synchronize_session=False)
    db.query(Approval).filter(Approval.organization_id == org_id).delete(synchronize_session=False)
    db.query(WorkflowMemory).filter(WorkflowMemory.organization_id == org_id).delete(synchronize_session=False)
    db.query(WorkflowTask).filter(WorkflowTask.organization_id == org_id).delete(synchronize_session=False)
    db.query(Workflow).filter(Workflow.organization_id == org_id).delete(synchronize_session=False)

    # Delete knowledge & notifications & audit logs
    db.query(KnowledgeChunk).filter(KnowledgeChunk.organization_id == org_id).delete(synchronize_session=False)
    db.query(KnowledgeDocument).filter(KnowledgeDocument.organization_id == org_id).delete(synchronize_session=False)
    db.query(StandardOperatingProcedure).filter(StandardOperatingProcedure.organization_id == org_id).delete(synchronize_session=False)
    db.query(Notification).filter(Notification.organization_id == org_id).delete(synchronize_session=False)
    db.query(AuditLog).filter(AuditLog.organization_id == org_id).delete(synchronize_session=False)

    # Delete finance, budgets & procurement records
    db.query(Budget).filter(Budget.organization_id == org_id).delete(synchronize_session=False)
    db.query(Payment).filter(Payment.organization_id == org_id).delete(synchronize_session=False)
    db.query(Transaction).filter(Transaction.organization_id == org_id).delete(synchronize_session=False)
    db.query(Receipt).filter(Receipt.organization_id == org_id).delete(synchronize_session=False)
    db.query(Invoice).filter(Invoice.organization_id == org_id).delete(synchronize_session=False)
    db.query(Expense).filter(Expense.organization_id == org_id).delete(synchronize_session=False)
    db.query(PurchaseOrder).filter(PurchaseOrder.organization_id == org_id).delete(synchronize_session=False)
    db.query(PurchaseRequest).filter(PurchaseRequest.organization_id == org_id).delete(synchronize_session=False)

    # Delete extended CRM, HR, ITSM, CLM, Fleet & Operations assignments before core entities
    db.query(EmployeeOnboarding).filter(EmployeeOnboarding.organization_id == org_id).delete(synchronize_session=False)
    db.query(ContractReview).filter(ContractReview.organization_id == org_id).delete(synchronize_session=False)
    db.query(ITSMIncident).filter(ITSMIncident.organization_id == org_id).delete(synchronize_session=False)
    db.query(SupportTicket).filter(SupportTicket.organization_id == org_id).delete(synchronize_session=False)
    db.query(Lead).filter(Lead.organization_id == org_id).delete(synchronize_session=False)
    db.query(LeaveRecord).filter(LeaveRecord.organization_id == org_id).delete(synchronize_session=False)
    db.query(Project).filter(Project.organization_id == org_id).delete(synchronize_session=False)
    db.query(FuelExpense).filter(FuelExpense.organization_id == org_id).delete(synchronize_session=False)
    db.query(MaintenanceRecord).filter(MaintenanceRecord.organization_id == org_id).delete(synchronize_session=False)
    db.query(DeliveryAssignment).filter(DeliveryAssignment.organization_id == org_id).delete(synchronize_session=False)
    db.query(Delivery).filter(Delivery.organization_id == org_id).delete(synchronize_session=False)
    db.query(Shipment).filter(Shipment.organization_id == org_id).delete(synchronize_session=False)
    db.query(OrderItem).filter(OrderItem.organization_id == org_id).delete(synchronize_session=False)
    db.query(Order).filter(Order.organization_id == org_id).delete(synchronize_session=False)
    db.query(Schedule).filter(Schedule.organization_id == org_id).delete(synchronize_session=False)
    db.query(OperationalTask).filter(OperationalTask.organization_id == org_id).delete(synchronize_session=False)
    db.query(EmployeeAssignment).filter(EmployeeAssignment.organization_id == org_id).delete(synchronize_session=False)
    db.query(VehicleAssignment).filter(VehicleAssignment.organization_id == org_id).delete(synchronize_session=False)

    # Delete core business entities
    db.query(InventoryMovement).filter(InventoryMovement.organization_id == org_id).delete(synchronize_session=False)
    db.query(Inventory).filter(Inventory.organization_id == org_id).delete(synchronize_session=False)
    db.query(Product).filter(Product.organization_id == org_id).delete(synchronize_session=False)
    db.query(Warehouse).filter(Warehouse.organization_id == org_id).delete(synchronize_session=False)
    db.query(Driver).filter(Driver.organization_id == org_id).delete(synchronize_session=False)
    db.query(Vehicle).filter(Vehicle.organization_id == org_id).delete(synchronize_session=False)
    db.query(Employee).filter(Employee.organization_id == org_id).delete(synchronize_session=False)
    db.query(Customer).filter(Customer.organization_id == org_id).delete(synchronize_session=False)
    db.query(Supplier).filter(Supplier.organization_id == org_id).delete(synchronize_session=False)

    if not payload.include_accounts:
        org_obj = db.query(Organization).filter(Organization.id == org_id).first()
        if org_obj and isinstance(org_obj.settings_json, dict) and org_obj.settings_json.get("demo_mode"):
            new_s = dict(org_obj.settings_json)
            new_s["demo_mode"] = False
            org_obj.settings_json = new_s

    # Clean MongoDB Atlas mirror for this organization
    mongo_db = get_mongo_db()
    if mongo_db is not None:
        try:
            for col in ("workflows", "agent_messages", "audit_logs", "knowledge_documents"):
                mongo_db[col].delete_many({"organization_id": org_id})
        except Exception:
            pass

    if payload.include_accounts:
        db.query(Department).filter(Department.organization_id == org_id).delete(synchronize_session=False)
        db.query(IntegrationConnector).filter(IntegrationConnector.organization_id == org_id).delete(synchronize_session=False)
        db.query(ModelRoutingPolicy).filter(ModelRoutingPolicy.organization_id == org_id).delete(synchronize_session=False)
        db.query(CompanyPolicy).filter(CompanyPolicy.organization_id == org_id).delete(synchronize_session=False)
        db.query(AgentTool).filter(AgentTool.organization_id == org_id).delete(synchronize_session=False)
        db.query(Agent).filter(Agent.organization_id == org_id).delete(synchronize_session=False)
        user_ids = [u[0] for u in db.query(User.id).filter(User.organization_id == org_id).all()]
        role_ids = [r[0] for r in db.query(Role.id).filter(Role.organization_id == org_id).all()]
        if user_ids:
            db.query(UserRole).filter(UserRole.user_id.in_(user_ids)).delete(synchronize_session=False)
        if role_ids:
            db.query(RolePermission).filter(RolePermission.role_id.in_(role_ids)).delete(synchronize_session=False)
        db.query(User).filter(User.organization_id == org_id).delete(synchronize_session=False)
        db.query(Role).filter(Role.organization_id == org_id).delete(synchronize_session=False)
        db.query(Organization).filter(Organization.id == org_id).delete(synchronize_session=False)
        db.commit()
        return {"reset": True, "include_accounts": True}

    # Reset 12 system agents back to clean idle state
    for ag in db.query(Agent).filter(Agent.organization_id == org_id).all():
        ag.status = "idle"
        ag.current_task = None
        ag.current_workflow_id = None
        ag.last_execution_at = None
        ag.execution_count = 0
        ag.success_count = 0
        ag.error_count = 0

    record_audit_log(
        db,
        organization_id=org_id,
        actor_type="user",
        actor_id=current_user.email,
        action="workspace.reset_fresh",
        resource_type="organization",
        resource_id=org_id,
        details={"note": "All operational, business, and workflow data wiped by Admin."},
    )
    db.commit()
    event_bus.publish(org_id, "workspace.reset", {"organization_id": org_id})
    return {"reset": True, "include_accounts": False}


CSV_SAMPLE_TEMPLATES: dict[str, tuple[list[str], list[list[str]]]] = {
    "warehouses": (
        ["code", "name", "city", "address", "capacity_units"],
        [
            ["WH-01", "Central Distribution Hub", "Austin", "1200 Logistics Pkwy, Austin, TX", "8000"],
            ["WH-02", "North Regional Depot", "Dallas", "450 Freight Way, Dallas, TX", "5000"],
        ],
    ),
    "products": (
        ["sku", "name", "category", "unit_price", "unit_weight_kg", "reorder_threshold", "warehouse_code", "quantity"],
        [
            ["SKU-1001", "Industrial Telemetry Gateway", "Hardware", "450.00", "2.2", "30", "WH-01", "180"],
            ["SKU-1002", "Smart Fleet Sensor Kit", "Sensors", "210.00", "1.1", "40", "WH-01", "240"],
            ["SKU-1003", "Thermal Dispatch Printer", "Warehouse Gear", "320.00", "2.8", "20", "WH-01", "95"],
        ],
    ),
    "customers": (
        ["code", "name", "company", "email", "phone", "address", "city", "zone", "tier"],
        [
            ["CUST-001", "Elena Vance", "Northstar Manufacturing", "elena@northstarmfg.example", "+1-512-555-0101", "101 Congress Ave", "Austin", "Central", "Enterprise"],
            ["CUST-002", "Marcus Reed", "Summit Cold Logistics", "marcus@summitcold.example", "+1-512-555-0102", "840 East 7th St", "Austin", "East", "Priority"],
            ["CUST-003", "Priya Nair", "Helios Retail Group", "priya@heliosretail.example", "+1-512-555-0103", "220 South Lamar Blvd", "Austin", "South", "Enterprise"],
        ],
    ),
    "vehicles": (
        ["registration_no", "name", "vehicle_type", "capacity_units", "capacity_kg", "cost_per_km", "fuel_type", "home_city"],
        [
            ["FLT-101", "Cargo Sprinter 01", "Electric Van", "45", "1600", "2.40", "Electric", "Austin"],
            ["FLT-102", "Heavy Box Truck 02", "Box Truck", "80", "3800", "3.60", "Diesel", "Austin"],
            ["FLT-103", "City Express Van 03", "Cargo Van", "30", "1200", "2.10", "Hybrid", "Austin"],
        ],
    ),
    "drivers": (
        ["driver_code", "full_name", "phone", "license_number", "home_city"],
        [
            ["DRV-01", "Sam Rivera", "+1-512-555-0201", "TX-CDL-88410", "Austin"],
            ["DRV-02", "Casey Morgan", "+1-512-555-0202", "TX-CDL-88411", "Austin"],
            ["DRV-03", "Devon Brooks", "+1-512-555-0203", "TX-CDL-88412", "Austin"],
        ],
    ),
    "employees": (
        ["employee_code", "full_name", "email", "department", "role_title", "skills", "city"],
        [
            ["EMP-01", "Alex Kim", "alex.kim@company.example", "Logistics", "Dispatch Lead", "dispatch;routing;coordination", "Austin"],
            ["EMP-02", "Taylor Chen", "taylor.chen@company.example", "Warehouse", "Inventory Specialist", "packing;barcode_audit;staging", "Austin"],
            ["EMP-03", "Jordan Patel", "jordan.patel@company.example", "Finance", "Billing Analyst", "cost_audit;receipts", "Austin"],
        ],
    ),
    "suppliers": (
        ["code", "name", "contact_email", "phone", "city", "lead_time_days", "rating"],
        [
            ["SUP-01", "Apex Industrial Supply", "orders@apexsupply.example", "+1-512-555-0301", "Austin", "2", "4.8"],
            ["SUP-02", "Continental Components Co", "rfq@continentalcomp.example", "+1-214-555-0302", "Dallas", "4", "4.6"],
        ],
    ),
}


@router.get("/import/csv/template/{entity_type}")
def download_csv_template(
    entity_type: str,
    current_user: CurrentUserContext = Depends(get_current_user),
):
    kind = entity_type.strip().lower()
    if kind not in CSV_SAMPLE_TEMPLATES:
        raise HTTPException(status_code=404, detail=f"No sample CSV template for '{entity_type}'.")

    headers, rows = CSV_SAMPLE_TEMPLATES[kind]
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    writer.writerows(rows)
    return Response(
        content=buf.getvalue().encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{kind}_sample_template.csv"'},
    )


@router.post("/settings/load-reference-data")
def load_reference_example_data(
    current_user: CurrentUserContext = Depends(require_permission("admin:manage")),
    db: Session = Depends(get_db),
):
    """
    Explicitly inject a labeled reference example dataset into the user's organization
    (idempotent by code/SKU/registration so repeated clicks never duplicate records).
    """
    org_id = current_user.organization_id
    counts = {"warehouses": 0, "products": 0, "customers": 0, "vehicles": 0, "drivers": 0, "employees": 0, "suppliers": 0, "knowledge_docs": 0}

    # 1. Warehouses
    wh_specs = [
        ("WH-01", "Central Distribution Hub", "Austin", "1200 Logistics Pkwy, Austin, TX", 8000),
        ("WH-02", "North Regional Depot", "Dallas", "450 Freight Way, Dallas, TX", 5000),
    ]
    existing_wh = {w.code: w for w in db.query(Warehouse).filter(Warehouse.organization_id == org_id).all()}
    for code, name, city, addr, cap in wh_specs:
        if code not in existing_wh:
            wh = Warehouse(
                organization_id=org_id,
                code=code,
                name=name,
                city=city,
                address=addr,
                capacity_units=cap,
                status="active",
                is_synthetic_demo=True,
            )
            db.add(wh)
            db.flush()
            existing_wh[code] = wh
            counts["warehouses"] += 1

    primary_wh = existing_wh["WH-01"]

    # 2. Products & Inventory
    prod_specs = [
        ("SKU-1001", "Industrial Telemetry Gateway", "Hardware", 450.0, 2.2, 30, 280),
        ("SKU-1002", "Smart Fleet Sensor Kit", "Sensors", 210.0, 1.1, 40, 240),
        ("SKU-1003", "Thermal Dispatch Printer", "Warehouse Gear", 320.0, 2.8, 20, 140),
        ("SKU-1004", "Cold-Chain Temperature Monitor", "Compliance", 190.0, 0.9, 25, 160),
        ("SKU-1005", "Rackmount Power Backup Unit", "Power Systems", 620.0, 6.4, 30, 18),  # Intentionally low stock (< 30)
    ]
    existing_prod = {p.sku: p for p in db.query(Product).filter(Product.organization_id == org_id).all()}
    for sku, name, cat, price, wt, reorder, qty in prod_specs:
        if sku not in existing_prod:
            p = Product(
                organization_id=org_id,
                sku=sku,
                name=name,
                category=cat,
                unit_price=price,
                unit_weight_kg=wt,
                reorder_threshold=reorder,
                is_synthetic_demo=True,
            )
            db.add(p)
            db.flush()
            existing_prod[sku] = p
            inv = Inventory(
                organization_id=org_id,
                warehouse_id=primary_wh.id,
                product_id=p.id,
                quantity_on_hand=qty,
                quantity_reserved=0,
                min_stock_level=reorder,
            )
            db.add(inv)
            db.flush()
            db.add(
                InventoryMovement(
                    organization_id=org_id,
                    inventory_id=inv.id,
                    warehouse_id=primary_wh.id,
                    product_id=p.id,
                    movement_type="inbound",
                    quantity=qty,
                    reference_type="reference_example",
                    notes="Reference example dataset stock",
                )
            )
            counts["products"] += 1

    # 3. 20 Reference Customers
    zones = ["Central", "North", "South", "East", "West"]
    existing_cust = {c.code for c in db.query(Customer).filter(Customer.organization_id == org_id).all()}
    for i in range(1, 21):
        code = f"CUST-{i:03d}"
        if code not in existing_cust:
            db.add(
                Customer(
                    organization_id=org_id,
                    code=code,
                    name=f"Operations Contact {i}",
                    company=f"Enterprise Client {i} Corp",
                    email=f"ops{i}@client{i}.example",
                    phone=f"+1-512-555-{1000 + i}",
                    address=f"{100 + i * 10} Commerce Blvd, Austin, TX",
                    city="Austin",
                    zone=zones[(i - 1) % len(zones)],
                    tier="Enterprise" if i % 2 == 0 else "Priority",
                    status="active",
                    is_synthetic_demo=True,
                )
            )
            counts["customers"] += 1

    # 4. 5 Vehicles & 5 Drivers
    veh_specs = [
        ("FLT-101", "Cargo Sprinter 01", "Electric Van", 45, 1600.0, 2.4, "Electric"),
        ("FLT-102", "Heavy Box Truck 02", "Box Truck", 55, 3400.0, 3.4, "Diesel"),
        ("FLT-103", "City Express Van 03", "Cargo Van", 35, 1300.0, 2.1, "Hybrid"),
        ("FLT-104", "Metro Feeder Van 04", "Electric Van", 30, 1100.0, 1.9, "Electric"),
        ("FLT-105", "Regional Carrier 05", "Medium Truck", 25, 1500.0, 2.7, "Diesel"),
    ]
    existing_veh = {v.registration_no: v for v in db.query(Vehicle).filter(Vehicle.organization_id == org_id).all()}
    for reg, name, vtype, cap_u, cap_kg, cpk, fuel in veh_specs:
        if reg not in existing_veh:
            v = Vehicle(
                organization_id=org_id,
                registration_no=reg,
                name=name,
                vehicle_type=vtype,
                capacity_units=cap_u,
                capacity_kg=cap_kg,
                cost_per_km=cpk,
                fuel_type=fuel,
                home_city="Austin",
                status="available",
                is_synthetic_demo=True,
            )
            db.add(v)
            db.flush()
            existing_veh[reg] = v
            counts["vehicles"] += 1

    drv_specs = [
        ("DRV-01", "Sam Rivera", "+1-512-555-0201", "TX-CDL-88410", "FLT-101"),
        ("DRV-02", "Casey Morgan", "+1-512-555-0202", "TX-CDL-88411", "FLT-102"),
        ("DRV-03", "Devon Brooks", "+1-512-555-0203", "TX-CDL-88412", "FLT-103"),
        ("DRV-04", "Riley Bennett", "+1-512-555-0204", "TX-CDL-88413", "FLT-104"),
        ("DRV-05", "Morgan Hayes", "+1-512-555-0205", "TX-CDL-88414", "FLT-105"),
    ]
    existing_drv = {d.driver_code for d in db.query(Driver).filter(Driver.organization_id == org_id).all()}
    for dcode, dname, phone, lic, reg in drv_specs:
        if dcode not in existing_drv:
            db.add(
                Driver(
                    organization_id=org_id,
                    driver_code=dcode,
                    full_name=dname,
                    phone=phone,
                    license_number=lic,
                    home_city="Austin",
                    status="available",
                    assigned_vehicle_id=existing_veh[reg].id if reg in existing_veh else None,
                    is_synthetic_demo=True,
                )
            )
            counts["drivers"] += 1

    # 5. 6 Employees
    emp_specs = [
        ("EMP-01", "Alex Kim", "alex.kim@company.example", "Logistics", "Dispatch Lead", ["dispatch", "routing"]),
        ("EMP-02", "Taylor Chen", "taylor.chen@company.example", "Warehouse", "Inventory Specialist", ["packing", "staging"]),
        ("EMP-03", "Jordan Patel", "jordan.patel@company.example", "Finance", "Billing Analyst", ["cost_audit", "receipts"]),
        ("EMP-04", "Nadia Flores", "nadia.flores@company.example", "Fleet Dispatch", "Fleet Supervisor", ["fleet_tracking", "safety"]),
        ("EMP-05", "Liam O'Connor", "liam.oconnor@company.example", "CRM", "Client Success Lead", ["client_comms", "sla"]),
        ("EMP-06", "Maya Lin", "maya.lin@company.example", "Warehouse", "Packaging Associate", ["labeling", "qc_check"]),
    ]
    existing_emp = {e.employee_code for e in db.query(Employee).filter(Employee.organization_id == org_id).all()}
    for ecode, ename, email, dept, title, skills in emp_specs:
        if ecode not in existing_emp:
            db.add(
                Employee(
                    organization_id=org_id,
                    employee_code=ecode,
                    full_name=ename,
                    email=email,
                    department=dept,
                    role_title=title,
                    skills=skills,
                    availability_status="available",
                    current_workload_pct=20.0,
                    attendance_status="present",
                    city="Austin",
                    is_synthetic_demo=True,
                )
            )
            counts["employees"] += 1

    # 6. 2 Suppliers
    sup_specs = [
        ("SUP-01", "Apex Industrial Supply", "orders@apexsupply.example", "+1-512-555-0301", "Austin", 2, 4.8),
        ("SUP-02", "Continental Components Co", "rfq@continentalcomp.example", "+1-214-555-0302", "Dallas", 4, 4.6),
    ]
    existing_sup = {s.code for s in db.query(Supplier).filter(Supplier.organization_id == org_id).all()}
    for scode, sname, email, phone, city, lead, rating in sup_specs:
        if scode not in existing_sup:
            db.add(
                Supplier(
                    organization_id=org_id,
                    code=scode,
                    name=sname,
                    contact_email=email,
                    phone=phone,
                    city=city,
                    lead_time_days=lead,
                    rating=rating,
                    is_synthetic_demo=True,
                )
            )
            counts["suppliers"] += 1

    # 7. Knowledge SOPs
    existing_docs = {d.title for d in db.query(KnowledgeDocument).filter(KnowledgeDocument.organization_id == org_id).all()}
    ref_docs = [
        (
            "Standard Multi-Client Dispatch & Fleet Capacity SOP",
            "SOP",
            "Reference Operations Manual",
            "Verify warehouse inventory before reserving stock. Group customer deliveries by zone, assign only available vehicles and licensed drivers, never exceed 85% employee workload, and require human approval when batch notifications affect 10+ clients or estimated expenses exceed policy threshold.",
            ["logistics", "fleet", "sop"],
        ),
        (
            "Estimated vs Settled Financial Accounting Rule",
            "Policy",
            "Reference Finance Policy",
            "Transportation expenses computed during planning are tagged as estimates (is_estimate=true) until verified against actual carrier invoices and settled payments.",
            ["finance", "receipts", "policy"],
        ),
    ]
    for title, cat, src, content, tags in ref_docs:
        if title not in existing_docs:
            doc = KnowledgeDocument(
                organization_id=org_id,
                title=title,
                category=cat,
                source=src,
                content=content,
                tags=tags,
            )
            db.add(doc)
            db.flush()
            index_knowledge_document(db, doc)
            mirror_to_mongo(
                "knowledge_documents",
                doc.id,
                {"organization_id": org_id, "title": title, "category": cat, "source": src, "content": content, "tags": tags},
            )
            counts["knowledge_docs"] += 1

    record_audit_log(
        db,
        organization_id=org_id,
        actor_type="user",
        actor_id=current_user.email,
        action="data.reference_dataset_loaded",
        resource_type="organization",
        resource_id=org_id,
        details=counts,
    )
    db.commit()
    return {"status": "loaded", "inserted": counts}


@router.post("/import/csv")
async def import_csv_data(
    entity_type: str = Form(...),
    file: UploadFile = File(...),
    current_user: CurrentUserContext = Depends(require_permission("admin:manage")),
    db: Session = Depends(get_db),
):
    """Import real business records from a user-uploaded CSV file."""
    raw = await file.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")

    reader = csv.DictReader(io.StringIO(text))
    org_id = current_user.organization_id
    inserted = 0
    errors: list[str] = []
    kind = entity_type.strip().lower()

    for idx, row in enumerate(reader, start=2):
        clean = {str(k).strip().lower(): (v or "").strip() for k, v in row.items() if k}
        try:
            if kind == "warehouses":
                db.add(
                    Warehouse(
                        organization_id=org_id,
                        code=clean["code"],
                        name=clean["name"],
                        city=clean.get("city", ""),
                        address=clean.get("address", ""),
                        capacity_units=int(clean.get("capacity_units") or 5000),
                        is_synthetic_demo=False,
                    )
                )
            elif kind == "products":
                wh_code = clean.get("warehouse_code")
                wh = (
                    db.query(Warehouse).filter(Warehouse.organization_id == org_id, Warehouse.code == wh_code).first()
                    if wh_code
                    else db.query(Warehouse).filter(Warehouse.organization_id == org_id).first()
                )
                if not wh:
                    raise ValueError("No matching warehouse found; upload or create a warehouse first.")
                prod = Product(
                    organization_id=org_id,
                    sku=clean["sku"],
                    name=clean["name"],
                    category=clean.get("category") or "General",
                    unit_price=float(clean.get("unit_price") or 0),
                    unit_weight_kg=float(clean.get("unit_weight_kg") or 1.0),
                    reorder_threshold=int(clean.get("reorder_threshold") or 20),
                    is_synthetic_demo=False,
                )
                db.add(prod)
                db.flush()
                qty = int(clean.get("quantity") or 0)
                inv = Inventory(
                    organization_id=org_id,
                    warehouse_id=wh.id,
                    product_id=prod.id,
                    quantity_on_hand=qty,
                    quantity_reserved=0,
                    min_stock_level=prod.reorder_threshold,
                )
                db.add(inv)
                db.flush()
                if qty > 0:
                    db.add(
                        InventoryMovement(
                            organization_id=org_id,
                            inventory_id=inv.id,
                            warehouse_id=wh.id,
                            product_id=prod.id,
                            movement_type="inbound",
                            quantity=qty,
                            reference_type="csv_import",
                            notes="Imported via CSV",
                        )
                    )
            elif kind == "customers":
                db.add(
                    Customer(
                        organization_id=org_id,
                        code=clean["code"],
                        name=clean["name"],
                        company=clean.get("company") or clean["name"],
                        email=clean["email"],
                        phone=clean.get("phone", ""),
                        address=clean.get("address", ""),
                        city=clean.get("city", ""),
                        zone=clean.get("zone") or "General",
                        tier=clean.get("tier") or "Enterprise",
                        is_synthetic_demo=False,
                    )
                )
            elif kind == "vehicles":
                db.add(
                    Vehicle(
                        organization_id=org_id,
                        registration_no=clean["registration_no"],
                        name=clean["name"],
                        vehicle_type=clean.get("vehicle_type") or "Cargo Van",
                        capacity_units=int(clean.get("capacity_units") or 30),
                        capacity_kg=float(clean.get("capacity_kg") or 1200),
                        cost_per_km=float(clean.get("cost_per_km") or 20),
                        fuel_type=clean.get("fuel_type") or "Diesel",
                        home_city=clean.get("home_city", ""),
                        is_synthetic_demo=False,
                    )
                )
            elif kind == "drivers":
                db.add(
                    Driver(
                        organization_id=org_id,
                        driver_code=clean["driver_code"],
                        full_name=clean["full_name"],
                        phone=clean.get("phone", ""),
                        license_number=clean["license_number"],
                        home_city=clean.get("home_city", ""),
                        is_synthetic_demo=False,
                    )
                )
            elif kind == "employees":
                skills_raw = clean.get("skills", "")
                skills = [s.strip() for s in skills_raw.split(";") if s.strip()]
                db.add(
                    Employee(
                        organization_id=org_id,
                        employee_code=clean["employee_code"],
                        full_name=clean["full_name"],
                        email=clean["email"],
                        department=clean.get("department") or "Operations",
                        role_title=clean.get("role_title") or "Coordinator",
                        skills=skills,
                        city=clean.get("city", ""),
                        is_synthetic_demo=False,
                    )
                )
            elif kind == "suppliers":
                db.add(
                    Supplier(
                        organization_id=org_id,
                        code=clean["code"],
                        name=clean["name"],
                        contact_email=clean.get("contact_email", ""),
                        phone=clean.get("phone", ""),
                        city=clean.get("city", ""),
                        lead_time_days=int(clean.get("lead_time_days") or 3),
                        rating=float(clean.get("rating") or 4.5),
                        is_synthetic_demo=False,
                    )
                )
            else:
                raise HTTPException(status_code=400, detail=f"Unsupported entity_type '{entity_type}'.")
            inserted += 1
        except HTTPException:
            raise
        except Exception as exc:
            errors.append(f"Row {idx}: {exc}")

    record_audit_log(
        db,
        organization_id=org_id,
        actor_type="user",
        actor_id=current_user.email,
        action="data.csv_imported",
        resource_type=kind,
        details={"inserted": inserted, "errors_count": len(errors)},
    )
    db.commit()
    return {"entity_type": kind, "inserted": inserted, "errors": errors}

