# Agentic OS API Reference (`/api/v1`)

- **Auth & RBAC**: `POST /api/v1/auth/login`, `POST /api/v1/auth/register`, `GET /api/v1/auth/me`, `GET /api/v1/auth/users`, `GET /api/v1/auth/roles`, `POST /api/v1/auth/users/{id}/roles`
- **Commands & Workflows**: `POST /api/v1/commands`, `GET /api/v1/commands/examples`, `GET /api/v1/commands/history`, `GET /api/v1/workflows`, `GET /api/v1/workflows/{id}`, `POST /api/v1/workflows/{id}/execute`, `POST /api/v1/workflows/{id}/cancel`, `GET /api/v1/workflows/{id}/report/pdf`, `GET /api/v1/workflow-tasks`
- **Agents & Approvals**: `GET /api/v1/agents`, `GET /api/v1/agents/{id}`, `GET /api/v1/approvals`, `POST /api/v1/approvals/{id}/decide`
- **Dashboard, Reports & Events**: `GET /api/v1/dashboard/overview`, `GET /api/v1/reports/summary`, `GET /api/v1/events/stream` (SSE), `WS /api/v1/events/ws`
- **Logistics**: `GET /api/v1/logistics/overview`, `POST /api/v1/logistics/deliveries`, `GET /api/v1/logistics/deliveries/{id}`, `PATCH /api/v1/logistics/deliveries/{id}`
- **Inventory**: `GET /api/v1/inventory/overview`, `POST /api/v1/inventory/products`, `GET /api/v1/inventory/products/{id}`, `POST /api/v1/inventory/{id}/adjust`
- **Transport**: `GET /api/v1/transport/overview`, `POST /api/v1/transport/vehicles`, `GET /api/v1/transport/vehicles/{id}`, `PATCH /api/v1/transport/vehicles/{id}`
- **Workforce & Schedules**: `GET /api/v1/employees/overview`, `POST /api/v1/employees`, `GET /api/v1/employees/{id}`, `PATCH /api/v1/employees/{id}`, `GET /api/v1/schedules`, `POST /api/v1/schedules`
- **Finance & Receipts**: `GET /api/v1/finance/overview`, `POST /api/v1/finance/payments`, `GET /api/v1/receipts`, `GET /api/v1/receipts/{id}`, `GET /api/v1/receipts/{id}/pdf`
- **Customers & Procurement**: `GET /api/v1/customers`, `POST /api/v1/customers`, `GET /api/v1/customers/{id}`, `GET /api/v1/procurement/overview`, `POST /api/v1/procurement/requests`, `POST /api/v1/procurement/requests/{id}/convert`
- **Notifications, Knowledge & Settings**: `GET /api/v1/notifications`, `POST /api/v1/notifications/{id}/read`, `GET /api/v1/knowledge`, `POST /api/v1/knowledge/documents`, `PATCH /api/v1/knowledge/policies/{id}`, `GET /api/v1/settings/overview`, `PATCH /api/v1/settings/organization`, `POST /api/v1/settings/llm/test`

