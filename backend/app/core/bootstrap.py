from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import (
    Agent,
    AgentTool,
    CompanyPolicy,
    Department,
    IntegrationConnector,
    ModelRoutingPolicy,
    Permission,
    Role,
    RolePermission,
)

PERMISSIONS_CATALOG = [
    ("command:execute", "command", "Submit natural-language commands to Agentic OS"),
    ("workflow:read", "workflows", "View workflows and task graphs"),
    ("workflow:manage", "workflows", "Create, edit, approve, replan, retry, or cancel workflows"),
    ("agents:read", "agents", "View specialized agents and execution telemetry"),
    ("agents:manage", "agents", "Configure AI agents, system instructions, and routing tiers"),
    ("logistics:read", "logistics", "View deliveries and shipments"),
    ("logistics:write", "logistics", "Create and modify deliveries and shipments"),
    ("inventory:read", "inventory", "View warehouses, products, and stock levels"),
    ("inventory:write", "inventory", "Reserve stock and record inventory movements"),
    ("transport:read", "transport", "View vehicles and drivers"),
    ("transport:write", "transport", "Assign vehicles, drivers, and maintenance"),
    ("workforce:read", "workforce", "View employees, departments, and workload"),
    ("workforce:write", "workforce", "Allocate employees, leave, and schedules"),
    ("finance:read", "finance", "View receipts, invoices, expenses, budgets, and transactions"),
    ("finance:write", "finance", "Generate receipts, upload invoices, and record expenses"),
    ("crm:read", "crm", "View customers, leads, tickets, and communication history"),
    ("crm:write", "crm", "Update customers, leads, tickets, and dispatch notifications"),
    ("procurement:read", "procurement", "View suppliers, purchase requests, and POs"),
    ("procurement:write", "procurement", "Create purchase requests and purchase orders"),
    ("itsm:read", "itsm", "View IT incidents, access requests, and IAM remediation logs"),
    ("itsm:write", "itsm", "Create, triage, and remediate IT service incidents"),
    ("clm:read", "clm", "View legal contracts and compliance risk reviews"),
    ("clm:write", "clm", "Submit and review contracts in Legal CLM"),
    ("approvals:decide", "approvals", "Approve or reject human-in-the-loop requests"),
    ("audit:read", "audit", "View immutable audit logs, guardrail decisions, and security traces"),
    ("integrations:manage", "integrations", "Configure and test ERP/CRM/MCP connectors"),
    ("evaluations:run", "evaluations", "Run synthetic benchmark evaluations across architectures"),
    ("admin:manage", "admin", "Manage organization settings, users, roles, and policies"),
]

# (code, name, department, icon, responsibility, capabilities, tools, permissions, routing_tier, system_instructions)
AGENT_DEFINITIONS = [
    (
        "master_orchestrator",
        "Master Orchestrator Agent",
        "Core Kernel",
        "Cpu",
        "OS Planner Kernel: decomposes business objectives into dependency-aware DAG plans, coordinates specialized agents, handles dynamic replanning, and verifies final database state.",
        ["intent_decomposition", "dag_planning", "dynamic_replanning", "saga_compensation"],
        ["plan_workflow", "delegate_task", "replan_resources", "verify_execution"],
        ["command:execute", "workflow:manage"],
        "reasoning",
        "Act as the central deterministic-governed OS Planner Kernel. Decompose objectives across departments, respect policy gates, and verify every post-commit record.",
    ),
    (
        "executive_intelligence",
        "Executive Intelligence Agent",
        "Executive",
        "BrainCircuit",
        "Analyzes cross-departmental performance, diagnoses cost spikes, identifies delayed deliveries and late vendors, and generates prioritized management recommendations.",
        ["cross_department_analysis", "bottleneck_detection", "cost_optimization", "executive_briefing"],
        ["analyze_org_performance", "diagnose_operational_risks"],
        ["workflow:read", "finance:read", "logistics:read", "procurement:read"],
        "reasoning",
        "Retrieve actual organizational metrics from backend services before generating executive recommendations. Never fabricate KPIs.",
    ),
    (
        "note_intelligence",
        "Note Intelligence Agent",
        "Core Kernel",
        "Sparkles",
        "Extracts intents, entities, quantities, target dates, locations, constraints, and RAG SOP context from unstructured natural-language instructions.",
        ["entity_extraction", "intent_classification", "rag_sop_retrieval"],
        ["extract_entities", "retrieve_sop_context"],
        ["command:execute"],
        "balanced",
        "Extract structured parameters cleanly and retrieve relevant organizational SOPs and policies before planning.",
    ),
    (
        "logistics",
        "Logistics Agent",
        "Logistics",
        "PackageCheck",
        "Designs delivery requirements, creates customer orders, shipment batches, route zones, detects delivery delays, and tracks delivery lifecycles.",
        ["delivery_planning", "shipment_management", "delay_detection", "route_optimization"],
        ["create_delivery_plan", "create_delivery_orders", "update_delivery_status"],
        ["logistics:write"],
        "balanced",
        "Coordinate order fulfillment, shipment batching, and route assignments using real warehouse and customer data.",
    ),
    (
        "inventory",
        "Inventory Agent",
        "Inventory",
        "Warehouse",
        "Verifies warehouse stock availability, prevents over-allocation, reserves inventory units, forecasts demand, and triggers low-stock alerts.",
        ["stock_monitoring", "atomic_reservation", "low_stock_detection", "demand_forecasting"],
        ["check_warehouse_stock", "reserve_inventory", "detect_low_stock"],
        ["inventory:write"],
        "fast",
        "Guarantee zero negative inventory and flag any SKU dropping below reorder thresholds.",
    ),
    (
        "transport_fleet",
        "Transport and Fleet Agent",
        "Transport",
        "Truck",
        "Evaluates vehicle capacity, manages maintenance schedules, assigns suitable fleet vehicles and licensed drivers, and proposes multi-trip replans.",
        ["fleet_capacity_check", "driver_allocation", "maintenance_scheduling", "multi_trip_replanning"],
        ["check_fleet_capacity", "assign_vehicles_and_drivers", "replan_fleet_trips"],
        ["transport:write"],
        "balanced",
        "Match cargo units and weight against active vehicles without exceeding 100% capacity.",
    ),
    (
        "workforce",
        "HR and Workforce Agent",
        "Workforce",
        "Users",
        "Evaluates employee skills, leave, attendance, and workload percentages to allocate balanced staff without exceeding utilization caps.",
        ["skill_matching", "workload_balancing", "attendance_analysis", "task_allocation"],
        ["check_employee_availability", "allocate_employees"],
        ["workforce:write"],
        "balanced",
        "Assign available staff by skill match while keeping every employee at or below the 85% workload policy cap.",
    ),
    (
        "scheduling",
        "Scheduling Agent",
        "Operations",
        "CalendarClock",
        "Organizes conflict-free delivery slots, vehicle dispatch windows, project timelines, and employee shift schedules.",
        ["conflict_detection", "shift_scheduling", "timeline_coordination"],
        ["check_schedule_conflicts", "create_operational_schedules"],
        ["workforce:write"],
        "fast",
        "Detect time-window overlaps before persisting schedules for vehicles, drivers, and staff.",
    ),
    (
        "finance_receipt",
        "Finance and Receipt Agent",
        "Finance",
        "Receipt",
        "Processes invoices and receipts, forecasts cash-flow, tracks budgets, calculates operational cost estimates, and generates itemized PDF receipts.",
        ["invoice_reconciliation", "receipt_ocr_extraction", "expense_analysis", "budget_monitoring"],
        ["calculate_transport_cost", "record_estimated_expense", "generate_receipts"],
        ["finance:write"],
        "balanced",
        "Separate estimated operational costs from settled payments. Never issue autonomous payments without required human authorization.",
    ),
    (
        "crm",
        "CRM and Client Agent",
        "CRM",
        "ContactRound",
        "Manages customer profiles, leads, support tickets, sentiment categorization, and dispatches tracked customer notifications.",
        ["customer_resolution", "lead_pipeline", "ticket_categorization", "client_notification"],
        ["fetch_target_customers", "prepare_customer_notifications", "dispatch_notifications"],
        ["crm:write"],
        "fast",
        "Resolve verified customer records and respect batch customer notification governance thresholds.",
    ),
    (
        "procurement",
        "Procurement Agent",
        "Procurement",
        "ShoppingCart",
        "Evaluates supplier performance and lead times, creates purchase requisitions, matches invoices, and prepares purchase orders for approval.",
        ["vendor_evaluation", "purchase_requisition", "po_creation", "three_way_matching"],
        ["check_supplier_catalog", "create_purchase_request"],
        ["procurement:write"],
        "balanced",
        "Rank suppliers by rating and lead time, and route purchase orders exceeding limits through human approval.",
    ),
    (
        "compliance_policy",
        "Compliance and Security Agent",
        "Governance",
        "ShieldCheck",
        "Evaluates operations against deterministic policies, monetary limits, PII/injection guardrails, and triggers human-in-the-loop approval gates.",
        ["policy_verification", "pii_guardrail", "risk_scoring", "approval_gating"],
        ["evaluate_company_policies", "create_approval_gate"],
        ["approvals:decide", "workflow:manage"],
        "reasoning",
        "Enforce deterministic policy-as-code rules. Never allow an LLM output to bypass security, RBAC, PII, or monetary approval gates.",
    ),
    (
        "reporting_analytics",
        "Analytics Agent",
        "Analytics",
        "BarChart3",
        "Verifies persisted database state post-execution, computes KPIs and predictive trends, and compiles the final audit-linked execution report.",
        ["kpi_monitoring", "post_commit_verification", "predictive_analytics", "executive_reporting"],
        ["verify_persisted_records", "compile_execution_report"],
        ["workflow:read", "finance:read"],
        "balanced",
        "Verify actual persisted database records and report completed, pending, and failed actions accurately.",
    ),
    (
        "itsm",
        "IT Service Management Agent",
        "ITSM",
        "ServerCog",
        "Triages P1-P4 IT incidents, orchestrates IAM access provisioning, diagnoses ERP/SSO disruptions, and executes approved automated runbooks.",
        ["incident_triage", "iam_provisioning", "runbook_execution", "sla_escalation"],
        ["triage_itsm_incident", "provision_iam_access"],
        ["itsm:write", "workforce:read"],
        "balanced",
        "Diagnose IT incidents using historical runbooks, remediate Tier-1 access issues safely, and escalate privileged IAM changes through HITL.",
    ),
    (
        "legal_clm",
        "Compliance & Contract CLM Agent",
        "Compliance & Legal",
        "Scale",
        "Analyzes vendor MSAs, NDAs, and SOWs against enterprise legal playbooks, flags non-standard indemnity/IP clauses, and gates high-risk contracts.",
        ["clause_extraction", "liability_risk_scoring", "sop_alignment", "contract_gating"],
        ["analyze_contract_clauses", "flag_compliance_risk"],
        ["clm:write", "audit:read"],
        "reasoning",
        "Check every contract against SOP-CLM-v2.4. Flag unlimited liability, missing DPA, or contracts exceeding monetary thresholds for legal HITL review.",
    ),
]


def ensure_permissions_catalog(db: Session) -> dict[str, Permission]:
    existing = {p.code: p for p in db.query(Permission).all()}
    for code, module, desc in PERMISSIONS_CATALOG:
        if code not in existing:
            p = Permission(code=code, module=module, description=desc)
            db.add(p)
            db.flush()
            existing[code] = p
    db.commit()
    return existing


def bootstrap_organization(db: Session, organization_id: str) -> dict[str, Role]:
    """
    Initialize RBAC roles, departments, AI agents, routing policies, connectors, and governance policies
    for an organization. Does NOT insert any dummy business records.
    """
    perm_map = ensure_permissions_catalog(db)

    role_specs = {
        "Admin": ("Full organizational control across orchestration, modules, and governance", list(perm_map.keys())),
        "Operations Manager": (
            "Manage commands, workflows, logistics, inventory, fleet, workforce, scheduling, CRM, and approvals",
            [
                "command:execute",
                "workflow:read",
                "workflow:manage",
                "agents:read",
                "agents:manage",
                "logistics:read",
                "logistics:write",
                "inventory:read",
                "inventory:write",
                "transport:read",
                "transport:write",
                "workforce:read",
                "workforce:write",
                "finance:read",
                "crm:read",
                "crm:write",
                "procurement:read",
                "itsm:read",
                "itsm:write",
                "clm:read",
                "clm:write",
                "approvals:decide",
                "audit:read",
                "evaluations:run",
            ],
        ),
        "Finance Controller": (
            "Manage finance, receipts, procurement, reporting, and financial approvals",
            [
                "workflow:read",
                "agents:read",
                "logistics:read",
                "inventory:read",
                "finance:read",
                "finance:write",
                "procurement:read",
                "procurement:write",
                "approvals:decide",
                "audit:read",
            ],
        ),
        "Viewer": (
            "Read-only visibility across workflows, dashboards, and business modules",
            [
                "workflow:read",
                "agents:read",
                "logistics:read",
                "inventory:read",
                "transport:read",
                "workforce:read",
                "finance:read",
                "crm:read",
                "procurement:read",
                "itsm:read",
                "clm:read",
                "audit:read",
            ],
        ),
    }

    role_objs: dict[str, Role] = {}
    existing_roles = {
        r.name: r for r in db.query(Role).filter(Role.organization_id == organization_id).all()
    }
    for role_name, (desc, perm_codes) in role_specs.items():
        if role_name in existing_roles:
            role_objs[role_name] = existing_roles[role_name]
            continue
        r = Role(organization_id=organization_id, name=role_name, description=desc)
        db.add(r)
        db.flush()
        role_objs[role_name] = r
        for code in perm_codes:
            if code in perm_map:
                db.add(RolePermission(role_id=r.id, permission_id=perm_map[code].id))

    # Default Departments (organizational structure metadata)
    existing_depts = {
        d.code for d in db.query(Department).filter(Department.organization_id == organization_id).all()
    }
    default_depts = [
        ("OPS", "Operations", "Operations Director", 250000.0, "Core fulfillment and workflow execution"),
        ("LOG", "Logistics", "Logistics Lead", 180000.0, "Shipments, routing, and last-mile delivery"),
        ("INV", "Inventory", "Inventory Controller", 300000.0, "Warehouses, SKUs, and stock control"),
        ("FLT", "Transport", "Fleet Supervisor", 150000.0, "Fleet vehicles, drivers, and maintenance"),
        ("PRC", "Procurement", "Procurement Manager", 400000.0, "Vendor sourcing, PRs, and POs"),
        ("FIN", "Finance", "Finance Controller", 500000.0, "Invoices, receipts, budgets, and AP/AR"),
        ("HR", "Workforce", "HR Operations Lead", 200000.0, "Staffing, attendance, onboarding, leave, and workload"),
        ("CRM", "CRM", "Client Success Lead", 120000.0, "Accounts, leads, refunds, and support tickets"),
        ("ITSM", "ITSM", "IT Service Director", 220000.0, "IT incidents, IAM SSO access, and infrastructure SLA remediation"),
        ("LGL", "Compliance & Legal", "General Counsel", 180000.0, "Contract lifecycle management, regulatory compliance, and vendor SLA review"),
        ("GOV", "Governance", "Compliance Officer", 100000.0, "Policy-as-code, security, and audits"),
    ]
    for dcode, dname, dhead, dbudget, ddesc in default_depts:
        if dcode not in existing_depts:
            db.add(
                Department(
                    organization_id=organization_id,
                    code=dcode,
                    name=dname,
                    head_name=dhead,
                    budget_limit=dbudget,
                    description=ddesc,
                )
            )

    existing_agents = {
        a.code for a in db.query(Agent).filter(Agent.organization_id == organization_id).all()
    }
    for code, name, dept, icon, resp, caps, tools, perms, tier, instr in AGENT_DEFINITIONS:
        if code in existing_agents:
            continue
        agent = Agent(
            organization_id=organization_id,
            code=code,
            name=name,
            department=dept,
            icon=icon,
            responsibility=resp,
            capabilities=caps,
            model_provider="auto",
            model_name="gpt-4o" if tier == "reasoning" else "gpt-4o-mini",
            routing_tier=tier,
            system_instructions=instr,
            memory_access=["working", "episodic", "semantic"],
            status="idle",
            allowed_tools=tools,
            permissions_scope=perms,
        )
        db.add(agent)
        db.flush()
        for tool_name in tools:
            db.add(
                AgentTool(
                    organization_id=organization_id,
                    agent_id=agent.id,
                    tool_name=tool_name,
                    description=f"Permission-controlled backend tool '{tool_name}' for {name}",
                    permission_required=perms[0] if perms else "operations:execute",
                    is_sensitive=tool_name
                    in {"create_approval_gate", "dispatch_notifications", "create_purchase_request"},
                    mcp_compatible=True,
                )
            )

    existing_policies = {
        p.policy_code for p in db.query(CompanyPolicy).filter(CompanyPolicy.organization_id == organization_id).all()
    }
    default_policies = [
        (
            "POL-FIN-01",
            "Transportation & Operational Spend Gate",
            "Finance",
            "Operations with estimated spend above threshold ($25,000 default) require human approval before execution.",
            25000.0,
            True,
        ),
        (
            "POL-FLT-02",
            "Vehicle Capacity & Multi-Trip Safety",
            "Transport",
            "Vehicles must never exceed 100% unit or weight capacity; excess volume triggers multi-wave replanning.",
            None,
            False,
        ),
        (
            "POL-WKF-03",
            "Employee Workload Fair Cap",
            "Workforce",
            "Employees may not be assigned tasks exceeding 85% utilization without manager override.",
            85.0,
            True,
        ),
        (
            "POL-CRM-04",
            "Customer Notification Governance",
            "CRM",
            "Batch customer-facing notifications to 10 or more clients require human authorization.",
            10.0,
            True,
        ),
        (
            "POL-INV-05",
            "Zero Over-Allocation Guarantee",
            "Inventory",
            "Inventory reservations are blocked whenever available stock is less than requested quantity.",
            None,
            False,
        ),
        (
            "POL-SEC-06",
            "PII & Prompt Injection Guardrail",
            "Governance",
            "All incoming prompts and uploaded documents pass through PII redaction and prompt-injection defenses.",
            None,
            False,
        ),
    ]
    for pcode, pname, dept, pdesc, thresh, req_app in default_policies:
        if pcode not in existing_policies:
            db.add(
                CompanyPolicy(
                    organization_id=organization_id,
                    policy_code=pcode,
                    name=pname,
                    department=dept,
                    rule_description=pdesc,
                    threshold_amount=thresh,
                    requires_human_approval=req_app,
                    is_active=True,
                )
            )

    # Default Model Routing Policies
    existing_routing = {
        r.task_complexity for r in db.query(ModelRoutingPolicy).filter(ModelRoutingPolicy.organization_id == organization_id).all()
    }
    for comp, pname, model, max_tok, max_cost, sla in [
        ("simple", "Fast Extraction & Classification", "gpt-4o-mini", 1024, 0.01, 2500),
        ("medium", "Balanced Operational Execution", "gpt-4o-mini", 2048, 0.04, 6000),
        ("complex", "Deep Multi-Agent Reasoning & Planning", "gpt-4o", 4096, 0.15, 15000),
    ]:
        if comp not in existing_routing:
            db.add(
                ModelRoutingPolicy(
                    organization_id=organization_id,
                    name=pname,
                    task_complexity=comp,
                    preferred_provider="auto",
                    preferred_model=model,
                    max_tokens=max_tok,
                    max_cost_per_call_usd=max_cost,
                    latency_sla_ms=sla,
                    is_active=True,
                )
            )

    # Default Integration Connectors (explicitly marked local_simulator unless live credentials configured)
    existing_conns = {
        c.connector_key for c in db.query(IntegrationConnector).filter(IntegrationConnector.organization_id == organization_id).all()
    }
    default_connectors = [
        ("erp_bridge", "Enterprise ERP Connector (SAP / Odoo)", "erp", "local_simulator", "simulated_ready"),
        ("crm_sync", "External CRM Sync (Salesforce / HubSpot)", "crm", "local_simulator", "simulated_ready"),
        ("accounting_ledger", "Accounting Ledger (QuickBooks / Tally)", "accounting", "local_simulator", "simulated_ready"),
        ("smtp_email", "Email Notification Service (SMTP)", "email", "local_simulator", "simulated_ready"),
        ("calendar_sync", "Calendar Sync (Google / Outlook)", "calendar", "local_simulator", "simulated_ready"),
        ("logistics_maps", "Logistics Route & Distance Engine", "logistics_map", "local_simulator", "simulated_ready"),
        ("payment_gateway", "Payment Provider Gateway (Stripe / Razorpay)", "payment", "local_simulator", "simulated_ready"),
        ("servicenow_itsm", "ServiceNow ITSM & Jira Service Desk", "itsm", "local_simulator", "simulated_ready"),
        ("okta_iam", "Okta SSO & Enterprise IAM Vault", "iam", "local_simulator", "simulated_ready"),
        ("workday_hris", "Workday HRIS & Payroll Directory", "hris", "local_simulator", "simulated_ready"),
        ("zendesk_support", "Zendesk / Intercom Support Desk", "support", "local_simulator", "simulated_ready"),
        ("clm_vault", "Ironclad / Legal CLM Contract Vault", "clm", "local_simulator", "simulated_ready"),
        ("object_storage", "Document Object Storage (Local / S3)", "object_storage", "configured", "connected"),
        ("mcp_tool_server", "External MCP Tool Server Bridge", "mcp_server", "local_simulator", "simulated_ready"),
    ]
    for key, cname, cat, mode, status in default_connectors:
        if key not in existing_conns:
            db.add(
                IntegrationConnector(
                    organization_id=organization_id,
                    connector_key=key,
                    name=cname,
                    category=cat,
                    mode=mode,
                    status=status,
                    config_json={"note": "Explicit local simulator active; configure credentials to switch to live mode."},
                    last_test_message="Initialized in local development mode",
                )
            )

    db.flush()
    return role_objs
