from __future__ import annotations

from datetime import datetime, timezone
import uuid
from typing import Any
from sqlalchemy.orm import Session

from app.models.finance import Expense, Invoice, Payment, Receipt, Transaction


def _short_code(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:6].upper()}"


def record_estimated_transport_expense(
    db: Session,
    organization_id: str,
    amount: float,
    description: str,
    workflow_id: str | None = None,
    vehicle_id: str | None = None,
    category: str = "transportation",
) -> Expense:
    """
    Record an estimated transportation expense.
    Strictly sets is_estimate=True and status='estimated' — never recorded as settled payment.
    """
    exp = Expense(
        organization_id=organization_id,
        expense_code=_short_code("EXP"),
        category=category,
        description=description,
        amount=round(amount, 2),
        currency="INR",
        is_estimate=True,
        origin_workflow_id=workflow_id,
        vehicle_id=vehicle_id,
        status="estimated",
        incurred_at=datetime.now(timezone.utc),
    )
    db.add(exp)
    db.add(
        Transaction(
            organization_id=organization_id,
            reference_code=_short_code("TXN-EST"),
            transaction_type="estimate_hold",
            category=category,
            amount=round(amount, 2),
            currency="INR",
            is_actual_payment=False,
            origin_workflow_id=workflow_id,
            description=f"[ESTIMATE] {description}",
        )
    )
    db.flush()
    return exp


def create_operational_receipt(
    db: Session,
    organization_id: str,
    party_name: str,
    total_amount: float,
    receipt_type: str = "delivery_receipt",
    customer_id: str | None = None,
    order_id: str | None = None,
    delivery_id: str | None = None,
    workflow_id: str | None = None,
    is_estimate: bool = True,
    payment_mode: str = "Estimated / Pending Settlement",
    line_items: list[dict[str, Any]] | None = None,
) -> Receipt:
    rcpt = Receipt(
        organization_id=organization_id,
        receipt_number=_short_code("RCPT"),
        receipt_type=receipt_type,
        customer_id=customer_id,
        order_id=order_id,
        delivery_id=delivery_id,
        origin_workflow_id=workflow_id,
        party_name=party_name,
        total_amount=round(total_amount, 2),
        currency="INR",
        is_estimate=is_estimate,
        payment_mode=payment_mode,
        status="issued",
        line_items=line_items or [],
        issued_at=datetime.now(timezone.utc),
    )
    db.add(rcpt)
    db.flush()
    return rcpt


def create_customer_invoice(
    db: Session,
    organization_id: str,
    customer_id: str,
    order_id: str | None,
    amount: float,
    workflow_id: str | None = None,
    due_date: datetime | None = None,
) -> Invoice:
    inv = Invoice(
        organization_id=organization_id,
        invoice_number=_short_code("INV"),
        customer_id=customer_id,
        order_id=order_id,
        origin_workflow_id=workflow_id,
        amount=round(amount, 2),
        currency="INR",
        status="issued",
        due_date=due_date,
    )
    db.add(inv)
    db.flush()
    return inv


def record_actual_payment(
    db: Session,
    organization_id: str,
    amount: float,
    invoice_id: str | None = None,
    customer_id: str | None = None,
    method: str = "Bank Transfer",
) -> Payment:
    pay = Payment(
        organization_id=organization_id,
        payment_reference=_short_code("PAY"),
        invoice_id=invoice_id,
        customer_id=customer_id,
        amount=round(amount, 2),
        currency="INR",
        method=method,
        status="settled",
        paid_at=datetime.now(timezone.utc),
    )
    db.add(pay)
    if invoice_id:
        inv = db.query(Invoice).filter(Invoice.id == invoice_id, Invoice.organization_id == organization_id).first()
        if inv:
            inv.status = "paid"
    db.add(
        Transaction(
            organization_id=organization_id,
            reference_code=_short_code("TXN-PAY"),
            transaction_type="credit",
            category="customer_payment",
            amount=round(amount, 2),
            currency="INR",
            is_actual_payment=True,
            description=f"Settled customer payment via {method}",
        )
    )
    db.flush()
    return pay

