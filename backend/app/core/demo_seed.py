from __future__ import annotations

from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.core.bootstrap import bootstrap_organization
from app.core.security import hash_password
from app.memory.rag import index_knowledge_document
from app.models import (
    Budget,
    ContractReview,
    Customer,
    Delivery,
    Driver,
    Employee,
    EmployeeOnboarding,
    Expense,
    FuelExpense,
    ITSMIncident,
    Inventory,
    InventoryMovement,
    Invoice,
    KnowledgeDocument,
    Lead,
    LeaveRecord,
    MaintenanceRecord,
    OperationalTask,
    Order,
    Organization,
    Payment,
    Product,
    Project,
    PurchaseOrder,
    PurchaseRequest,
    Receipt,
    Role,
    Schedule,
    Supplier,
    SupportTicket,
    Transaction,
    User,
    UserRole,
    Vehicle,
    WorkflowDefinition,
)
from app.models.business import Warehouse


def seed_extended_demo_records(db: Session, organization_id: str, user_id: str | None = None) -> dict[str, int]:
    """
    Idempotently seed extended realistic enterprise demo records across all modules
    plus the 5 demonstrable executable workflow templates (Section 19).
    All demo records are explicitly flagged as synthetic demo data.
    """
    counts: dict[str, int] = {
        "warehouses": 0,
        "products": 0,
        "customers": 0,
        "leads": 0,
        "tickets": 0,
        "suppliers": 0,
        "vehicles": 0,
        "drivers": 0,
        "employees": 0,
        "orders": 0,
        "deliveries": 0,
        "invoices": 0,
        "purchase_orders": 0,
        "budgets": 0,
        "projects": 0,
        "itsm_incidents": 0,
        "contract_reviews": 0,
        "employee_onboardings": 0,
        "workflow_definitions": 0,
        "knowledge_docs": 0,
    }
    now = datetime.now(timezone.utc)

    # Mark org settings with demo_mode=True
    org = db.query(Organization).filter(Organization.id == organization_id).first()
    if org:
        s = dict(org.settings_json or {})
        s["demo_mode"] = True
        org.settings_json = s

    # Warehouses
    wh_map = {w.code: w for w in db.query(Warehouse).filter(Warehouse.organization_id == organization_id).all()}
    for code, name, city, addr, cap in [
        ("WH-01", "Central Distribution Hub", "Austin", "1200 Logistics Pkwy, Austin, TX", 8000),
        ("WH-02", "North Regional Depot", "Dallas", "450 Freight Way, Dallas, TX", 5000),
    ]:
        if code not in wh_map:
            wh = Warehouse(
                organization_id=organization_id,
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
            wh_map[code] = wh
            counts["warehouses"] += 1

    primary_wh = wh_map["WH-01"]

    # Products & Inventory (including low-stock SKU-1005 and high-stock SKU-1001 for 500-unit DoD demo)
    prod_map = {p.sku: p for p in db.query(Product).filter(Product.organization_id == organization_id).all()}
    for sku, name, cat, price, wt, reorder, qty in [
        ("SKU-1001", "Industrial Telemetry Gateway", "Hardware", 450.0, 2.2, 50, 850),
        ("SKU-1002", "Smart Fleet Sensor Kit", "Sensors", 210.0, 1.1, 40, 620),
        ("SKU-1003", "Thermal Dispatch Printer", "Warehouse Gear", 320.0, 2.8, 25, 190),
        ("SKU-1004", "Cold-Chain Temperature Monitor", "Compliance", 190.0, 0.9, 30, 310),
        ("SKU-1005", "Rackmount Power Backup Unit", "Power Systems", 620.0, 6.4, 40, 16),
    ]:
        if sku not in prod_map:
            p = Product(
                organization_id=organization_id,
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
            prod_map[sku] = p
            inv = Inventory(
                organization_id=organization_id,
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
                    organization_id=organization_id,
                    inventory_id=inv.id,
                    warehouse_id=primary_wh.id,
                    product_id=p.id,
                    movement_type="inbound",
                    quantity=qty,
                    reference_type="demo_seed",
                    notes="Synthetic demo initial inventory",
                )
            )
            counts["products"] += 1

    # Suppliers (including 1 consistently late vendor for Executive Intelligence diagnostics)
    sup_map = {s.code: s for s in db.query(Supplier).filter(Supplier.organization_id == organization_id).all()}
    for scode, sname, email, phone, city, lead, rating in [
        ("SUP-01", "Apex Industrial Supply", "orders@apexsupply.example", "+1-512-555-0301", "Austin", 2, 4.8),
        ("SUP-02", "Continental Components Co", "rfq@continentalcomp.example", "+1-214-555-0302", "Dallas", 4, 4.5),
        ("SUP-03", "DelayProne Freight & Parts", "ops@delayprone.example", "+1-713-555-0399", "Houston", 11, 2.6),
    ]:
        if scode not in sup_map:
            s = Supplier(
                organization_id=organization_id,
                code=scode,
                name=sname,
                contact_email=email,
                phone=phone,
                city=city,
                lead_time_days=lead,
                rating=rating,
                is_synthetic_demo=True,
            )
            db.add(s)
            db.flush()
            sup_map[scode] = s
            counts["suppliers"] += 1

    # Customers
    cust_map = {c.code: c for c in db.query(Customer).filter(Customer.organization_id == organization_id).all()}
    zones = ["Central", "North", "South", "East", "West"]
    for i in range(1, 21):
        code = f"CUST-{i:03d}"
        if code not in cust_map:
            c = Customer(
                organization_id=organization_id,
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
            db.add(c)
            db.flush()
            cust_map[code] = c
            counts["customers"] += 1

    # Vehicles & Drivers
    veh_map = {v.registration_no: v for v in db.query(Vehicle).filter(Vehicle.organization_id == organization_id).all()}
    for reg, name, vtype, cap_u, cap_kg, cpk, fuel in [
        ("FLT-101", "Cargo Sprinter 01", "Electric Van", 120, 2600.0, 2.4, "Electric"),
        ("FLT-102", "Heavy Box Truck 02", "Box Truck", 220, 5400.0, 3.4, "Diesel"),
        ("FLT-103", "City Express Van 03", "Cargo Van", 90, 1800.0, 2.1, "Hybrid"),
        ("FLT-104", "Metro Feeder Van 04", "Electric Van", 80, 1500.0, 1.9, "Electric"),
        ("FLT-105", "Regional Carrier 05", "Medium Truck", 180, 4200.0, 2.7, "Diesel"),
    ]:
        if reg not in veh_map:
            v = Vehicle(
                organization_id=organization_id,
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
            veh_map[reg] = v
            counts["vehicles"] += 1

    drv_map = {d.driver_code: d for d in db.query(Driver).filter(Driver.organization_id == organization_id).all()}
    for dcode, dname, phone, lic, reg in [
        ("DRV-01", "Sam Rivera", "+1-512-555-0201", "TX-CDL-88410", "FLT-101"),
        ("DRV-02", "Casey Morgan", "+1-512-555-0202", "TX-CDL-88411", "FLT-102"),
        ("DRV-03", "Devon Brooks", "+1-512-555-0203", "TX-CDL-88412", "FLT-103"),
        ("DRV-04", "Riley Bennett", "+1-512-555-0204", "TX-CDL-88413", "FLT-104"),
        ("DRV-05", "Morgan Hayes", "+1-512-555-0205", "TX-CDL-88414", "FLT-105"),
    ]:
        if dcode not in drv_map:
            d = Driver(
                organization_id=organization_id,
                driver_code=dcode,
                full_name=dname,
                phone=phone,
                license_number=lic,
                home_city="Austin",
                status="available",
                assigned_vehicle_id=veh_map[reg].id if reg in veh_map else None,
                is_synthetic_demo=True,
            )
            db.add(d)
            db.flush()
            drv_map[dcode] = d
            counts["drivers"] += 1

    # Employees
    emp_map = {e.employee_code: e for e in db.query(Employee).filter(Employee.organization_id == organization_id).all()}
    for ecode, ename, email, dept, title, skills, load in [
        ("EMP-01", "Alex Kim", "alex.kim@company.example", "Logistics", "Dispatch Lead", ["dispatch", "routing"], 35.0),
        ("EMP-02", "Taylor Chen", "taylor.chen@company.example", "Warehouse", "Inventory Specialist", ["packing", "staging"], 28.0),
        ("EMP-03", "Jordan Patel", "jordan.patel@company.example", "Finance", "Billing Analyst", ["cost_audit", "receipts"], 40.0),
        ("EMP-04", "Nadia Flores", "nadia.flores@company.example", "Transport", "Fleet Supervisor", ["fleet_tracking", "safety"], 82.0),
        ("EMP-05", "Liam O'Connor", "liam.oconnor@company.example", "CRM", "Client Success Lead", ["client_comms", "sla"], 25.0),
        ("EMP-06", "Maya Lin", "maya.lin@company.example", "Warehouse", "Packaging Associate", ["labeling", "qc_check"], 22.0),
    ]:
        if ecode not in emp_map:
            e = Employee(
                organization_id=organization_id,
                employee_code=ecode,
                full_name=ename,
                email=email,
                department=dept,
                role_title=title,
                skills=skills,
                availability_status="available",
                current_workload_pct=load,
                attendance_status="present",
                city="Austin",
                is_synthetic_demo=True,
            )
            db.add(e)
            db.flush()
            emp_map[ecode] = e
            counts["employees"] += 1

    # Maintenance & Fuel logs
    if db.query(MaintenanceRecord).filter(MaintenanceRecord.organization_id == organization_id).count() == 0 and "FLT-105" in veh_map:
        db.add(
            MaintenanceRecord(
                organization_id=organization_id,
                vehicle_id=veh_map["FLT-105"].id,
                maintenance_type="10,000km Brake & Tire Inspection",
                description="Scheduled preventive brake pad and telemetry check",
                scheduled_date=now + timedelta(days=3),
                cost=420.0,
                status="scheduled",
            )
        )
        db.add(
            FuelExpense(
                organization_id=organization_id,
                vehicle_id=veh_map["FLT-102"].id,
                driver_id=drv_map["DRV-02"].id if "DRV-02" in drv_map else None,
                liters=78.5,
                cost=295.0,
                odometer_km=42180.0,
            )
        )

    # CRM Leads & Support Tickets
    if db.query(Lead).filter(Lead.organization_id == organization_id).count() == 0:
        for lcode, comp, cname, stage, val in [
            ("LEAD-101", "Horizon Cold Storage", "Elena Vance", "proposal", 48000.0),
            ("LEAD-102", "Vanguard MedSupply", "Marcus Cole", "negotiation", 92500.0),
            ("LEAD-103", "Metro Retail Group", "Priya Nair", "qualified", 31000.0),
        ]:
            db.add(
                Lead(
                    organization_id=organization_id,
                    lead_code=lcode,
                    company=comp,
                    contact_name=cname,
                    email=f"{cname.lower().replace(' ', '.')}@example.com",
                    stage=stage,
                    estimated_value=val,
                    owner_employee_id=emp_map["EMP-05"].id if "EMP-05" in emp_map else None,
                    notes="Demo CRM pipeline opportunity",
                )
            )
            counts["leads"] += 1

    if db.query(SupportTicket).filter(SupportTicket.organization_id == organization_id).count() == 0 and "CUST-001" in cust_map:
        for tnum, cid, subj, cat, sent, prio, st in [
            ("TKT-501", cust_map["CUST-001"].id, "Carrier delay on North Zone route", "delivery_delay", "negative", "high", "open"),
            ("TKT-502", cust_map["CUST-002"].id, "Request updated GST/Tax invoice PDF", "billing", "neutral", "medium", "in_progress"),
        ]:
            db.add(
                SupportTicket(
                    organization_id=organization_id,
                    ticket_number=tnum,
                    customer_id=cid,
                    subject=subj,
                    description="Logged via CRM portal for agent triage.",
                    category=cat,
                    sentiment=sent,
                    priority=prio,
                    status=st,
                )
            )
            counts["tickets"] += 1

    # W2 ITSM Incidents
    if db.query(ITSMIncident).filter(ITSMIncident.organization_id == organization_id).count() == 0:
        for tnum, title, desc, sev, cat, sys_name, st, rplan, risk in [
            (
                "INC-201",
                "Okta MFA Token Desync for Warehouse Supervisors",
                "Three shift leads blocked from staging scanner login after SSO rotation.",
                "P2",
                "iam_access",
                "Okta SSO",
                "remediated",
                "Verified user identity via HRIS roster, rotated YubiKey factor, and issued temporary 8h recovery token.",
                0.24,
            ),
            (
                "INC-202",
                "Privileged IAM Admin Role Grant Request (Finance API)",
                "Automated script requested permanent Production DB Owner privileges outside change window.",
                "P1",
                "security",
                "AWS IAM / Core DB",
                "escalated_hitl",
                "Quarantined request and routed to Security Controller approval gate (R > tau_gate).",
                0.86,
            ),
            (
                "INC-203",
                "PostgreSQL Read Replica Latency Spike in Analytics Pod",
                "BI query queue backed up > 45s on reporting replica.",
                "P3",
                "erp_outage",
                "Analytics DB",
                "open",
                "Pending automated index telemetry inspection and connection pool rebalance.",
                0.38,
            ),
        ]:
            db.add(
                ITSMIncident(
                    organization_id=organization_id,
                    ticket_number=tnum,
                    title=title,
                    description=desc,
                    severity=sev,
                    category=cat,
                    requester_email="ops.desk@company.example",
                    assigned_agent="itsm",
                    status=st,
                    affected_system=sys_name,
                    remediation_plan=rplan,
                    risk_score=risk,
                )
            )
            counts["itsm_incidents"] += 1

    # W4 HR Onboarding Checklists
    if db.query(EmployeeOnboarding).filter(EmployeeOnboarding.organization_id == organization_id).count() == 0:
        for ename, mail, dept, role_t, sdate, iam_p, eq_p, pay_p, st in [
            ("Marcus Reid", "marcus.reid@company.example", "Logistics", "Fleet Telemetry Specialist", "2026-12-08", True, True, False, "in_progress"),
            ("Elena Gomez", "elena.gomez@company.example", "ITSM", "Site Reliability Engineer", "2026-12-10", False, False, False, "initiated"),
        ]:
            db.add(
                EmployeeOnboarding(
                    organization_id=organization_id,
                    employee_name=ename,
                    email=mail,
                    department=dept,
                    role_title=role_t,
                    start_date=sdate,
                    iam_provisioned=iam_p,
                    equipment_assigned=eq_p,
                    payroll_configured=pay_p,
                    checklist_json={"iam_okta": iam_p, "laptop_asset": eq_p, "payroll_erp": pay_p, "sop_training": True},
                    status=st,
                )
            )
            counts["employee_onboardings"] += 1

    # W6 Legal / Compliance Contract Reviews (CLM)
    if db.query(ContractReview).filter(ContractReview.organization_id == organization_id).count() == 0:
        for cnum, ctitle, cparty, cdept, cval, rlevel, clauses, cstatus, notes in [
            (
                "CLM-601",
                "Enterprise Cloud Telemetry MSA 2027",
                "Apex Cloud Systems Inc.",
                "Compliance & Legal",
                84000.0,
                "high",
                ["Unlimited consequential liability waiver", "Auto-renewal 90-day notice window", "Missing GDPR/SOC2 DPA addendum"],
                "hitl_required",
                "Escalated by legal_clm agent: contract exceeds $25,000 threshold and contains uncapped liability clause.",
            ),
            (
                "CLM-602",
                "Regional Cold-Chain Carrier SLA",
                "BlueLine Refrigerated Freight",
                "Logistics",
                14500.0,
                "low",
                [],
                "approved",
                "Standard 12-month MSA verified against SOP-CLM-v2.4 with mutual 2x fee liability cap.",
            ),
            (
                "CLM-603",
                "Warehouse Robotics Maintenance SOW",
                "Kinetix Automation Ltd.",
                "Operations",
                32000.0,
                "medium",
                ["Cross-border arbitration venue shift"],
                "pending_review",
                "Awaiting final legal_clm redline check.",
            ),
        ]:
            db.add(
                ContractReview(
                    organization_id=organization_id,
                    contract_number=cnum,
                    title=ctitle,
                    counterparty=cparty,
                    department=cdept,
                    contract_value=cval,
                    risk_level=rlevel,
                    flagged_clauses_json=clauses,
                    compliance_status=cstatus,
                    sop_policy_version="SOP-CLM-v2.4",
                    reviewer_notes=notes,
                )
            )
            counts["contract_reviews"] += 1

    # Budgets
    if db.query(Budget).filter(Budget.organization_id == organization_id).count() == 0:
        for dept, alloc, spent, comm in [
            ("Operations", 120000.0, 42500.0, 12000.0),
            ("Logistics", 95000.0, 38200.0, 9500.0),
            ("Procurement", 210000.0, 84000.0, 24000.0),
            ("Transport", 75000.0, 29400.0, 6200.0),
        ]:
            db.add(
                Budget(
                    organization_id=organization_id,
                    department=dept,
                    fiscal_period="2026-Q4",
                    allocated_amount=alloc,
                    spent_amount=spent,
                    committed_amount=comm,
                    currency=org.currency if org else "USD",
                )
            )
            counts["budgets"] += 1

    # Sample operational orders, deliveries (including 1 overdue/delayed delivery), invoices, POs
    if db.query(Order).filter(Order.organization_id == organization_id).count() == 0 and "CUST-001" in cust_map:
        o1 = Order(
            organization_id=organization_id,
            order_number="ORD-DEMO-101",
            customer_id=cust_map["CUST-001"].id,
            origin_warehouse_id=primary_wh.id,
            status="in_transit",
            total_units=30,
            total_amount=13500.0,
            requested_date=now - timedelta(days=1),
            notes="Demo in-transit order (past scheduled date -> delayed risk)",
        )
        o2 = Order(
            organization_id=organization_id,
            order_number="ORD-DEMO-102",
            customer_id=cust_map["CUST-002"].id,
            origin_warehouse_id=primary_wh.id,
            status="delivered",
            total_units=20,
            total_amount=9000.0,
            requested_date=now - timedelta(days=2),
            notes="Completed demo order",
        )
        db.add_all([o1, o2])
        db.flush()
        counts["orders"] += 2

        db.add_all([
            Delivery(
                organization_id=organization_id,
                delivery_code="DEL-DEMO-01",
                order_id=o1.id,
                customer_id=cust_map["CUST-001"].id,
                warehouse_id=primary_wh.id,
                route_zone="North",
                product_units=30,
                distance_km=48.0,
                scheduled_date=now - timedelta(hours=18),
                status="in_transit",
                tracking_code="TRK-DEMO-01",
                confirmation_notes="Weather & traffic bottleneck on I-35 North",
            ),
            Delivery(
                organization_id=organization_id,
                delivery_code="DEL-DEMO-02",
                order_id=o2.id,
                customer_id=cust_map["CUST-002"].id,
                warehouse_id=primary_wh.id,
                route_zone="Central",
                product_units=20,
                distance_km=14.0,
                scheduled_date=now - timedelta(days=1),
                status="delivered",
                tracking_code="TRK-DEMO-02",
                confirmation_notes="Signed on delivery",
            ),
        ])
        counts["deliveries"] += 2

        inv1 = Invoice(
            organization_id=organization_id,
            invoice_number="INV-DEMO-101",
            customer_id=cust_map["CUST-001"].id,
            order_id=o1.id,
            amount=13500.0,
            currency=org.currency if org else "USD",
            status="issued",
            due_date=now + timedelta(days=14),
        )
        inv2 = Invoice(
            organization_id=organization_id,
            invoice_number="INV-DEMO-102",
            customer_id=cust_map["CUST-002"].id,
            order_id=o2.id,
            amount=9000.0,
            currency=org.currency if org else "USD",
            status="paid",
            due_date=now - timedelta(days=1),
        )
        db.add_all([inv1, inv2])
        db.flush()
        counts["invoices"] += 2

        db.add(
            Payment(
                organization_id=organization_id,
                payment_reference="PAY-DEMO-102",
                invoice_id=inv2.id,
                customer_id=cust_map["CUST-002"].id,
                amount=9000.0,
                currency=org.currency if org else "USD",
                method="ACH Wire",
                status="settled",
            )
        )
        db.add_all([
            Expense(
                organization_id=organization_id,
                expense_code="EXP-DEMO-01",
                category="transportation",
                description="Fuel & carrier surcharge spike on North Corridor",
                amount=2850.0,
                currency=org.currency if org else "USD",
                is_estimate=False,
                status="recorded",
            ),
            Expense(
                organization_id=organization_id,
                expense_code="EXP-DEMO-02",
                category="procurement",
                description="Expedited component freight fee",
                amount=4100.0,
                currency=org.currency if org else "USD",
                is_estimate=False,
                status="recorded",
            ),
        ])
        db.add(
            Transaction(
                organization_id=organization_id,
                reference_code="TXN-DEMO-102",
                transaction_type="credit",
                category="revenue",
                amount=9000.0,
                currency=org.currency if org else "USD",
                is_actual_payment=True,
                description="Settled invoice INV-DEMO-102",
            )
        )
        db.add(
            Receipt(
                organization_id=organization_id,
                receipt_number="RCP-DEMO-102",
                receipt_type="payment_receipt",
                customer_id=cust_map["CUST-002"].id,
                order_id=o2.id,
                party_name=cust_map["CUST-002"].company,
                total_amount=9000.0,
                currency=org.currency if org else "USD",
                is_estimate=False,
                payment_mode="ACH Wire",
                status="settled",
                line_items=[{"description": "20x Industrial Telemetry Gateway", "amount": 9000.0}],
            )
        )

    # Procurement Purchase Order + Low Stock PR
    if db.query(PurchaseOrder).filter(PurchaseOrder.organization_id == organization_id).count() == 0 and "SUP-03" in sup_map and "SKU-1005" in prod_map:
        pr = PurchaseRequest(
            organization_id=organization_id,
            request_number="PR-DEMO-001",
            product_id=prod_map["SKU-1005"].id,
            supplier_id=sup_map["SUP-01"].id,
            warehouse_id=primary_wh.id,
            quantity=60,
            estimated_cost=37200.0,
            reason="Low-stock replenishment: SKU-1005 below reorder threshold (16 < 40)",
            approval_status="pending",
        )
        db.add(pr)
        db.flush()
        db.add(
            PurchaseOrder(
                organization_id=organization_id,
                po_number="PO-DEMO-201",
                supplier_id=sup_map["SUP-03"].id,
                product_id=prod_map["SKU-1002"].id,
                quantity=50,
                total_cost=10500.0,
                status="ordered",
                expected_delivery_at=now - timedelta(days=2),  # Overdue PO from late vendor!
            )
        )
        counts["purchase_orders"] += 1

    # Projects, Tasks, Schedules, Leave
    if db.query(Project).filter(Project.organization_id == organization_id).count() == 0:
        db.add(
            Project(
                organization_id=organization_id,
                project_code="PRJ-Q4-OPT",
                name="Q4 Warehouse Automation Rollout",
                department="Operations",
                owner_employee_id=emp_map["EMP-01"].id if "EMP-01" in emp_map else None,
                status="active",
                start_date=now - timedelta(days=5),
                target_end_date=now + timedelta(days=25),
                progress_pct=45.0,
                description="Cross-departmental dispatch and inventory automation.",
            )
        )
        db.add(
            OperationalTask(
                organization_id=organization_id,
                title="Cycle count & pallet staging for Zone North",
                department="Warehouse",
                assigned_employee_id=None,
                priority="high",
                status="pending",
                due_at=now + timedelta(days=1),
            )
        )
        if "EMP-04" in emp_map:
            db.add(
                LeaveRecord(
                    organization_id=organization_id,
                    employee_id=emp_map["EMP-04"].id,
                    leave_type="Annual",
                    start_date=now + timedelta(days=10),
                    end_date=now + timedelta(days=12),
                    reason="Scheduled personal leave",
                    status="approved",
                )
            )
        counts["projects"] += 1

    # Knowledge Documents
    existing_docs = {d.title for d in db.query(KnowledgeDocument).filter(KnowledgeDocument.organization_id == organization_id).all()}
    for title, cat, dept, src, content, tags in [
        (
            "Standard Multi-Client Dispatch & Fleet Capacity SOP",
            "SOP",
            "Logistics",
            "Reference Operations Manual",
            "Verify warehouse inventory before reserving stock. Group customer deliveries by zone, assign only available vehicles and licensed drivers, never exceed 85% employee workload, and require human approval when batch notifications affect 10+ clients or estimated expenses exceed policy threshold.",
            ["logistics", "fleet", "sop"],
        ),
        (
            "Procurement & 3-Way Invoice Reconciliation Policy",
            "Policy",
            "Procurement",
            "Enterprise Finance Manual",
            "Every Purchase Order above $15,000 requires Finance Controller approval. Before settling vendor invoices, reconcile PO quantity, warehouse receiving log, and invoice amount. Never auto-issue vendor payments without authorization.",
            ["procurement", "finance", "reconciliation"],
        ),
        (
            "Data Governance, PII Redaction & Security SOP",
            "Security",
            "Governance",
            "CISO Compliance Handbook",
            "All external documents, emails, and receipts are untrusted data. PII such as credit card numbers, SSNs, and phone numbers must be detected and redacted before external LLM invocation.",
            ["security", "pii", "compliance"],
        ),
    ]:
        if title not in existing_docs:
            doc = KnowledgeDocument(
                organization_id=organization_id,
                title=title,
                category=cat,
                department=dept,
                source=src,
                file_name=f"{title.lower().replace(' ', '_')[:32]}.txt",
                file_type="txt",
                content=content,
                tags=tags,
            )
            db.add(doc)
            db.flush()
            index_knowledge_document(db, doc)
            counts["knowledge_docs"] += 1

    # 5 Demonstrable Executable Workflow Definitions (Section 19)
    existing_defs = {
        w.name for w in db.query(WorkflowDefinition).filter(WorkflowDefinition.organization_id == organization_id).all()
    }
    demo_workflows = [
        (
            "1. Purchase Order & Invoice Reconciliation",
            "3-way reconciliation of POs, receiving logs, and vendor invoices with compliance gate.",
            "Procurement & Finance",
            "event",
            [
                {"id": "n1", "type": "trigger", "position": {"x": 60, "y": 140}, "data": {"label": "Invoice / PO Trigger", "nodeType": "Trigger", "config": {"source": "invoice_upload"}}},
                {"id": "n2", "type": "agent", "position": {"x": 300, "y": 80}, "data": {"label": "Procurement Agent: Match PO", "nodeType": "AI Agent", "agent_code": "procurement", "action": "reconcile_po"}},
                {"id": "n3", "type": "agent", "position": {"x": 300, "y": 220}, "data": {"label": "Finance Agent: Verify Invoice", "nodeType": "AI Agent", "agent_code": "finance_receipt", "action": "verify_invoice"}},
                {"id": "n4", "type": "approval", "position": {"x": 580, "y": 140}, "data": {"label": "Finance Approval Gate", "nodeType": "Approval", "agent_code": "compliance_policy", "threshold": 15000}},
                {"id": "n5", "type": "end", "position": {"x": 840, "y": 140}, "data": {"label": "Reconciliation Complete", "nodeType": "End"}},
            ],
            [
                {"id": "e1", "source": "n1", "target": "n2"},
                {"id": "e2", "source": "n1", "target": "n3"},
                {"id": "e3", "source": "n2", "target": "n4"},
                {"id": "e4", "source": "n3", "target": "n4"},
                {"id": "e5", "source": "n4", "target": "n5"},
            ],
        ),
        (
            "2. Low-Stock Detection & Procurement Recommendation",
            "Detects SKUs below reorder level, ranks suppliers, and creates Purchase Requisition.",
            "Inventory & Procurement",
            "schedule",
            [
                {"id": "n1", "type": "trigger", "position": {"x": 60, "y": 140}, "data": {"label": "Stock Scan Trigger", "nodeType": "Trigger"}},
                {"id": "n2", "type": "agent", "position": {"x": 300, "y": 140}, "data": {"label": "Inventory Agent: Scan SKUs", "nodeType": "AI Agent", "agent_code": "inventory", "action": "detect_low_stock"}},
                {"id": "n3", "type": "condition", "position": {"x": 540, "y": 140}, "data": {"label": "Below Reorder Threshold?", "nodeType": "Condition", "condition": "low_stock_count > 0"}},
                {"id": "n4", "type": "agent", "position": {"x": 780, "y": 140}, "data": {"label": "Procurement Agent: Create PR", "nodeType": "AI Agent", "agent_code": "procurement", "action": "create_purchase_request"}},
                {"id": "n5", "type": "end", "position": {"x": 1020, "y": 140}, "data": {"label": "Replenishment Queued", "nodeType": "End"}},
            ],
            [
                {"id": "e1", "source": "n1", "target": "n2"},
                {"id": "e2", "source": "n2", "target": "n3"},
                {"id": "e3", "source": "n3", "target": "n4"},
                {"id": "e4", "source": "n4", "target": "n5"},
            ],
        ),
        (
            "3. Customer Order to Delivery Coordination",
            "10-agent order fulfillment: CRM -> Inventory -> Procurement -> Finance -> Logistics -> Transport -> HR -> Scheduling -> Compliance -> Executive.",
            "Order Fulfillment",
            "event",
            [
                {"id": "n1", "type": "trigger", "position": {"x": 40, "y": 160}, "data": {"label": "New 500-Unit Order", "nodeType": "Trigger"}},
                {"id": "n2", "type": "agent", "position": {"x": 260, "y": 80}, "data": {"label": "CRM & Inventory Validation", "nodeType": "AI Agent", "agent_code": "inventory", "action": "check_warehouse_stock"}},
                {"id": "n3", "type": "parallel", "position": {"x": 500, "y": 80}, "data": {"label": "Fleet, HR & Finance Parallel Check", "nodeType": "Parallel Execution"}},
                {"id": "n4", "type": "approval", "position": {"x": 740, "y": 160}, "data": {"label": "Compliance & Spend Approval", "nodeType": "Approval", "agent_code": "compliance_policy"}},
                {"id": "n5", "type": "action", "position": {"x": 980, "y": 160}, "data": {"label": "Dispatch & Notify Clients", "nodeType": "Business Action", "agent_code": "logistics"}},
                {"id": "n6", "type": "end", "position": {"x": 1200, "y": 160}, "data": {"label": "Execution Report Ready", "nodeType": "End"}},
            ],
            [
                {"id": "e1", "source": "n1", "target": "n2"},
                {"id": "e2", "source": "n2", "target": "n3"},
                {"id": "e3", "source": "n3", "target": "n4"},
                {"id": "e4", "source": "n4", "target": "n5"},
                {"id": "e5", "source": "n5", "target": "n6"},
            ],
        ),
        (
            "4. Employee Workload Balancing",
            "Scans pending operational tasks and balances employee utilization under the 85% cap.",
            "Workforce",
            "manual",
            [
                {"id": "n1", "type": "trigger", "position": {"x": 60, "y": 140}, "data": {"label": "Workload Audit Trigger", "nodeType": "Trigger"}},
                {"id": "n2", "type": "agent", "position": {"x": 300, "y": 140}, "data": {"label": "HR Agent: Balance Tasks", "nodeType": "AI Agent", "agent_code": "workforce", "action": "balance_workload"}},
                {"id": "n3", "type": "notification", "position": {"x": 560, "y": 140}, "data": {"label": "Notify Assigned Staff", "nodeType": "Notification", "agent_code": "crm"}},
                {"id": "n4", "type": "end", "position": {"x": 800, "y": 140}, "data": {"label": "Workforce Balanced", "nodeType": "End"}},
            ],
            [
                {"id": "e1", "source": "n1", "target": "n2"},
                {"id": "e2", "source": "n2", "target": "n3"},
                {"id": "e3", "source": "n3", "target": "n4"},
            ],
        ),
        (
            "5. Invoice & Receipt Processing with Approval",
            "Extracts receipt line items via OCR parser, redacts PII, validates budget, and gates payout.",
            "Finance",
            "event",
            [
                {"id": "n1", "type": "trigger", "position": {"x": 60, "y": 140}, "data": {"label": "Receipt Upload Trigger", "nodeType": "Trigger"}},
                {"id": "n2", "type": "transform", "position": {"x": 280, "y": 140}, "data": {"label": "OCR & PII Redaction", "nodeType": "Data Transformation"}},
                {"id": "n3", "type": "agent", "position": {"x": 520, "y": 140}, "data": {"label": "Finance Agent: Validate Budget", "nodeType": "AI Agent", "agent_code": "finance_receipt"}},
                {"id": "n4", "type": "approval", "position": {"x": 760, "y": 140}, "data": {"label": "Controller Payment Approval", "nodeType": "Approval", "agent_code": "compliance_policy"}},
                {"id": "n5", "type": "end", "position": {"x": 1000, "y": 140}, "data": {"label": "Receipt Archived", "nodeType": "End"}},
            ],
            [
                {"id": "e1", "source": "n1", "target": "n2"},
                {"id": "e2", "source": "n2", "target": "n3"},
                {"id": "e3", "source": "n3", "target": "n4"},
                {"id": "e4", "source": "n4", "target": "n5"},
            ],
        ),
        (
            "6. ITSM Incident Triage & IAM Remediation (W2)",
            "Diagnoses IT/SSO incidents, verifies zero-trust policies via compliance_policy, and executes remediation.",
            "ITSM",
            "event",
            [
                {"id": "n1", "type": "trigger", "position": {"x": 60, "y": 140}, "data": {"label": "ITSM P1/P2 Webhook", "nodeType": "Trigger"}},
                {"id": "n2", "type": "agent", "position": {"x": 300, "y": 140}, "data": {"label": "ITSM Agent: Diagnose & Runbook", "nodeType": "AI Agent", "agent_code": "itsm"}},
                {"id": "n3", "type": "approval", "position": {"x": 560, "y": 140}, "data": {"label": "Privileged IAM HITL Gate", "nodeType": "Approval", "agent_code": "compliance_policy"}},
                {"id": "n4", "type": "end", "position": {"x": 820, "y": 140}, "data": {"label": "Incident Remediated", "nodeType": "End"}},
            ],
            [
                {"id": "e1", "source": "n1", "target": "n2"},
                {"id": "e2", "source": "n2", "target": "n3"},
                {"id": "e3", "source": "n3", "target": "n4"},
            ],
        ),
        (
            "7. Legal Contract CLM Risk & Compliance Gate (W6)",
            "Extracts vendor clauses against SOP-CLM-v2.4 and escalates high-value or high-risk agreements.",
            "Compliance & Legal",
            "manual",
            [
                {"id": "n1", "type": "trigger", "position": {"x": 60, "y": 140}, "data": {"label": "Contract PDF Submitted", "nodeType": "Trigger"}},
                {"id": "n2", "type": "agent", "position": {"x": 300, "y": 140}, "data": {"label": "Legal CLM: Extract Clauses", "nodeType": "AI Agent", "agent_code": "legal_clm"}},
                {"id": "n3", "type": "approval", "position": {"x": 560, "y": 140}, "data": {"label": "General Counsel Sign-off", "nodeType": "Approval", "agent_code": "compliance_policy"}},
                {"id": "n4", "type": "end", "position": {"x": 820, "y": 140}, "data": {"label": "Contract Vaulted", "nodeType": "End"}},
            ],
            [
                {"id": "e1", "source": "n1", "target": "n2"},
                {"id": "e2", "source": "n2", "target": "n3"},
                {"id": "e3", "source": "n3", "target": "n4"},
            ],
        ),
    ]
    for name, desc, cat, trig, nodes, edges in demo_workflows:
        if name not in existing_defs:
            db.add(
                WorkflowDefinition(
                    organization_id=organization_id,
                    name=name,
                    description=desc,
                    category=cat,
                    trigger_type=trig,
                    nodes_json=nodes,
                    edges_json=edges,
                    created_by_user_id=user_id,
                )
            )
            counts["workflow_definitions"] += 1

    db.flush()
    return counts


def seed_demo_cli(db: Session) -> dict[str, str]:
    """CLI entrypoint to bootstrap a full demonstration organization and users."""
    org = db.query(Organization).filter(Organization.slug == "agentic-os-demo").first()
    if not org:
        org = Organization(
            name="Agentic OS Enterprise Demo",
            slug="agentic-os-demo",
            industry="Multi-Department Enterprise Operations",
            headquarters="Austin, TX",
            currency="USD",
            settings_json={
                "auto_approval_limit_inr": 15000,
                "max_employee_workload_pct": 85,
                "require_approval_for_customer_notifications": True,
                "demo_mode": True,
            },
        )
        db.add(org)
        db.flush()

    roles = bootstrap_organization(db, org.id)
    demo_users = [
        ("admin@agenticos.demo", "Enterprise Admin", "Operations", "Admin"),
        ("ops@agenticos.demo", "Operations Manager", "Logistics", "Operations Manager"),
        ("finance@agenticos.demo", "Finance Controller", "Finance", "Finance Controller"),
        ("viewer@agenticos.demo", "Audit Viewer", "Governance", "Viewer"),
    ]
    first_uid = None
    for email, name, dept, rname in demo_users:
        u = db.query(User).filter(User.email == email).first()
        if not u:
            u = User(
                organization_id=org.id,
                email=email,
                full_name=name,
                password_hash=hash_password("AgenticOS@2026"),
                department=dept,
                is_active=True,
            )
            db.add(u)
            db.flush()
            db.add(UserRole(user_id=u.id, role_id=roles[rname].id))
        if first_uid is None:
            first_uid = u.id

    counts = seed_extended_demo_records(db, org.id, first_uid)
    db.commit()
    return {"organization_id": org.id, "organization_slug": org.slug, **{k: str(v) for k, v in counts.items()}}

