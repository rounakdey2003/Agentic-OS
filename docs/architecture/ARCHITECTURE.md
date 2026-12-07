# Enterprise Agentic AI Operating System (Agentic OS) — Architecture & Blueprint

> **"One instruction. Multiple collaborating agents. One coordinated business operation."**

## 1. Six-Layer System Architecture

```mermaid
flowchart TB
  L1["Layer 1: Human Interaction Layer (Next.js App Router, React Flow, Recharts, TanStack Table, shadcn/ui)"]
  L2["Layer 2: Intelligence & Orchestration Layer (OS Planner Kernel / Master Orchestrator + LangGraph)"]
  L3["Layer 3: Specialized Agent Layer (12 Collaborating Domain Agents + Structured Schemas)"]
  L4["Layer 4: Execution Layer (Validated Business Services + Permission-Controlled Tools)"]
  L5["Layer 5: Memory & Knowledge Layer (PostgreSQL + pgvector / Semantic RAG + Workflow Memory)"]
  L6["Layer 6: Governance & Observability Layer (JWT + RBAC, Human Approvals, Policy Engine, Audit Logs, SSE/WS)"]

  L1 --> L2
  L2 --> L3
  L3 --> L4
  L3 --> L5
  L4 --> L5
  L6 -. governs & observes .-> L1
  L6 -. governs & observes .-> L2
  L6 -. governs & observes .-> L3
  L6 -. governs & observes .-> L4
```

### Layer Breakdown
1. **Human Interaction Layer**: AI Command Center (primary entry point), AI Understanding & Workflow Preview, Live Execution Monitor, Executive Dashboard, Agent Control Center, React Flow Workflow Visualizer, Job & Task Dashboard, 9 Business Modules, Approval Center, Reports & PDF Downloads, Knowledge Base, and RBAC Settings.
2. **Intelligence & Orchestration Layer**: Master Orchestrator / OS Planner Kernel built on LangGraph (`StateGraph` + durable SQL checkpoints) performing 10-step orchestration: Understand -> Structure -> Plan -> Delegate -> Collaborate -> Validate -> Execute -> Monitor -> Replan -> Verify & Report.
3. **Specialized Agent Layer**: 12 independent agents (`MasterOrchestratorAgent`, `NoteIntelligenceAgent`, `LogisticsAgent`, `InventoryAgent`, `TransportFleetAgent`, `WorkforceAgent`, `SchedulingAgent`, `FinanceReceiptAgent`, `CRMAgent`, `ProcurementAgent`, `CompliancePolicyAgent`, `ReportingAnalyticsAgent`) exchanging structured `AgentMessage` envelopes over shared `WorkflowState`.
4. **Execution Layer**: Validated, idempotent backend domain services and permission-scoped agent tools with compensation/rollback hooks. No direct LLM SQL/shell execution.
5. **Memory & Knowledge Layer**: Normalized relational schema (PostgreSQL + pgvector in Docker/prod, SQLAlchemy portable types for seamless local dev) storing business records, workflow state/checkpoints, SOPs, company policies, and vector-embedded knowledge chunks for RAG.
6. **Governance & Observability Layer**: JWT auth, bcrypt passwords, RBAC permission checks, organization-level tenant isolation, human-in-the-loop approval gates, policy enforcement, immutable audit logs, structured logging, retry/dead-letter handling, and real-time SSE + WebSocket telemetry.

---

## 2. Repository Structure

```text
agentic-os/
├── frontend/
│   ├── app/
│   │   ├── (auth)/login/page.tsx
│   │   ├── (auth)/register/page.tsx
│   │   ├── page.tsx                        # AI Command Center (Primary Interface)
│   │   ├── dashboard/page.tsx              # Executive Dashboard
│   │   ├── agents/page.tsx                 # Agent Control Center
│   │   ├── agents/[id]/page.tsx            # Agent Detail
│   │   ├── workflows/page.tsx              # Workflow List
│   │   ├── workflows/[id]/page.tsx         # Workflow Detail
│   │   ├── workflows/visualizer/page.tsx   # Workflow Orchestration Visualizer (React Flow)
│   │   ├── jobs/page.tsx                   # Job & Task Management Dashboard
│   │   ├── logistics/page.tsx              # Logistics Overview
│   │   ├── logistics/[id]/page.tsx         # Delivery Detail
│   │   ├── inventory/page.tsx              # Inventory Overview
│   │   ├── inventory/[id]/page.tsx         # Product Detail
│   │   ├── fleet/page.tsx                  # Transport & Fleet Overview
│   │   ├── fleet/[id]/page.tsx             # Vehicle Detail
│   │   ├── workforce/page.tsx              # Employee Overview
│   │   ├── workforce/[id]/page.tsx         # Employee Detail
│   │   ├── scheduling/page.tsx             # Scheduling Calendar (Day/Week/Month)
│   │   ├── finance/page.tsx                # Finance & Receipts Overview
│   │   ├── finance/receipts/[id]/page.tsx  # Receipt Detail + PDF Export
│   │   ├── customers/page.tsx              # Customer Overview
│   │   ├── customers/[id]/page.tsx         # Customer Detail
│   │   ├── procurement/page.tsx            # Procurement Overview
│   │   ├── approvals/page.tsx              # Approval Center
│   │   ├── reports/page.tsx                # Reports & Analytics
│   │   ├── knowledge/page.tsx              # Knowledge Base & RAG Search
│   │   └── settings/
│   │       ├── page.tsx                    # Organization & LLM Settings
│   │       └── users/page.tsx              # User & Permission Management
│   ├── components/                         # shadcn/ui + shared layout, tables, charts, flow graphs
│   ├── features/                           # Domain-specific feature panels
│   ├── hooks/                              # Auth, SSE real-time stream, theme hooks
│   ├── lib/                                # Typed API client, formatters, Zod schemas
│   └── types/                              # TypeScript domain contracts
├── backend/
│   ├── app/
│   │   ├── api/v1/                         # Versioned REST + SSE/WebSocket routers
│   │   ├── agents/                         # 12 specialized agents + base runtime
│   │   ├── orchestration/                  # LangGraph Master Orchestrator, planner, replanner
│   │   ├── business/                       # Domain business services (Logistics..Procurement)
│   │   ├── models/                         # Normalized SQLAlchemy ORM models
│   │   ├── schemas/                        # Strict Pydantic v2 request/response/agent schemas
│   │   ├── tools/                          # Permission-controlled agent tool registry
│   │   ├── policies/                       # Compliance, approval thresholds, RBAC, firewall
│   │   ├── memory/                         # RAG retriever, pgvector/cosine embeddings, SOP seed
│   │   ├── events/                         # Real-time event bus (Redis PubSub + local fallback)
│   │   ├── workers/                        # Celery app & tasks + local async executor fallback
│   │   └── core/                           # Config, DB engine, security, logging, PDF generator
│   ├── migrations/                         # Alembic database migrations
│   └── tests/                              # Unit, API, security, and E2E orchestration tests
├── infrastructure/
│   ├── docker/                             # Backend & Frontend Dockerfiles
│   └── scripts/                            # Bootstrap & verification scripts
├── docs/
│   ├── architecture/
│   ├── api/
│   ├── agents/
│   └── setup/
├── docker-compose.yml
├── .env.example
└── README.md
```

---

## 3. Normalized Database Schema

All tables use UUID primary keys, `organization_id` tenant scoping, `created_at` / `updated_at` timestamps, and soft deletion (`deleted_at`) on core business entities.

- **Organization & Access**: `organizations`, `users`, `roles`, `permissions`, `role_permissions`, `user_roles`
- **Business Data**: `customers`, `employees`, `products`, `warehouses`, `inventory`, `inventory_movements`, `vehicles`, `drivers`, `suppliers`
- **Operations**: `orders`, `order_items`, `deliveries`, `shipments`, `delivery_assignments`, `schedules`, `tasks`, `employee_assignments`, `vehicle_assignments`
- **Finance & Procurement**: `receipts`, `invoices`, `expenses`, `transactions`, `payments`, `purchase_requests`, `purchase_orders`
- **AI Infrastructure**: `agents`, `agent_tools`, `workflows`, `workflow_tasks`, `workflow_dependencies`, `agent_messages`, `workflow_events`, `agent_executions`, `workflow_checkpoints`, `approvals`, `audit_logs`, `notifications`
- **Knowledge & Memory**: `knowledge_documents`, `knowledge_chunks`, `company_policies`, `standard_operating_procedures`, `workflow_memory`

---

## 4. Phased Implementation Plan

1. **Phase 1 — Foundation**: Project layout, `core/config.py`, SQLAlchemy + Alembic migrations, PostgreSQL/SQLite dual support, JWT + RBAC auth, Docker Compose, Tailwind + shadcn/ui shell with dark/light themes.
2. **Phase 2 — Business Foundation**: Persistent services & CRUD APIs for Logistics, Inventory, Fleet, Workforce, Scheduling, Finance/Receipts, CRM, and Procurement with synthetic Bangalore demonstration seed data.
3. **Phase 3 — Agent Infrastructure**: BaseAgent contract, 12 specialized agents, permission-scoped ToolRegistry, structured `AgentMessage`, and LangGraph `StateGraph` orchestration.
4. **Phase 4 — Intelligent Workflow Engine**: LLM Provider Abstraction (OpenRouter/OpenAI + clearly labeled deterministic dev adapter), NL understanding, DAG planning, parallel/sequential execution, constraint validation, replanning on resource shortage, and checkpoint recovery.
5. **Phase 5 — Command Center & Monitoring**: AI Command Center, Understanding & Preview panels, Live Execution monitor, Agent Control Center, React Flow Workflow Visualizer, Job Dashboard, real-time SSE/WS updates.
6. **Phase 6 — Governance**: Human-in-the-loop Approval Center, compliance policy checks, prompt injection guard, RBAC enforcement, immutable audit logs.
7. **Phase 7 — Analytics & Reporting**: Real DB-backed Executive Dashboard, Recharts analytics, PDF generation (receipts, invoices, POs, reports) via ReportLab, and notification service.
8. **Phase 8 — Testing & Deployment**: Comprehensive backend pytest suite (auth, RBAC, tools, orchestration, replanning, failure recovery, E2E Bangalore 100-product/20-client workflow), frontend build & lint verification, and complete docs.

