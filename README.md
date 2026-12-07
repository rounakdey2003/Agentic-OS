# Enterprise Agentic AI Operating System (Agentic OS)
## Intelligent Business Process Automation Platform — Architecture & First-Time User Manual

> **"One instruction. Multiple collaborating agents. One governed enterprise operation."**

 **Enterprise Agentic AI Operating System (Agentic OS)** built with **Next.js App Router (React, TypeScript, Tailwind CSS, shadcn/ui, React Flow, Recharts, TanStack Table)**, **FastAPI + SQLAlchemy + Alembic**, **PostgreSQL (+ pgvector) / SQLite**, **Qdrant Vector Search (with local vector fallback)**, **Redis + Celery**, and **LangGraph**.

---

## Table of Contents

1. [Quick Start & Demo Credentials](#1-quick-start--demo-credentials)
2. [Understanding the Application Layout (Top Bar & Sidebar)](#2-understanding-the-application-layout-top-bar--sidebar)
3. [Step-by-Step First-Time User Guide](#3-step-by-step-first-time-user-guide)
4. [Complete Module, Button & Area Reference](#4-complete-module-button--area-reference)
5. [End-to-End Walkthrough Examples](#5-end-to-end-walkthrough-examples)
6. [Core Kernel Subsystems & Policies](#6-core-kernel-subsystems--policies)
7. [Automated Tests & Production Build](#7-automated-tests--production-build)

---

## 1. Quick Start & Demo Credentials

### Option A: Local Development (Recommended for First-Time Use)

**1. Start the Backend (FastAPI + LangGraph):**
```bash
cd backend
PYTHONPATH=.:.venv/lib/python3.14/site-packages python3 -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
- API Docs (Swagger UI): `http://127.0.0.1:8000/docs`
- Health Check: `http://127.0.0.1:8000/api/health`
- Prometheus Telemetry: `http://127.0.0.1:8000/metrics`

**2. Start the Frontend (Next.js App Router — now unified at repository root):**
```bash
npm run dev
```
- Web Application: `http://localhost:3000` (local API calls proxy seamlessly to `http://127.0.0.1:8000` via `next.config.ts`)

### Option B: Deploy to Vercel via GitHub (Single Unified Project)
The repository is structured as **one unified Vercel + GitHub project**:
- [`api/index.py`](api/index.py) wraps the FastAPI kernel (`backend/app/main.py`) as a Vercel Python Serverless Function.
- [`vercel.json`](vercel.json) routes `/api/*`, `/metrics`, `/docs`, and `/openapi.json` to `/api/index.py`, while Next.js App Router serves all frontend routes on the same domain.
- [`requirements.txt`](requirements.txt) and [`package.json`](package.json) sit at the repository root so Vercel deploys both frontend and backend together with **no root-directory split**.

**Vercel Setup Checklist:**
1. Push the repository to GitHub (e.g. `Agentic-OS`) and import it in Vercel (**Framework Preset: Next.js**, **Root Directory: `.`**).
2. Add **Environment Variables** in Vercel Project Settings:
   - `DATABASE_URL` *(Recommended: Neon or Supabase PostgreSQL `postgresql://...` — SQLite falls back to ephemeral `/tmp/agentic_os.db` on Vercel serverless)*
   - `JWT_SECRET_KEY` *(strong random secret)*
   - `OPENROUTER_API_KEY` or `OPENAI_API_KEY` *(optional — falls back cleanly to `development_deterministic_adapter` if unset)*
   - `LLM_PROVIDER` (`openrouter` or `openai`)
3. Click **Deploy**. Both frontend UI (`https://<your-app>.vercel.app`) and FastAPI API (`https://<your-app>.vercel.app/api/health`) run on the same origin.

**3. Optional CLI Demo Seed (Pre-populates an Enterprise Demo Org):**
```bash
cd backend
PYTHONPATH=.:.venv/lib/python3.14/site-packages python3 scripts/seed_demo.py
```

Demo accounts created by `seed_demo.py` (password for all: `AgenticOS@2026`):

| Role | Email | Capabilities |
| :--- | :--- | :--- |
| **Admin** | `admin@agenticos.demo` | Full access across orchestration, governance, RBAC, Integrations, and Danger Zone reset |
| **Operations Manager** | `ops@agenticos.demo` | Execute commands, manage workflows/logistics/inventory/fleet/workforce/ITSM/CLM, approve requests, run evaluations |
| **Finance Controller** | `finance@agenticos.demo` | Manage finance, receipts, procurement, vendor payouts, and financial approvals |
| **Viewer** | `viewer@agenticos.demo` | Read-only visibility across dashboards, modules, audit logs, and benchmarks |

### Option B: Docker Compose (Full Stack)
```bash
docker compose up --build
```

---

## 2. Understanding the Application Layout (Top Bar & Sidebar)

Once signed in, every workspace page shares a persistent chrome built in [`AppShell`](frontend/components/app-shell.tsx):

### Top Navigation Bar
| Element | Location | What It Does & Affects |
| :--- | :--- | :--- |
| **Page Title & `DEMO MODE` Pill** | Top-left | Shows your active module; `DEMO MODE` appears whenever synthetic sample data has been seeded into the organization. |
| **Global Search** | Top-center (`Global search (workflows, SKUs, clients)...`) | Press **Enter** to search across workflows, inventory SKUs, and customers; clicking a result jumps straight to that record. |
| **Organization Badge** | Top-right | Displays your active tenant organization name (multi-tenant data isolation boundary). |
| **System Health Indicator** | Green/Red dot + `X Active` | Shows live DB + LLM health (hover tooltip shows DB dialect and execution mode) and live active workflow count; clicking opens `/audit`. |
| **`AI OS` Button** | Top-right | Quick jump back to **Command Center** (`/`). |
| **`+ Quick` Menu** | Blue button, top-right | Opens shortcut menu: **Submit AI Command**, **Build Visual Workflow** (`/workflows/studio`), **Upload Receipt (OCR)** (`/finance`), **Upload Knowledge Doc** (`/knowledge`), and **Enable Demo Mode & Seed**. |
| **Notification Center (Bell)** | Top-right | Displays badge count of unread notifications (workflow completions, HITL approvals, alerts) from the Event Bus. |
| **Theme Toggle (Sun / Moon)** | Top-right | Switches UI between Light Mode and Dark Mode cleanly across tables, inputs, and charts. |
| **User Profile & Sign Out** | Far top-right | Shows your full name, active role, and signs out (clears JWT session). |

### Persistent Left Sidebar
Contains **17 primary modules** plus **3 bottom research/hub shortcuts**:
- **Bottom Quick Grid**:
  - **`Exec View`** (`/dashboard`) — 15 KPI cards + 7 live database charts + recent business events.
  - **`W1–W6 Hub`** (`/portfolios`) — Cross-departmental Operations Hub covering W2 ITSM Incidents, W4 HR Onboarding, W5 Support Refunds, and W6 Contract CLM.
  - **`Benchmarks`** (`/evaluations`) — 5-Architecture Experimental Evaluation, Confusion Matrix, W1–W6 breakdown & Financial ROI Economics Lab.

---

## 3. Step-by-Step First-Time User Guide

Follow these **6 steps** in order when opening **Agentic OS** for the first time:

### Step 1 — Register Your Organization or Sign In
1. Visit `http://localhost:3000`. Unauthenticated sessions redirect to `/login`.
2. Click **Register** (`/register`) to create a clean enterprise organization (no dummy records are ever injected automatically on registration) **OR** sign in with `admin@agenticos.demo` / `AgenticOS@2026` if you seeded demo data.
3. Creating an organization automatically bootstraps **RBAC Roles**, **Departments** (Operations, Logistics, Inventory, Transport, Procurement, Finance, Workforce, CRM, ITSM, Compliance & Legal, Governance), **15 Specialized AI Agents**, **Default Policies (`POL-FIN-01` through `POL-SEC-06`)**, and **Integration Connectors**.

### Step 2 — Populate Real Business Data (or Activate Demo Mode)
Agentic OS refuses to hallucinate fake resources. To execute multi-department workflows, load data using **one of three ways**:
- **Option 1 (1-Click Quick Demo Mode):** Click **`+ Quick` → `Enable Demo Mode & Seed`** in the top navbar (or **`Inject Reference Data`** pill on the Command Center) to seed Warehouses, SKUs, Customers, Vehicles, Drivers, Staff, Suppliers, Budgets, Leads, Support Tickets, ITSM Incidents, Onboarding cohorts, Legal Contracts, and 7 visual workflows.
- **Option 2 (Your Own Real CSV Data):** Go to **Settings** (`/settings`), select a Data Type (`Warehouses`, `Products & Inventory`, `Customers`, `Vehicles`, `Drivers`, `Employees`, `Suppliers`), click **`Download Sample CSV`** to inspect the header schema, attach your `.csv`, and click **`Upload & Import CSV`**.
- **Option 3 (Manual Module Forms):** Create items directly on `/inventory`, `/customers`, `/fleet`, `/workforce`, `/procurement`, or `/portfolios`.

### Step 3 — Verify LLM & Storage Connectivity
1. Navigate to **Settings** (`/settings`).
2. Under **LLM Provider Abstraction**, click **`Test Live LLM Connection`**:
   - If your `OPENAI_API_KEY` / OpenRouter key is active in `backend/.env`, `execution_mode` reports `live_llm`.
   - If offline or without a key, Agentic OS cleanly runs in `development_deterministic_adapter` mode with zero crashes.
3. Under **Organization Profile**, click **`Test MongoDB Atlas Connection`** if MongoDB mirroring is configured.

### Step 4 — Execute Your First Autonomous Multi-Agent Command
1. Go to **Command Center** (`/`).
2. Click one of the **Pre-defined scenarios** (e.g., **`Full Multi-Department Dispatch`**) or type an instruction such as:
   > *"Tomorrow, deliver 25 products from our warehouse to 5 clients. Assign suitable vehicles and drivers, allocate employees, organize delivery schedules, calculate transportation expenses, generate receipts, and notify every client."*
3. Click **`Plan & Orchestrate`** (or press **`Ctrl + Enter` / `Cmd + Enter`**).
4. Explore the 4 live output tabs that appear:
   - **`AI Understanding`**: Shows detected intent, engaged departments, validated constraints (e.g. workload cap ≤ 85%), and units/clients parsed.
   - **`Execution Plan (N)`**: Step-by-step DAG tasks showing which specialized agent owns each step, dependencies, live status, and timings.
   - **`Live DAG Visualizer`**: Interactive React Flow graph showing parent-child task dependencies and execution status colors.
   - **`Final Report`**: Verified database counts created (Orders, Deliveries, Vehicles, Employees, Schedules, Receipts) with **`Download PDF`** to export a receipt/execution PDF.
5. **If a Policy Gate Triggers (`awaiting_approval`):** An amber governance card appears right above the progress bar showing Risk Level, Financial Impact, and Policy Rules (`POL-FIN-01`, `OPS-DISPATCH-SCALE`, etc.). Click **`Approve & Execute Workflow`**, **`Request Changes`**, or **`Reject`**.
6. **Undo/Rollback Anytime:** Click **`Terminate & Clear Process`** to execute a compensating rollback that deletes every order, delivery, inventory reservation, fleet/staff assignment, schedule, expense, and receipt created by that workflow run.

### Step 5 — Query Executive Intelligence AI & Knowledge RAG
1. On **Command Center** (`/`), click any **Executive Queries** chip (e.g., **`Why are operational costs increasing?`**, **`Which deliveries are likely to be delayed?`**, or type *"Show open ITSM incidents and flagged contracts"*) and click **`Ask Executive AI`**.
2. Unlike a generic chatbot, the **Executive Intelligence Agent** queries real SQL tables before answering and displays structured **Findings**, **Recommendations**, and **Evidence JSON**.
3. Go to **Knowledge Center** (`/knowledge`), upload PDFs/DOCX/CSV/TXT SOPs via **`Extract, Redact PII & Index`**, and test retrieval with **`Search RAG`** (automatically redacts SSN/credit cards/phones before indexing and isolates search by your RBAC roles).

### Step 6 — Govern, Build Custom DAGs & Run Benchmarks
1. Visit **Approval Center** (`/approvals`) to process pending HITL gates across Finance, Logistics, ITSM, Onboarding, CRM Refunds, and Legal CLM.
2. Visit **W1–W6 Hub** (`/portfolios`) to triage ITSM incidents, inspect vendor contract clauses under `SOP-CLM-v2.4`, onboard staff, or submit customer refunds.
3. Visit **Audit & Security** (`/audit`) to inspect cryptographic SHA-256 payload hashes, `PolicyDecisionLog` risk scores, `ModelUsageRecord` SLM/LLM costs, and immutable `AuditLog` events.
4. Visit **Evaluations** (`/evaluations`) via **`Benchmarks`**, pick a scale (`Thesis Scale (2,400 workflows)` or `Full Corpus (12,000 workflows)`), click **`Run 5-Architecture Eval`**, and inspect the **Guardrail Confusion Matrix**, **AUC-ROC**, **W1–W6 Portfolio Breakdown**, and **Enterprise ROI Economics**, then click **`Export CSV`**.

---

## 4. Complete Module, Button & Area Reference

### 1. Command Center (`/`)
- **Command Prompt Textarea + Scenarios**: Converts natural language into a validated DAG executed by specialized worker agents (`Plan & Orchestrate`), or diagnoses live data (`Ask Executive AI`).
- **Active Data Readiness Bar**: Shows live warehouse/SKU/client/vehicle/staff counts; **`Import CSV`** links to `/settings` and **`Inject Reference Data`** seeds missing baseline entities.
- **Process Controls**: **`Workflow Detail`** (`/workflows/[id]`), **`Cancel & Compensate`** (Saga rollback on running workflows), and **`Terminate & Clear Process`** (purges all DB side-effects created by the selected workflow).
- **Command History (Right Panel)**: Select past runs to inspect their graphs/reports, delete individual items, or **`Clear`** history.

### 2. AI Agent Studio (`/agents`, `/agents/[id]`)
- **Agent Directory Cards**: Inspect all specialized agents, department scope, model routing tier (`simple`/`medium`/`complex`), allowed tools, and success/error metrics.
- **Register / Edit Agent**: Click **`Register Agent`** to create a custom worker agent, or **`Edit Config`** on any card and click **`Save Agent Configuration`** to tune system instructions, model, and routing tier (`agents:manage`).

### 3. Orchestration Center (`/orchestration`)
- **`Multi-Agent Collaboration` Tab**: Live inter-agent A2A structured message feed (`AgentMessage`) and active coordinator status.
- **`Event & Trigger Bus` Tab**: Submit custom enterprise webhooks/events via **`Emit Event`** (supports idempotent `event_key` deduplication and auto-routing to workflows), and retry failed events via **`Retry`**.
- **`3-Layer Memory Subsystem` Tab**: Inspect Working Memory (LangGraph state checkpoints), Episodic Memory (past workflow lessons), and Semantic Memory (indexed knowledge chunks) + **`Manage Knowledge Documents`**.
- **`Open Studio Builder`**: Shortcut to `/workflows/studio`.

### 4. Workflow Automation (`/workflows/studio`, `/workflows`, `/workflows/[id]`, `/workflows/visualizer`)
- **Interactive React Flow Builder (`/workflows/studio`)**:
  - **Node Palette Buttons**: Click any of the 10 node types (`Trigger`, `Condition`, `AI Agent`, `Approval`, `Delay`, `Webhook`, `Notification`, `Data Transformation`, `Loop`, `End`) to place nodes on the canvas, drag edges between handles, and edit labels/thresholds in the right inspector.
  - **`Validate`**: Checks structural DAG validity (cycles, unreachable nodes, triggers).
  - **`Save`**: Persists the workflow definition (`WorkflowDefinition`) to PostgreSQL/SQLite.
  - **`Execute`**: Runs the custom DAG live node-by-node via `studio_executor.py`, creating real approvals, notifications, and DB tasks.

### 5. W1–W6 Cross-Departmental Hub (`/portfolios`)
Accessible via **`W1–W6 Hub`** in the bottom-left sidebar:
- **W2: ITSM Incidents Tab**: Fill Title, Severity (`P1`–`P3`), Affected System, and click **`Triage via ITSM Agent`**. Tier-2 issues (e.g., SSO cache refresh) auto-remediate via deterministic runbook (`status: remediated`); privileged root/admin IAM elevation requests exceed $\tau_{gate} = 0.55$ and escalate to Approval Center (`status: escalated_hitl`).
- **W6: Contract CLM Tab**: Enter contract title, counterparty, USD value, and clause text, then click **`Run Legal CLM Agent`**. Evaluates against `SOP-CLM-v2.4`, extracts clauses (*Unlimited liability exposure*, *Restrictive auto-renewal lock-in*, *Missing GDPR/SOC2 Data Processing Addendum*), and gates high-risk contracts in Approval Center.
- **W4: HR Onboarding Tab**: Provision new hires across Okta IAM, Equipment, and Payroll via **`Provision Onboarding`**; checking *Request Privileged IAM Admin Scope* pauses IAM provisioning for IT/Security approval.
- **W5: Refund Gate Tab**: **`Submit to Refund Guardrail Gate`** routes refund claims through `PolicyGuardrailBus` (`issue_refund`) and creates an approval item + audit hash.

### 6. Procurement Management (`/procurement`)
- **`Purchase Requests` Tab**: View pending/converted PRs triggered by low stock or agents; click **`Convert to PO`** to generate a Purchase Order.
- **`Purchase Orders` Tab**: Track open/overdue POs, ETA, and dollar totals.
- **`Suppliers` Tab**: Add vendors (**`Save Supplier`**) and review AI reliability/lead-time rankings.

### 7. Inventory Management (`/inventory`, `/inventory/[id]`)
- **Add Warehouse / Add Product**: Create warehouses (**`Save Warehouse`**) and SKUs with unit price & reorder thresholds (**`Save Product`**).
- **Valuation & 7-Day Forecast Table**: Live stock valuation, reserved units, estimated days of supply, and automated `Reorder Recommended` alerts.

### 8. Logistics & Transport (`/logistics`, `/fleet`, `/logistics/[id]`, `/fleet/[id]`)
- **Logistics (`/logistics`)**: **`Deliveries`** & **`Shipments`** tabs, plus **`Create Delivery`** form to schedule route zones and track SLA status.
- **Fleet (`/fleet`)**: Manage Vehicles, Drivers, Maintenance schedules, and Fuel Expenses.

### 9. Finance & Receipts (`/finance`, `/finance/receipts/[id]`)
- **Receipt OCR Upload**: Attach `.txt`/`.pdf`/`.png`/`.jpg` receipt/invoice and click **`Extract & Record`** to parse totals/vendors via `document_parser.py` and redact PII.
- **Approval-Gated Vendor Payout**: Fill supplier, invoice, amount, and reason, then click **`Request Approval`** to create a guarded workflow + pending item in Approval Center.
- **4 Tabs (`Receipts`, `Expenses`, `Invoices`, `Department Budgets`)**: View ledger records and download official **Receipt PDFs** (`Download PDF`).

### 10. Workforce Management (`/workforce`, `/workforce/[id]`)
- **Add Employee (`Save Employee`)**: Register staff with skills and department.
- **Tabs (`Employee Directory`, `Operational Tasks`, `Leave Records`)**: Monitor real-time employee workload percentages (enforced against `POL-WKF-03` 85% fair cap), assign operational tasks, and log leave requests.

### 11. Client & CRM (`/customers`, `/customers/[id]`)
- **Add Customer (`Save Customer`)** and **Add Lead (`Save Lead`)**.
- **Tabs (`Customers`, `Sales Pipeline`, `Support Tickets`)**: Track client balances/zones, CRM deal stages, and triaged support tickets with sentiment priority.

### 12. Schedule Management (`/scheduling`)
- Switch between **`Day View`**, **`Week View`**, and **`Month View`**, create scheduled shifts/dispatch slots (**`Save Schedule`**), and inspect automated resource time-conflict detection across staff and vehicles.

### 13. Knowledge Center (`/knowledge`)
- **Semantic Search (`Search RAG`)**: Queries Qdrant / local vector fallback filtered strictly by your department and RBAC role (`access_roles`).
- **Upload File (`Extract, Redact PII & Index`)**: Parses PDF, DOCX, TXT, CSV, or XLSX files, blocks prompt-injection payloads, redacts PII, chunks text, and indexes embeddings.
- **Paste Text (`Index Document`)** & **Active Policies Table**: Inspect all enforced governance rules (`POL-FIN-01` .. `POL-SEC-06`).

### 14. Analytics, Executive Dashboard & Evaluations (`/reports`, `/dashboard`, `/evaluations`)
- **Reports (`/reports`)**: Departmental performance, cost breakdown, and buttons to launch **`Executive KPI View`** (`/dashboard`) or **`Experimental Eval`** (`/evaluations`).
- **Executive KPI View (`/dashboard`)**: Live metrics (Revenue, Expenses, Active Orders, Inventory Value, Deliveries, Fleet Utilization, Available Staff, Active Agents, Pending Approvals, Workflow Success Rate) + Revenue vs Expenses, Agent Activity, Inventory Status, and Logistics charts.
- **Evaluations Lab (`/evaluations`)**:
  - Choose dataset scale (`core` 21, `standard_240` 240, `test_2400` 2,400, `full_12000` 12,000 workflows) and split (`all`, `train`, `validation`, `test`).
  - Click **`Run 5-Architecture Eval`** to benchmark `legacy_rule_based`, `single_agent_react`, `flat_multi_agent`, `static_dag_llm`, and `proposed_agentic_os`.
  - Inspect the **5-Architecture Bar Chart**, **Guardrail Confusion Matrix (`TP/FP/FN/TN`)**, **Accuracy / Precision / Recall / Specificity / AUC-ROC**, **W1–W6 Departmental Breakdown**, and **Enterprise ROI & Labor Economics** (`Measured Cohort`, `10,000/mo`, `120,000/yr`), or export results via **`Export CSV`**.

### 15. Approval Center (`/approvals`)
- Displays every paused workflow awaiting human sign-off (`financial_impact`, `risk_level`, `policy_requirements`, `relevant_data`).
- **`Approve`** resumes and completes downstream execution; **`Request Changes`** loops back for adjustment; **`Reject`** blocks and safely compensates partial state.

### 16. Audit & Security (`/audit`)
- **`Policy Guardrail Decisions` Tab**: Shows `ALLOW_AUTONOMOUS`, `INTERRUPT_HITL`, `BLOCK`, numeric risk score $R(a_t)$, PII redactions, and injection blocks.
- **`Immutable Audit Trail` Tab**: Append-only event log with SHA-256 `input_payload_hash`.
- **`Model Routing & Cost Logs` Tab**: Per-task `SLM_FAST` vs `FRONTIER_REASONER` selection reason, tokens, latency (ms), and USD cost.
- **`Agent Executions` Tab**: Input/output JSON summaries and tools invoked per agent step.

### 17. Integrations (`/integrations`)
- Configure connectors (`erp_bridge`, `crm_sync`, `accounting_ledger`, `smtp_email`, `calendar_sync`, `logistics_maps`, `payment_gateway`, `servicenow_itsm`, `okta_iam`, `workday_hris`, `zendesk_support`, `clm_vault`, `object_storage`, `mcp_tool_server`). All external SaaS integrations run transparently in **`local_simulator`** mode until live endpoints/credentials are saved, and each has a **`Test`** button + **`Simulate Route`** calculator.

### 18. Settings (`/settings`, `/settings/users`)
- **`User & RBAC Permission Management` (`/settings/users`)**: Create users, assign roles (`Admin`, `Operations Manager`, `Finance Controller`, `Viewer`), and inspect permission matrices.
- **Bulk CSV Data Onboarding & Sample Templates**: Upload organization data cleanly.
- **LLM & MongoDB Diagnostics**: Verify live provider mode (`live_llm` vs `development_deterministic_adapter`).
- **Danger Zone (`Delete Entire Data & Start Fresh`)**: Password-verified reset wiping all operational, financial, workflow, ITSM, onboarding, and CLM data cleanly. Check *Also delete my organization and all user accounts* for a full factory reset back to `/register`.

---

## 5. End-to-End Walkthrough Examples

### Example 1 — High-Volume Fulfillment Requiring Human Approval + Rollback
1. Enable Demo Mode via **`+ Quick` → `Enable Demo Mode & Seed`**.
2. On **Command Center** (`/`), click **`High-Volume Fleet Replan`** (requests 500+ units or large dispatch wave).
3. Click **`Plan & Orchestrate`**.
4. **What happens:**
   - Master Orchestrator decomposes the DAG across `inventory`, `logistics`, `transport_fleet`, `workforce`, `scheduling`, `finance_receipt`, `crm`, and `compliance_policy`.
   - When total units $\ge 50$ (`OPS-DISPATCH-SCALE`) or estimated spend $> \$25,000$ (`POL-FIN-01`), **`PolicyGuardrailBus`** returns `INTERRUPT_HITL` and pauses the workflow (`awaiting_approval`).
5. Click **`Approve & Execute Workflow`** right on Command Center (or in `/approvals`).
6. **Effect:** Inventory reserves stock (`InventoryMovement`), vehicles/drivers/staff are assigned within the 85% workload cap, delivery schedules and receipts are generated, notifications are emitted, and `/dashboard` KPIs update immediately from the DB.
7. *(Optional)* Click **`Terminate & Clear Process`** to verify Saga compensation: every record created by that workflow is cleanly rolled back and stock is restored.

### Example 2 — W2 ITSM Automated Triage vs. Privileged IAM Gate
1. Open **`W1–W6 Hub`** (`/portfolios`) on the **`W2: ITSM Incidents`** tab.
2. **Low-Risk Scenario:** Enter Title `Refresh Okta SSO token cache for Austin Depot`, Severity `P3`, System `Okta SSO`, and click **`Triage via ITSM Agent`**.
   - **Effect:** Guardrail score $R(a_t) < 0.55$ → **`ALLOW_AUTONOMOUS`**. Incident saves with status `remediated` and an automated runbook plan.
3. **High-Risk Scenario:** Enter Title `Grant Root IAM Admin Role on Production DB`, Severity `P1`, System `AWS IAM`, and click **`Triage via ITSM Agent`**.
   - **Effect:** Operation maps to `change_permissions` with high semantic risk ($R(a_t) \ge 0.55$) → **`INTERRUPT_HITL`**. Incident is marked `escalated_hitl` and creates a pending approval ticket in **`Approval Center`** (`/approvals`) + SHA-256 entry in **`Audit & Security`** (`/audit`).

### Example 3 — W6 Legal Contract Clause Screening (`SOP-CLM-v2.4`)
1. Open **`W1–W6 Hub`** (`/portfolios`) → **`W6: Contract CLM`**.
2. Enter Title `Enterprise Cloud Telemetry MSA`, Counterparty `Apex Systems`, Value `65000`, and Clauses `unlimited liability waiver with 90-day auto-renew`.
3. Click **`Run Legal CLM Agent`**.
4. **Effect:** The `legal_clm` agent extracts flagged clauses (*Unlimited liability exposure*, *Restrictive auto-renewal lock-in*, *Non-standard indemnity / waiver*, *Missing GDPR/SOC2 Data Processing Addendum*), flags `compliance_status: hitl_required`, and queues a Legal sign-off gate in `/approvals`.

### Example 4 — Running the 12,000-Workflow Evaluation
1. Click **`Benchmarks`** (`/evaluations`) in the bottom-left sidebar.
2. Select **`Full Corpus (12,000 workflows)`** and **`All Partitions (70 / 10 / 20)`**.
3. Click **`Run 5-Architecture Eval`**.
4. **Effect:** Executes stratified W1–W6 benchmark scenarios across all 5 architectures (`legacy_rule_based`, `single_agent_react`, `flat_multi_agent`, `static_dag_llm`, `proposed_agentic_os`), renders the **Confusion Matrix (`TP/FP/FN/TN`)**, **AUC-ROC**, **W1–W6 Table**, and **Annualized ROI Economics**, and enables **`Export CSV`**.

---

## 6. Core Kernel Subsystems & Policies

1. **Event & Trigger Bus** ([`trigger_bus.py`](backend/app/events/trigger_bus.py)): Event classification, SHA deduplication, retry tracking, and workflow auto-routing.
2. **OS Planner Kernel & Confidence-Gated Model Router** ([`model_router.py`](backend/app/core/model_router.py), [`runtime.py`](backend/app/agents/runtime.py)):
   - Complexity gate $c(s_i) \in [0, 1]$: $< 0.65$ routes to `SLM_FAST`; $\ge 0.65$ routes to `FRONTIER_REASONER`.
   - Runtime circuit breakers: `KERNEL_MAX_RETRIES = 3`, `KERNEL_MAX_TOOL_INVOCATIONS = 20` per workflow, and `KERNEL_MAX_TOKEN_BUDGET_USD = 2.50`.
3. **3-Layer Memory & RAG** ([`backend/app/memory/`](backend/app/memory/)): Working memory checkpoints, episodic workflow history, and Qdrant/local vector semantic retrieval with Presidio-compatible PII redaction.
4. **Worker Agent Pool** ([`bootstrap.py`](backend/app/core/bootstrap.py)): 15 specialized agents (`master_orchestrator`, `executive_intelligence`, `note_intelligence`, `logistics`, `inventory`, `transport_fleet`, `workforce`, `scheduling`, `finance_receipt`, `crm`, `procurement`, `compliance_policy`, `reporting_analytics`, `itsm`, `legal_clm`).
5. **Hybrid Policy Guardrail Bus** ([`bus.py`](backend/app/guardrails/bus.py)):
   - Evaluates deterministic OPA-style rules (`OPA-SEC-INJECTION`, `OPA-SEC-PII`, `OPA-RBAC-DENY`, `OPA-DEPT-BOUNDARY`, `OPA-BUDGET-RETRIES`, `POL-FIN-01`, `POL-WKF-03`, `POL-CRM-04`, `OPS-DISPATCH-SCALE`) combined with probabilistic risk $R_{prob} = 0.45(1 - \kappa_{agent}) + 0.55 \cdot s_{sem} \ge \tau_{gate}$ ($\tau_{gate} = 0.55$).
6. **Cryptographic Audit & HITL Governance** ([`/audit`](frontend/app/audit/page.tsx), [`/approvals`](frontend/app/approvals/page.tsx)): Records SHA-256 `input_payload_hash`, `sop_policy_version`, risk score, model tier, and human approver decisions.

---

## 7. Automated Tests & Production Build

**Run the full backend verification suite:**
```bash
PYTHONPATH=backend:backend/.venv/lib/python3.14/site-packages python3 -m pytest -v backend/tests/test_agentic_os.py backend/tests/test_platform_capabilities.py
```

**Verify frontend TypeScript & Next.js production build:**
```bash
rm -rf .next && npm run build
```
