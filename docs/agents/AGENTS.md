# Specialized Agents & Tool Governance

Every agent in Agentic OS operates through structured `AgentMessage` envelopes, shared `WorkflowState`, and permission-checked tools in `backend/app/tools/business_tools.py`.

| Agent Code | Name | Responsibility | Key Tools |
|---|---|---|---|
| `master_orchestrator` | Master Orchestrator Agent | Plans DAGs, coordinates agents, handles replanning & verification | `plan_workflow`, `replan_resources` |
| `note_intelligence` | Note Intelligence Agent | Extracts entities, quantities, constraints & queries RAG SOPs | `retrieve_sop_context` |
| `logistics` | Logistics Agent | Creates orders, shipments, deliveries, route assignments | `create_delivery_orders` |
| `inventory` | Inventory Agent | Checks stock, prevents over-allocation, reserves units | `check_warehouse_stock`, `reserve_inventory` |
| `transport_fleet` | Transport & Fleet Agent | Evaluates capacity, assigns vehicles/drivers, proposes wave-2 replans | `check_fleet_capacity`, `assign_vehicles_and_drivers` |
| `workforce` | Workforce Agent | Evaluates employee skills & enforces <=85% workload cap | `check_employee_availability`, `allocate_employees` |
| `scheduling` | Scheduling Agent | Creates conflict-free delivery, vehicle, and shift schedules | `create_operational_schedules` |
| `finance_receipt` | Finance & Receipt Agent | Calculates estimated transport costs (`is_estimate=True`) & generates PDF receipts | `record_estimated_expense` |
| `crm` | CRM Agent | Resolves target clients & dispatches tracked notifications | `fetch_target_customers`, `dispatch_notifications` |
| `procurement` | Procurement Agent | Generates low-stock replenishment purchase requests | `create_purchase_request` |
| `compliance_policy` | Compliance & Policy Agent | Evaluates company policies & triggers human approval gates | `evaluate_company_policies` |
| `reporting_analytics` | Reporting & Analytics Agent | Verifies persisted DB state & compiles final report + WorkflowMemory | `verify_persisted_records` |

