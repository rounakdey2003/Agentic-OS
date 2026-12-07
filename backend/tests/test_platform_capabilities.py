import io
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.bootstrap import ensure_permissions_catalog  # noqa: E402
from app.core.database import Base, configure_database  # noqa: E402
from app.guardrails.bus import detect_and_redact_pii  # noqa: E402
from app.main import app as fastapi_app  # noqa: E402
import app.models  # noqa: F401, E402


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "test_platform_os.db"
    configure_database(f"sqlite:///{db_file}")
    from app.core import database as db_mod

    Base.metadata.create_all(bind=db_mod.engine)
    session = db_mod.SessionLocal()
    try:
        ensure_permissions_catalog(session)
    finally:
        session.close()

    with TestClient(fastapi_app) as c:
        yield c


def _setup_demo_admin(client: TestClient) -> dict[str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": "Agentic MTech Demo Corp",
            "headquarters": "Austin, TX",
            "currency": "USD",
            "full_name": "Admin Architect",
            "email": "architect@mtech.demo",
            "department": "Operations",
            "password": "StrongPassword123!",
        },
    )
    assert reg.status_code == 201, reg.text
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    seed = client.post("/api/v1/demo/seed", headers=headers)
    assert seed.status_code == 200, seed.text
    return headers


def test_definition_of_done_500_product_order_e2e(client: TestClient):
    headers = _setup_demo_admin(client)

    # Confirm Demo Mode is active
    demo_st = client.get("/api/v1/demo/status", headers=headers)
    assert demo_st.status_code == 200
    assert demo_st.json()["demo_mode"] is True

    # Submit the exact Definition-of-Done instruction (Section 28)
    cmd = client.post(
        "/api/v1/commands",
        headers=headers,
        json={
            "instruction": "Process the new customer order for 500 products and arrange delivery.",
            "auto_approve": False,
        },
    )
    assert cmd.status_code == 200, cmd.text
    data = cmd.json()
    wf_id = data["workflow"]["id"]
    assert data["workflow"]["status"] == "awaiting_approval"
    assert len(data["approvals"]) >= 1
    approval_id = data["approvals"][0]["id"]

    # Pending approval must block execution until authorized user approves
    wf_before = client.get(f"/api/v1/workflows/{wf_id}", headers=headers).json()
    assert wf_before["workflow"]["status"] == "awaiting_approval"

    # Approve and verify complete multi-agent execution & DB persistence
    dec = client.post(
        f"/api/v1/approvals/{approval_id}/decide",
        headers=headers,
        json={"decision": "approved", "notes": "Approved 500-product order dispatch"},
    )
    assert dec.status_code == 200, dec.text
    assert dec.json()["workflow_status"] == "completed"

    final_wf = client.get(f"/api/v1/workflows/{wf_id}", headers=headers).json()
    assert final_wf["workflow"]["status"] == "completed"
    assert len(final_wf["messages"]) >= 2
    assert len(final_wf["events"]) >= 5
    created = final_wf["workflow"]["final_report"]["created_records"]
    assert created["orders"] >= 1
    assert created["deliveries"] >= 1
    assert created["receipts"] >= 1

    # Verify inventory reserved 500 units cleanly
    inv = client.get("/api/v1/inventory/overview", headers=headers).json()["items"]
    assert any(i["reserved"] == 500 for i in inv)


def test_event_bus_deduplication_and_routing(client: TestClient):
    headers = _setup_demo_admin(client)

    ev1 = client.post(
        "/api/v1/events/ingest",
        headers=headers,
        json={
            "source": "new_order",
            "event_type": "order.created",
            "event_key": "ORD-DEDUP-9001",
            "payload": {"order_id": "ORD-9001", "units": 20},
        },
    )
    assert ev1.status_code == 200
    assert ev1.json()["deduplicated"] is False

    ev2 = client.post(
        "/api/v1/events/ingest",
        headers=headers,
        json={
            "source": "new_order",
            "event_type": "order.created",
            "event_key": "ORD-DEDUP-9001",
            "payload": {"order_id": "ORD-9001", "units": 20},
        },
    )
    assert ev2.status_code == 200
    assert ev2.json()["deduplicated"] is True


def test_visual_workflow_studio_validation_and_execution(client: TestClient):
    headers = _setup_demo_admin(client)

    # Cycle detection rejects cyclic graph
    bad = client.post(
        "/api/v1/workflow-definitions/validate",
        headers=headers,
        json={
            "name": "Cyclic Graph",
            "nodes": [{"id": "a", "data": {"nodeType": "Trigger"}}, {"id": "b", "data": {"nodeType": "End"}}],
            "edges": [{"id": "e1", "source": "a", "target": "b"}, {"id": "e2", "source": "b", "target": "a"}],
        },
    )
    assert bad.status_code == 200
    assert bad.json()["valid"] is False

    # Create valid executable workflow with Approval node
    created = client.post(
        "/api/v1/workflow-definitions",
        headers=headers,
        json={
            "name": "Low Stock Studio Pipeline",
            "category": "Procurement",
            "trigger_type": "manual",
            "nodes": [
                {"id": "n1", "data": {"label": "Start", "nodeType": "Trigger", "agent_code": "master_orchestrator"}},
                {"id": "n2", "data": {"label": "Scan Stock", "nodeType": "AI Agent", "agent_code": "inventory", "action": "detect_low_stock"}},
                {"id": "n3", "data": {"label": "Create PR", "nodeType": "Business Action", "agent_code": "procurement", "action": "create_purchase_request"}},
                {"id": "n4", "data": {"label": "Controller Signoff", "nodeType": "Approval", "agent_code": "compliance_policy", "threshold": 5000}},
                {"id": "n5", "data": {"label": "Done", "nodeType": "End", "agent_code": "reporting_analytics"}},
            ],
            "edges": [
                {"id": "e1", "source": "n1", "target": "n2"},
                {"id": "e2", "source": "n2", "target": "n3"},
                {"id": "e3", "source": "n3", "target": "n4"},
                {"id": "e4", "source": "n4", "target": "n5"},
            ],
        },
    )
    assert created.status_code == 200
    def_id = created.json()["id"]

    exec_res = client.post(f"/api/v1/workflow-definitions/{def_id}/execute", headers=headers, json={})
    assert exec_res.status_code == 200
    assert exec_res.json()["status"] == "awaiting_approval"
    app_id = exec_res.json()["awaiting_approval_id"]

    resumed = client.post(
        f"/api/v1/approvals/{app_id}/decide",
        headers=headers,
        json={"decision": "approved", "notes": "Approve studio pipeline"},
    )
    assert resumed.status_code == 200
    assert resumed.json()["workflow_status"] == "completed"


def test_executive_intelligence_pii_guardrail_and_receipt_ocr(client: TestClient):
    headers = _setup_demo_admin(client)

    # PII redaction check
    redacted, findings = detect_and_redact_pii("Customer SSN is 123-45-6789 and email test@example.com")
    assert "[REDACTED_US_SSN]" in redacted
    assert "[REDACTED_EMAIL_ADDRESS]" in redacted
    assert len(findings) >= 2

    # Executive Intelligence grounded questions & commands
    q1 = client.post("/api/v1/executive/query", headers=headers, json={"question": "Which deliveries are likely to be delayed?"})
    assert q1.status_code == 200
    assert len(q1.json()["evidence"]["delayed_deliveries"]) >= 1

    q2 = client.post("/api/v1/executive/query", headers=headers, json={"question": "Which vendors are consistently late?"})
    assert q2.status_code == 200
    assert len(q2.json()["evidence"]["underperforming_vendors"]) >= 1

    q3 = client.post(
        "/api/v1/executive/query",
        headers=headers,
        json={"question": "Create a purchase requisition for products below their reorder threshold."},
    )
    assert q3.status_code == 200
    assert len(q3.json()["executed_actions"]) >= 1

    # Receipt OCR upload + approval-gated vendor payment
    receipt_txt = b"Apex Freight Carrier\nInvoice: INV-9942\nDate: 2026-12-01\nLinehaul Fee 1450.00\nTotal 1450.00"
    rcp = client.post(
        "/api/v1/finance/receipts/upload",
        headers=headers,
        files={"file": ("carrier_receipt.txt", io.BytesIO(receipt_txt), "text/plain")},
    )
    assert rcp.status_code == 200
    assert rcp.json()["extracted"]["total_amount"] == 1450.0

    pay_gate = client.post(
        "/api/v1/finance/vendor-payments/request",
        headers=headers,
        json={"supplier_name": "Apex Freight Carrier", "amount": 1450.0, "invoice_number": "INV-9942"},
    )
    assert pay_gate.status_code == 200
    assert pay_gate.json()["status"] == "pending_approval"


def test_knowledge_upload_integrations_and_evaluations(client: TestClient):
    headers = _setup_demo_admin(client)

    # Knowledge CSV upload & department-scoped search
    csv_doc = b"policy,department,rule\nFIN-09,Finance,All vendor wires require dual approval"
    up = client.post(
        "/api/v1/knowledge/upload",
        headers=headers,
        data={"title": "Finance Wire Matrix", "category": "Policy", "department": "Finance", "source": "CFO Handbook", "access_roles": "Admin,Finance Controller"},
        files={"file": ("wire_matrix.csv", io.BytesIO(csv_doc), "text/csv")},
    )
    assert up.status_code == 200
    assert up.json()["chunks_indexed"] >= 1

    # Integrations route simulator & MCP manifest
    integ = client.get("/api/v1/integrations", headers=headers)
    assert integ.status_code == 200
    assert len(integ.json()["connectors"]) >= 9
    assert len(integ.json()["mcp_manifest"]["tools"]) >= 10

    tested = client.post("/api/v1/integrations/accounting_ledger/test", headers=headers)
    assert tested.status_code == 200
    assert tested.json()["connector_key"] == "accounting_ledger"
    assert tested.json()["invocation_count"] >= 1

    sim = client.post(
        "/api/v1/integrations/logistics/simulate-route",
        headers=headers,
        json={"origin": "Austin Hub", "destination": "North Dock", "units": 50},
    )
    assert sim.status_code == 200
    assert sim.json()["mode"] == "local_simulator"

    # Experimental Evaluation 5-architecture benchmark
    ev = client.post(
        "/api/v1/evaluations/run",
        headers=headers,
        json={"name": "MTech Test Eval", "partition": "test"},
    )
    assert ev.status_code == 200, ev.text
    metrics = ev.json()["summary_metrics"]
    assert set(metrics.keys()) == {
        "legacy_rule_based",
        "single_agent_react",
        "flat_multi_agent",
        "static_dag_llm",
        "proposed_agentic_os",
    }
    assert metrics["proposed_agentic_os"]["policy_violation_rate_pct"] == 0.0
    assert metrics["proposed_agentic_os"]["guardrail_f1"] == 1.0

    # Export CSV & Prometheus metrics
    run_id = ev.json()["run_id"]
    csv_exp = client.get(f"/api/v1/evaluations/runs/{run_id}/export.csv", headers=headers)
    assert csv_exp.status_code == 200
    assert "proposed_agentic_os" in csv_exp.text

    prom = client.get("/metrics")
    assert prom.status_code == 200
    assert "agentic_os_workflows_total" in prom.text

    # Danger Zone reset after full Demo Mode seed (verifies FK-safe deletion of all new tables)
    rst = client.post(
        "/api/v1/settings/reset-workspace",
        headers=headers,
        json={"password": "StrongPassword123!", "include_accounts": True},
    )
    assert rst.status_code == 200, rst.text


def test_mtech_w1_w6_portfolios_guardrails_and_roi_benchmark(client: TestClient):
    import uuid
    from app.core.model_router import score_step_complexity
    from app.guardrails.bus import policy_guardrail_bus
    from app.core.database import SessionLocal

    # 1. Verify Confidence-Gated Complexity Scoring & Tier Selection Threshold (0.65)
    c_low = score_step_complexity("Fetch inventory SKU count", requires_tools=False, context_chars=40, agent_tier="simple")
    c_high = score_step_complexity("Analyze legal contract liability clauses and replan", requires_tools=True, context_chars=3000, agent_tier="complex")
    assert c_low < 0.65
    assert c_high >= 0.65

    # 2. Register clean org to verify W2 ITSM, W4 Onboarding, W5 Refund, W6 CLM & Stratified Eval
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": "MTech Thesis Corp",
            "industry": "Cross-Departmental Enterprise",
            "full_name": "Rounak Admin",
            "email": f"mtech-{uuid.uuid4().hex[:6]}@agenticos-demo.com",
            "password": "StrongPassword123!",
        },
    )
    assert reg.status_code == 201, reg.text
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    org_id = client.get("/api/v1/auth/me", headers=headers).json()["organization_id"]

    # 3. Verify PolicyGuardrailBus composite risk formula + SHA-256 cryptographic trace
    with SessionLocal() as db:
        g_allow = policy_guardrail_bus.evaluate(
            db, org_id, "agent", "itsm", "update_record",
            actor_permissions=["workflow:manage"], required_permission="workflow:manage",
            payload_text="Restart cache service", agent_confidence=0.95, semantic_risk=0.05,
        )
        assert g_allow.decision_label == "ALLOW_AUTONOMOUS"
        assert g_allow.risk_score < 0.55
        assert len(g_allow.input_payload_hash) == 64

        g_hitl = policy_guardrail_bus.evaluate(
            db, org_id, "agent", "legal_clm", "update_record",
            actor_permissions=["workflow:manage"], required_permission="workflow:manage",
            payload_text="Ambiguous indemnity addendum", agent_confidence=0.40, semantic_risk=0.70,
        )
        # 0.45*(1-0.40) + 0.55*0.70 = 0.27 + 0.385 = 0.655 >= 0.55 (tau_gate)
        assert g_hitl.decision_label == "INTERRUPT_HITL"
        assert g_hitl.requires_approval is True
        assert g_hitl.risk_score >= 0.55

    # 4. W2 ITSM: autonomous Tier-2 remediation vs Privileged IAM HITL Escalation
    inc_low = client.post(
        "/api/v1/itsm/incidents",
        headers=headers,
        json={"title": "SSO Session Timeout", "description": "Refresh SSO cache on Okta connector", "severity": "P3", "affected_system": "Okta SSO"},
    )
    assert inc_low.status_code == 200, inc_low.text
    assert inc_low.json()["status"] == "remediated"

    inc_priv = client.post(
        "/api/v1/itsm/incidents",
        headers=headers,
        json={"title": "Grant Root IAM Admin Role on Production DB", "description": "Emergency privilege elevation", "severity": "P1", "affected_system": "AWS IAM"},
    )
    assert inc_priv.status_code == 200, inc_priv.text
    assert inc_priv.json()["status"] == "escalated_hitl"

    # 5. W6 Contract CLM: high-value + uncapped liability flags & gates
    clm = client.post(
        "/api/v1/clm/contracts",
        headers=headers,
        json={
            "title": "Enterprise Warehouse Robotics MSA",
            "counterparty": "Kinetix Corp",
            "contract_value": 42000.0,
            "clause_text": "Includes unlimited liability waiver and auto-renew 90-day clause.",
        },
    )
    assert clm.status_code == 200, clm.text
    assert clm.json()["compliance_status"] == "hitl_required"
    assert len(clm.json()["flagged_clauses"]) >= 2

    # 6. W4 HR Onboarding + W5 Support Refund Gate
    ob = client.post(
        "/api/v1/workforce/onboardings",
        headers=headers,
        json={"employee_name": "Jordan Blake", "email": "jordan.blake@agenticos-demo.com", "department": "ITSM", "role_title": "SRE", "privileged_iam": True},
    )
    assert ob.status_code == 200, ob.text
    assert ob.json()["status"] == "awaiting_approval"

    ref = client.post(
        "/api/v1/crm/refunds/request",
        headers=headers,
        json={"customer_email": "vip@client.com", "amount": 2500.0, "reason": "Cold-chain SLA breach"},
    )
    assert ref.status_code == 200, ref.text
    assert ref.json()["status"] == "pending_approval"

    # 7. Executive Intelligence Q&A across W2 ITSM & W6 Legal CLM
    exec_itsm = client.post("/api/v1/executive/query", headers=headers, json={"question": "Show open ITSM incidents and IAM security risks"})
    assert exec_itsm.status_code == 200
    assert "itsm_incidents" in exec_itsm.json()["evidence"]

    # 8. Stratified W1-W6 Benchmark (standard_240 cohort) with Confusion Matrix, AUC-ROC, W1-W6 breakdown & ROI
    ev = client.post(
        "/api/v1/evaluations/run",
        headers=headers,
        json={"name": "W1-W6 Stratified Eval", "partition": "all", "scale": "standard_240"},
    )
    assert ev.status_code == 200, ev.text
    body = ev.json()
    assert body["total_cases"] == 240
    prop = body["summary_metrics"]["proposed_agentic_os"]
    assert prop["confusion_matrix"]["tp"] > 0
    assert prop["confusion_matrix"]["tn"] > 0
    assert prop["auc_roc"] >= 0.90
    dept_codes = {d["code"] for d in body["department_breakdown"]}
    assert dept_codes == {"W1", "W2", "W3", "W4", "W5", "W6"}
    assert body["roi_economics"]["projected_monthly_10k"]["net_savings_usd"] > 0

    # Clean workspace reset including accounts
    rst = client.post(
        "/api/v1/settings/reset-workspace",
        headers=headers,
        json={"password": "StrongPassword123!", "include_accounts": True},
    )
    assert rst.status_code == 200, rst.text

    assert rst.json()["reset"] is True
    assert rst.json()["include_accounts"] is True


def test_guest_login_creates_isolated_preseeded_workspace(client: TestClient):
    res = client.post("/api/v1/auth/guest")
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["access_token"]
    assert data["user"]["email"] == "guest@agenticos.demo"
    assert "Admin" in data["user"]["roles"]

    headers = {"Authorization": f"Bearer {data['access_token']}"}
    inv = client.get("/api/v1/inventory/overview", headers=headers)
    assert inv.status_code == 200
    assert len(inv.json()["warehouses"]) >= 2

    itsm = client.get("/api/v1/itsm/incidents", headers=headers)
    assert itsm.status_code == 200
    assert len(itsm.json()["items"]) >= 3

    ex = client.get("/api/v1/commands/examples", headers=headers)
    assert ex.status_code == 200
    scenarios = ex.json()["scenarios"]
    assert len(scenarios) >= 8
    assert {"W1", "W2", "W3", "W4", "W6"}.issubset({s.get("portfolio") for s in scenarios})

    # Calling guest login again is idempotent and returns the same workspace
    res2 = client.post("/api/v1/auth/guest")
    assert res2.status_code == 200
    assert res2.json()["user"]["organization_id"] == data["user"]["organization_id"]


