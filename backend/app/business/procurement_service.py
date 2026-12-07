from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.models.business import Product, Supplier
from app.models.finance import PurchaseOrder, PurchaseRequest


def create_low_stock_purchase_request(
    db: Session,
    organization_id: str,
    product_id: str,
    warehouse_id: str | None,
    quantity: int,
    reason: str,
    workflow_id: str | None = None,
) -> PurchaseRequest:
    prod = db.query(Product).filter(Product.id == product_id, Product.organization_id == organization_id).first()
    supplier = (
        db.query(Supplier)
        .filter(Supplier.organization_id == organization_id, Supplier.deleted_at.is_(None), Supplier.status == "active")
        .order_by(Supplier.rating.desc())
        .first()
    )
    unit_cost = (prod.unit_price * 0.75) if prod else 2000.0
    pr = PurchaseRequest(
        organization_id=organization_id,
        request_number=f"PR-{uuid.uuid4().hex[:6].upper()}",
        product_id=product_id,
        supplier_id=supplier.id if supplier else None,
        warehouse_id=warehouse_id,
        origin_workflow_id=workflow_id,
        quantity=quantity,
        estimated_cost=round(quantity * unit_cost, 2),
        reason=reason,
        approval_status="pending",
    )
    db.add(pr)
    db.flush()
    return pr


def convert_request_to_po(
    db: Session,
    organization_id: str,
    purchase_request_id: str,
    workflow_id: str | None = None,
) -> PurchaseOrder:
    pr = (
        db.query(PurchaseRequest)
        .filter(PurchaseRequest.id == purchase_request_id, PurchaseRequest.organization_id == organization_id)
        .first()
    )
    if not pr:
        raise ValueError("Purchase request not found.")
    if not pr.supplier_id:
        supplier = (
            db.query(Supplier)
            .filter(Supplier.organization_id == organization_id, Supplier.deleted_at.is_(None))
            .first()
        )
        if not supplier:
            raise ValueError("No active supplier available.")
        supplier_id = supplier.id
        lead_days = supplier.lead_time_days
    else:
        supplier = db.query(Supplier).filter(Supplier.id == pr.supplier_id).first()
        supplier_id = pr.supplier_id
        lead_days = supplier.lead_time_days if supplier else 3

    pr.approval_status = "converted"
    po = PurchaseOrder(
        organization_id=organization_id,
        po_number=f"PO-{uuid.uuid4().hex[:6].upper()}",
        supplier_id=supplier_id,
        product_id=pr.product_id,
        purchase_request_id=pr.id,
        origin_workflow_id=workflow_id or pr.origin_workflow_id,
        quantity=pr.quantity,
        total_cost=pr.estimated_cost,
        status="ordered",
        expected_delivery_at=datetime.now(timezone.utc) + timedelta(days=lead_days),
    )
    db.add(po)
    db.flush()
    return po

