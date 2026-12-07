from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from sqlalchemy.orm import Session

from app.agents.runtime import post_agent_message, record_audit_log, update_agent_status
from app.business.procurement_service import create_low_stock_purchase_request
from app.core.model_router import record_model_usage, select_model_for_task
from app.models import (
    Approval,
    Budget,
    ContractReview,
    Customer,
    Delivery,
    Employee,
    EmployeeOnboarding,
    Expense,
    FuelExpense,
    ITSMIncident,
    Inventory,
    Invoice,
    OperationalTask,
    Order,
    Payment,
    Product,
    PurchaseOrder,
    PurchaseRequest,
    Schedule,
    Supplier,
    SupportTicket,
    Workflow,
)


def answer_executive_query(
    db: Session,
    organization_id: str,
    question: str,
    user_id: str | None = None,
) -> dict[str, Any]:
    """
    Executive Intelligence Agent:
    Queries real organization records across Finance, Logistics, Inventory, Procurement,
    Workforce, Scheduling, and Governance before producing grounded insights & proposed actions.
    """
    import time

    t0 = time.perf_counter()
    q = (question or "").strip()
    lower = q.lower()
    now = datetime.now(timezone.utc)

    update_agent_status(db, organization_id, "executive_intelligence", "working", f"Analyze: {q[:80]}")

    # Gather live organizational snapshots
    expenses = db.query(Expense).filter(Expense.organization_id == organization_id, Expense.deleted_at.is_(None)).all()
    payments = db.query(Payment).filter(Payment.organization_id == organization_id).all()
    invoices = db.query(Invoice).filter(Invoice.organization_id == organization_id, Invoice.deleted_at.is_(None)).all()
    budgets = db.query(Budget).filter(Budget.organization_id == organization_id).all()
    deliveries = db.query(Delivery).filter(Delivery.organization_id == organization_id, Delivery.deleted_at.is_(None)).all()
    suppliers = db.query(Supplier).filter(Supplier.organization_id == organization_id, Supplier.deleted_at.is_(None)).all()
    pos = db.query(PurchaseOrder).filter(PurchaseOrder.organization_id == organization_id, PurchaseOrder.deleted_at.is_(None)).all()
    employees = db.query(Employee).filter(Employee.organization_id == organization_id, Employee.deleted_at.is_(None)).all()
    inv_rows = (
        db.query(Inventory, Product)
        .join(Product, Inventory.product_id == Product.id)
        .filter(Inventory.organization_id == organization_id, Product.deleted_at.is_(None))
        .all()
    )
    schedules = db.query(Schedule).filter(Schedule.organization_id == organization_id, Schedule.deleted_at.is_(None)).all()
    pending_approvals = db.query(Approval).filter(Approval.organization_id == organization_id, Approval.status == "pending").count()
    pending_tasks = db.query(OperationalTask).filter(OperationalTask.organization_id == organization_id, OperationalTask.status == "pending").all()
    open_incidents = db.query(ITSMIncident).filter(ITSMIncident.organization_id == organization_id, ITSMIncident.status.in_(["open", "escalated_hitl"])).all()
    flagged_contracts = db.query(ContractReview).filter(ContractReview.organization_id == organization_id, ContractReview.compliance_status != "approved").all()
    pending_onboardings = db.query(EmployeeOnboarding).filter(EmployeeOnboarding.organization_id == organization_id, EmployeeOnboarding.status != "completed").all()

    evidence: dict[str, Any] = {}
    findings: list[str] = []
    recommendations: list[str] = []
    executed_actions: list[str] = []
    proposed_actions: list[dict[str, Any]] = []
    intent = "executive_diagnostics"

    # 1. Delayed deliveries check
    delayed_deliveries = [
        d
        for d in deliveries
        if d.status in {"pending", "planned", "assigned", "in_transit"}
        and d.scheduled_date
        and (d.scheduled_date.replace(tzinfo=timezone.utc) if d.scheduled_date.tzinfo is None else d.scheduled_date) < now
    ]
    if any(k in lower for k in ("delay", "delayed", "deliveries", "shipment", "late delivery")):
        intent = "delivery_delay_analysis"
        evidence["delayed_deliveries"] = [
            {
                "delivery_code": d.delivery_code,
                "route_zone": d.route_zone,
                "status": d.status,
                "scheduled_date": d.scheduled_date.isoformat() if d.scheduled_date else None,
                "notes": d.confirmation_notes,
            }
            for d in delayed_deliveries
        ]
        if delayed_deliveries:
            findings.append(f"Detected {len(delayed_deliveries)} delayed/at-risk deliveries past scheduled SLA window.")
            recommendations.append("Reassign priority vehicles or notify affected customers via CRM Agent.")
        else:
            findings.append("No deliveries are currently past their scheduled delivery window.")

    # 2. Late vendors check
    late_pos = [
        po
        for po in pos
        if po.status in {"ordered", "draft", "approved"}
        and po.expected_delivery_at
        and (po.expected_delivery_at.replace(tzinfo=timezone.utc) if po.expected_delivery_at.tzinfo is None else po.expected_delivery_at) < now
    ]
    poor_vendors = [s for s in suppliers if s.rating < 3.5 or s.lead_time_days > 7]
    if any(k in lower for k in ("vendor", "supplier", "late", "procurement")):
        intent = "vendor_performance_analysis"
        evidence["late_purchase_orders"] = [
            {"po_number": po.po_number, "status": po.status, "expected": po.expected_delivery_at.isoformat() if po.expected_delivery_at else None}
            for po in late_pos
        ]
        evidence["underperforming_vendors"] = [
            {"code": s.code, "name": s.name, "rating": s.rating, "lead_time_days": s.lead_time_days}
            for s in poor_vendors
        ]
        if poor_vendors or late_pos:
            findings.append(
                f"Identified {len(poor_vendors)} underperforming vendor(s) (rating < 3.5 or lead > 7d) and {len(late_pos)} overdue PO(s)."
            )
            recommendations.append("Shift replenishment orders to higher-rated suppliers (e.g., SUP-01, rating >= 4.5).")
        else:
            findings.append("All active suppliers are operating within target SLA and rating thresholds.")

    # 3. Cost & Financial position check
    settled_rev = sum(p.amount for p in payments if p.status == "settled")
    actual_exp = sum(e.amount for e in expenses if not e.is_estimate)
    est_exp = sum(e.amount for e in expenses if e.is_estimate)
    ar_outstanding = sum(i.amount for i in invoices if i.status in {"issued", "overdue"})
    by_cat: dict[str, float] = {}
    for e in expenses:
        by_cat[e.category] = by_cat.get(e.category, 0.0) + e.amount

    if any(k in lower for k in ("cost", "expense", "financial", "revenue", "budget", "profit", "report")):
        intent = "financial_analysis"
        evidence["financial_position"] = {
            "settled_revenue": round(settled_rev, 2),
            "actual_expenses": round(actual_exp, 2),
            "estimated_expenses": round(est_exp, 2),
            "accounts_receivable": round(ar_outstanding, 2),
            "expense_by_category": {k: round(v, 2) for k, v in sorted(by_cat.items(), key=lambda x: x[1], reverse=True)},
            "budgets": [
                {"department": b.department, "allocated": b.allocated_amount, "spent": b.spent_amount, "committed": b.committed_amount}
                for b in budgets
            ],
        }
        top_cat = max(by_cat.items(), key=lambda x: x[1])[0] if by_cat else "none"
        findings.append(
            f"Settled revenue is {settled_rev:,.2f}; actual recorded expenses are {actual_exp:,.2f} (estimates: {est_exp:,.2f}); top cost driver is '{top_cat}'."
        )
        if actual_exp + est_exp > settled_rev:
            recommendations.append("Review top expense category and enforce stricter PO/transport spend caps.")
        if ar_outstanding > 0:
            recommendations.append(f"Follow up on {ar_outstanding:,.2f} in outstanding accounts receivable invoices.")

    # 4. Workforce workload check
    overloaded = [e for e in employees if e.current_workload_pct >= 75.0]
    dept_loads: dict[str, list[float]] = {}
    for e in employees:
        dept_loads.setdefault(e.department, []).append(e.current_workload_pct)
    if any(k in lower for k in ("workload", "department", "employee", "staff", "workforce", "assign")):
        intent = "workforce_analysis"
        evidence["department_workloads"] = {
            dept: round(sum(vals) / len(vals), 1) for dept, vals in dept_loads.items() if vals
        }
        evidence["high_load_employees"] = [
            {"code": e.employee_code, "name": e.full_name, "department": e.department, "workload_pct": e.current_workload_pct}
            for e in overloaded
        ]
        if overloaded:
            findings.append(f"{len(overloaded)} employee(s) are near or above workload threshold (>= 75%).")
            recommendations.append("Rebalance pending tasks to employees below 50% utilization.")

    # 5. Scheduling conflicts check
    if any(k in lower for k in ("schedule", "conflict", "calendar")):
        intent = "schedule_conflict_analysis"
        conflicts: list[dict[str, Any]] = []
        by_res: dict[str, list[Schedule]] = {}
        for s in schedules:
            if s.resource_id:
                by_res.setdefault(s.resource_id, []).append(s)
        for res_id, items in by_res.items():
            items_sorted = sorted(items, key=lambda x: x.start_time)
            for i in range(len(items_sorted) - 1):
                a, b = items_sorted[i], items_sorted[i + 1]
                if a.end_time > b.start_time:
                    conflicts.append(
                        {"resource_id": res_id, "schedule_a": a.title, "schedule_b": b.title}
                    )
        evidence["scheduling_conflicts"] = conflicts
        findings.append(f"Scanned {len(schedules)} schedule entries and detected {len(conflicts)} resource conflict(s).")

    # 6. Inventory sufficiency / low stock check
    low_stock = [
        {"sku": p.sku, "name": p.name, "available": inv.quantity_available, "reorder_threshold": p.reorder_threshold, "product_id": p.id, "warehouse_id": inv.warehouse_id}
        for inv, p in inv_rows
        if inv.quantity_available < p.reorder_threshold
    ]
    if any(k in lower for k in ("inventory", "stock", "reorder", "sufficient", "tomorrow")):
        intent = "inventory_readiness"
        tomorrow_orders = [o for o in db.query(Order).filter(Order.organization_id == organization_id, Order.status.in_(["planned", "confirmed"])).all()]
        total_avail = sum(inv.quantity_available for inv, _ in inv_rows)
        total_needed = sum(o.total_units for o in tomorrow_orders)
        evidence["inventory_summary"] = {
            "total_available_units": total_avail,
            "pending_order_units": total_needed,
            "sufficient_for_pending_orders": total_avail >= total_needed,
            "low_stock_skus": low_stock,
        }
        findings.append(
            f"Total available inventory is {total_avail} units against {total_needed} pending order units; {len(low_stock)} SKU(s) are below reorder threshold."
        )

    # 7. Action-oriented commands (clearly distinguishing executed vs proposed!)
    if "purchase requisition" in lower and ("reorder" in lower or "low" in lower or "below" in lower):
        intent = "action_create_low_stock_pr"
        created_prs = []
        for item in low_stock:
            pr = create_low_stock_purchase_request(
                db=db,
                organization_id=organization_id,
                product_id=item["product_id"],
                warehouse_id=item["warehouse_id"],
                quantity=max(30, item["reorder_threshold"] * 2 - item["available"]),
                reason=f"Triggered by Executive Command: {item['sku']} available ({item['available']}) < threshold ({item['reorder_threshold']})",
            )
            created_prs.append({"request_number": pr.request_number, "sku": item["sku"], "quantity": pr.quantity, "estimated_cost": pr.estimated_cost})
        if created_prs:
            executed_actions.append(f"Created {len(created_prs)} pending purchase requisition(s) for low-stock SKUs (awaiting PO conversion/approval).")
            evidence["created_purchase_requests"] = created_prs
        else:
            findings.append("No products are currently below their reorder threshold.")

    if "assign" in lower and ("employee" in lower or "staff" in lower) and ("task" in lower or "warehouse" in lower):
        intent = "action_assign_warehouse_tasks"
        avail_emps = sorted(
            [e for e in employees if e.availability_status == "available" and e.current_workload_pct < 75.0],
            key=lambda x: x.current_workload_pct,
        )
        assigned_list = []
        for task in pending_tasks:
            if not task.assigned_employee_id and avail_emps:
                emp = avail_emps[0]
                task.assigned_employee_id = emp.id
                task.status = "assigned"
                emp.current_workload_pct = min(85.0, emp.current_workload_pct + 15.0)
                assigned_list.append({"task": task.title, "employee": emp.full_name, "new_workload_pct": emp.current_workload_pct})
                avail_emps.sort(key=lambda x: x.current_workload_pct)
        if assigned_list:
            executed_actions.append(f"Assigned {len(assigned_list)} pending operational task(s) to available employees within 85% workload cap.")
            evidence["assigned_tasks"] = assigned_list
        else:
            findings.append("No unassigned pending tasks or eligible employees under workload cap found.")

    # 5b. ITSM & Legal Contract Risk Queries (W2 & W6)
    if any(k in lower for k in ("itsm", "incident", "iam", "outage", "okta", "security")):
        intent = "itsm_risk_diagnostics"
        findings.append(
            f"ITSM Telemetry (W2): {len(open_incidents)} open/escalated IT/IAM incident(s) detected across SSO and database tiers."
        )
        evidence["itsm_incidents"] = [
            {"ticket": i.ticket_number, "title": i.title, "severity": i.severity, "status": i.status, "risk_score": i.risk_score}
            for i in open_incidents
        ]
        if open_incidents:
            recommendations.append("Review escalated privileged IAM incident(s) in Approval Center and trigger autonomous runbooks for P2/P3 queue.")

    if any(k in lower for k in ("contract", "clm", "legal", "liability", "compliance", "indemnity")):
        intent = "clm_compliance_diagnostics"
        findings.append(
            f"Legal CLM Portfolio (W6): {len(flagged_contracts)} contract(s) pending or flagged under SOP-CLM-v2.4."
        )
        evidence["flagged_contracts"] = [
            {"contract": c.contract_number, "counterparty": c.counterparty, "value": c.contract_value, "risk": c.risk_level, "clauses": c.flagged_clauses_json}
            for c in flagged_contracts
        ]
        if flagged_contracts:
            recommendations.append("Escalate uncapped liability & missing-DPA agreements to General Counsel sign-off before execution.")

    # Default comprehensive management summary when general or prioritization question
    if not findings:
        findings = [
            f"Active Orders: {db.query(Order).filter(Order.organization_id == organization_id, Order.deleted_at.is_(None)).count()}, Delayed Deliveries: {len(delayed_deliveries)}, Low-Stock SKUs: {len(low_stock)}, Overdue POs: {len(late_pos)}, Open ITSM Incidents: {len(open_incidents)}, Flagged Contracts: {len(flagged_contracts)}, Pending Approvals: {pending_approvals}.",
            f"Financial Position: Settled Revenue {settled_rev:,.2f}, Recorded Expenses {actual_exp:,.2f}, Pending Estimates {est_exp:,.2f}. Active Onboarding Cohorts: {len(pending_onboardings)}.",
        ]
        if pending_approvals > 0:
            recommendations.append(f"Resolve {pending_approvals} pending approval request(s) in the Approval Center.")
        if low_stock:
            recommendations.append(f"Replenish {len(low_stock)} low-stock SKU(s) via Procurement Agent.")
        if delayed_deliveries:
            recommendations.append(f"Investigate {len(delayed_deliveries)} delayed delivery(ies) in Logistics.")
        if late_pos or poor_vendors:
            recommendations.append("Review late vendor POs and reallocate future orders to top-rated suppliers.")
        evidence["overview"] = {
            "delayed_deliveries": len(delayed_deliveries),
            "low_stock_skus": len(low_stock),
            "overdue_pos": len(late_pos),
            "pending_approvals": pending_approvals,
            "settled_revenue": round(settled_rev, 2),
            "actual_expenses": round(actual_exp, 2),
        }

    if delayed_deliveries:
        proposed_actions.append({"action": "Replan delayed deliveries", "agent": "logistics", "status": "proposed"})
    if low_stock:
        proposed_actions.append({"action": "Create replenishment PRs for low-stock SKUs", "agent": "procurement", "status": "proposed"})
    if pending_approvals:
        proposed_actions.append({"action": "Review gated approvals in Approval Center", "agent": "compliance_policy", "status": "proposed"})

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    choice = select_model_for_task(db, organization_id, "executive_intelligence", complexity="complex", context_chars=len(q))
    record_model_usage(
        db,
        organization_id=organization_id,
        agent_code="executive_intelligence",
        choice=choice,
        prompt_text=q,
        completion_text=" ".join(findings + recommendations),
        execution_time_ms=elapsed_ms,
        task_success=True,
    )
    update_agent_status(db, organization_id, "executive_intelligence", "completed", None, increment_success=True)
    record_audit_log(
        db,
        organization_id=organization_id,
        actor_type="user",
        actor_id=user_id or "system",
        action="executive_intelligence.query",
        resource_type="executive_insight",
        details={"question": q, "intent": intent},
    )
    db.commit()

    return {
        "question": q,
        "intent": intent,
        "agent": "executive_intelligence",
        "model_routing": {"provider": choice.provider, "model": choice.model_name, "reason": choice.routing_reason},
        "findings": findings,
        "recommendations": recommendations,
        "executed_actions": executed_actions,
        "proposed_actions": proposed_actions,
        "evidence": evidence,
        "latency_ms": elapsed_ms,
    }

