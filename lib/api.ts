export const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "").replace(/\/$/, "");

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

export function getAuthToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("agentic_os_token");
}

export function setAuthToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) {
    localStorage.setItem("agentic_os_token", token);
  } else {
    localStorage.removeItem("agentic_os_token");
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  const token = getAuthToken();
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers,
      cache: "no-store",
    });
  } catch {
    const target = API_BASE || (typeof window !== "undefined" ? window.location.origin : "Agentic OS API");
    throw new ApiError(`Unable to connect to Agentic OS API at ${target}.`, 0);
  }

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      detail = body.detail || body.message || detail;
    } catch {
      // ignore
    }
    throw new ApiError(detail, response.status);
  }
  return response.json() as Promise<T>;
}

export async function downloadPdf(path: string, filename: string): Promise<void> {
  const token = getAuthToken();
  const headers: HeadersInit = token ? { Authorization: `Bearer ${token}` } : {};
  const res = await fetch(`${API_BASE}${path}`, { headers });
  if (!res.ok) throw new ApiError(`Failed to download PDF (${res.status})`, res.status);
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export const api = {
  getHealth: () => request<any>("/api/health"),

  // Auth & RBAC
  getSetupStatus: () => request<{ setup_required: boolean; has_users: boolean; organizations: Array<{ slug: string; name: string }> }>("/api/v1/auth/setup-status"),
  login: (email: string, password: string) =>
    request<any>("/api/v1/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }),
  guestLogin: () => request<any>("/api/v1/auth/guest", { method: "POST" }),
  register: (payload: {
    full_name: string;
    email: string;
    password: string;
    department: string;
    organization_name?: string;
    organization_slug?: string;
    headquarters?: string;
    currency?: string;
  }) => request<any>("/api/v1/auth/register", { method: "POST", body: JSON.stringify(payload) }),
  me: () => request<any>("/api/v1/auth/me"),
  getUsers: () => request<any>("/api/v1/auth/users"),
  getRoles: () => request<any>("/api/v1/auth/roles"),
  assignUserRole: (userId: string, role_id: string) =>
    request<any>(`/api/v1/auth/users/${userId}/roles`, { method: "POST", body: JSON.stringify({ role_id }) }),

  // Commands & Workflows
  getCommandExamples: () =>
    request<{
      scenarios: Array<{ id: string; title: string; prompt: string; category?: string; portfolio?: string }>;
      examples: string[];
    }>("/api/v1/commands/examples"),
  getCommandHistory: (limit = 20) => request<any>(`/api/v1/commands/history?limit=${limit}`),
  submitCommand: (payload: { instruction: string; priority?: string; auto_approve?: boolean }) =>
    request<any>("/api/v1/commands", { method: "POST", body: JSON.stringify(payload) }),
  getWorkflows: (params?: { status?: string; priority?: string; search?: string }) => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", params.status);
    if (params?.priority) qs.set("priority", params.priority);
    if (params?.search) qs.set("search", params.search);
    const suffix = qs.toString() ? `?${qs}` : "";
    return request<any>(`/api/v1/workflows${suffix}`);
  },
  getWorkflowDetail: (id: string) => request<any>(`/api/v1/workflows/${id}`),
  executeWorkflow: (id: string) => request<any>(`/api/v1/workflows/${id}/execute`, { method: "POST" }),
  cancelWorkflow: (id: string) => request<any>(`/api/v1/workflows/${id}/cancel`, { method: "POST" }),
  terminateAndPurgeWorkflow: (id: string) => request<any>(`/api/v1/workflows/${id}/terminate-purge`, { method: "POST" }),
  deleteWorkflow: (id: string) => request<any>(`/api/v1/workflows/${id}`, { method: "DELETE" }),
  clearCommandHistory: () => request<any>("/api/v1/commands/history", { method: "DELETE" }),
  getWorkflowTasks: (params?: { status?: string; agent_code?: string; search?: string }) => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", params.status);
    if (params?.agent_code) qs.set("agent_code", params.agent_code);
    if (params?.search) qs.set("search", params.search);
    const suffix = qs.toString() ? `?${qs}` : "";
    return request<any>(`/api/v1/workflow-tasks${suffix}`);
  },

  // Agents
  getAgents: () => request<any>("/api/v1/agents"),
  getAgentDetail: (id: string) => request<any>(`/api/v1/agents/${id}`),

  // Approvals
  getApprovals: (status?: string) =>
    request<any>(`/api/v1/approvals${status ? `?status=${encodeURIComponent(status)}` : ""}`),
  decideApproval: (id: string, decision: "approved" | "rejected" | "changes_requested", notes: string) =>
    request<any>(`/api/v1/approvals/${id}/decide`, { method: "POST", body: JSON.stringify({ decision, notes }) }),

  // Dashboard & Reports
  getDashboardOverview: () => request<any>("/api/v1/dashboard/overview"),
  getReportsSummary: (reportType = "all") => request<any>(`/api/v1/reports/summary?report_type=${reportType}`),

  // Logistics
  getLogisticsOverview: (params?: { status?: string; search?: string }) => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", params.status);
    if (params?.search) qs.set("search", params.search);
    const suffix = qs.toString() ? `?${qs}` : "";
    return request<any>(`/api/v1/logistics/overview${suffix}`);
  },
  createDelivery: (payload: any) =>
    request<any>("/api/v1/logistics/deliveries", { method: "POST", body: JSON.stringify(payload) }),
  getDeliveryDetail: (id: string) => request<any>(`/api/v1/logistics/deliveries/${id}`),
  updateDeliveryStatus: (id: string, status: string, confirmation_notes = "") =>
    request<any>(`/api/v1/logistics/deliveries/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ status, confirmation_notes }),
    }),

  // Inventory
  getInventoryOverview: (params?: { warehouse_id?: string; search?: string }) => {
    const qs = new URLSearchParams();
    if (params?.warehouse_id) qs.set("warehouse_id", params.warehouse_id);
    if (params?.search) qs.set("search", params.search);
    const suffix = qs.toString() ? `?${qs}` : "";
    return request<any>(`/api/v1/inventory/overview${suffix}`);
  },
  createWarehouse: (payload: any) =>
    request<any>("/api/v1/inventory/warehouses", { method: "POST", body: JSON.stringify(payload) }),
  createProduct: (payload: any) =>
    request<any>("/api/v1/inventory/products", { method: "POST", body: JSON.stringify(payload) }),
  getProductDetail: (id: string) => request<any>(`/api/v1/inventory/products/${id}`),
  adjustInventory: (inventoryId: string, delta: number, notes: string) =>
    request<any>(`/api/v1/inventory/${inventoryId}/adjust`, { method: "POST", body: JSON.stringify({ delta, notes }) }),

  // Transport
  getTransportOverview: (status?: string) =>
    request<any>(`/api/v1/transport/overview${status ? `?status=${status}` : ""}`),
  createVehicle: (payload: any) =>
    request<any>("/api/v1/transport/vehicles", { method: "POST", body: JSON.stringify(payload) }),
  createDriver: (payload: any) =>
    request<any>("/api/v1/transport/drivers", { method: "POST", body: JSON.stringify(payload) }),
  getVehicleDetail: (id: string) => request<any>(`/api/v1/transport/vehicles/${id}`),
  updateVehicle: (id: string, payload: any) =>
    request<any>(`/api/v1/transport/vehicles/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),

  // Workforce & Scheduling
  getEmployeesOverview: (department?: string) =>
    request<any>(`/api/v1/employees/overview${department ? `?department=${encodeURIComponent(department)}` : ""}`),
  createEmployee: (payload: any) =>
    request<any>("/api/v1/employees", { method: "POST", body: JSON.stringify(payload) }),
  getEmployeeDetail: (id: string) => request<any>(`/api/v1/employees/${id}`),
  updateEmployee: (id: string, payload: any) =>
    request<any>(`/api/v1/employees/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  getSchedules: (scheduleType?: string) =>
    request<any>(`/api/v1/schedules${scheduleType ? `?schedule_type=${scheduleType}` : ""}`),
  createSchedule: (payload: any) =>
    request<any>("/api/v1/schedules", { method: "POST", body: JSON.stringify(payload) }),

  // Finance & Receipts
  getFinanceOverview: () => request<any>("/api/v1/finance/overview"),
  recordPayment: (payload: any) =>
    request<any>("/api/v1/finance/payments", { method: "POST", body: JSON.stringify(payload) }),
  getReceipts: () => request<any>("/api/v1/receipts"),
  getReceiptDetail: (id: string) => request<any>(`/api/v1/receipts/${id}`),

  // Customers
  getCustomers: (params?: { search?: string; zone?: string }) => {
    const qs = new URLSearchParams();
    if (params?.search) qs.set("search", params.search);
    if (params?.zone) qs.set("zone", params.zone);
    const suffix = qs.toString() ? `?${qs}` : "";
    return request<any>(`/api/v1/customers${suffix}`);
  },
  createCustomer: (payload: any) =>
    request<any>("/api/v1/customers", { method: "POST", body: JSON.stringify(payload) }),
  getCustomerDetail: (id: string) => request<any>(`/api/v1/customers/${id}`),

  // Procurement
  getProcurementOverview: () => request<any>("/api/v1/procurement/overview"),
  createPurchaseRequest: (payload: any) =>
    request<any>("/api/v1/procurement/requests", { method: "POST", body: JSON.stringify(payload) }),
  createSupplier: (payload: any) =>
    request<any>("/api/v1/procurement/suppliers", { method: "POST", body: JSON.stringify(payload) }),
  convertPrToPo: (prId: string) =>
    request<any>(`/api/v1/procurement/requests/${prId}/convert`, { method: "POST" }),

  // Notifications, Knowledge, Settings
  getNotifications: (limit = 40) => request<any>(`/api/v1/notifications?limit=${limit}`),
  markNotificationRead: (id: string) => request<any>(`/api/v1/notifications/${id}/read`, { method: "POST" }),
  getKnowledgeBase: (q?: string) =>
    request<any>(`/api/v1/knowledge${q ? `?q=${encodeURIComponent(q)}` : ""}`),
  addKnowledgeDoc: (payload: any) =>
    request<any>("/api/v1/knowledge/documents", { method: "POST", body: JSON.stringify(payload) }),
  updatePolicy: (id: string, payload: any) =>
    request<any>(`/api/v1/knowledge/policies/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  getSettingsOverview: () => request<any>("/api/v1/settings/overview"),
  updateOrgSettings: (payload: any) =>
    request<any>("/api/v1/settings/organization", { method: "PATCH", body: JSON.stringify(payload) }),
  testLlm: () => request<any>("/api/v1/settings/llm/test", { method: "POST" }),
  testMongo: () => request<any>("/api/v1/settings/mongodb/test", { method: "POST" }),
  importCsv: (entityType: string, file: File) => {
    const fd = new FormData();
    fd.append("entity_type", entityType);
    fd.append("file", file);
    return request<any>("/api/v1/import/csv", { method: "POST", body: fd });
  },
  downloadCsvTemplate: (entityType: string) =>
    downloadPdf(`/api/v1/import/csv/template/${entityType}`, `${entityType}_sample_template.csv`),
  loadReferenceData: () => request<any>("/api/v1/settings/load-reference-data", { method: "POST" }),
  resetWorkspace: (password: string, include_accounts = false) =>
    request<any>("/api/v1/settings/reset-workspace", {
      method: "POST",
      body: JSON.stringify({ password, include_accounts }),
    }),

  // Events & Trigger Bus
  getEvents: (params?: { status?: string; source?: string }) => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", params.status);
    if (params?.source) qs.set("source", params.source);
    const suffix = qs.toString() ? `?${qs}` : "";
    return request<any>(`/api/v1/events${suffix}`);
  },
  ingestEvent: (payload: { source: string; event_type: string; event_key?: string; payload?: any; auto_route?: boolean }) =>
    request<any>("/api/v1/events/ingest", { method: "POST", body: JSON.stringify(payload) }),
  retryEvent: (eventId: string) => request<any>(`/api/v1/events/${eventId}/retry`, { method: "POST" }),

  // Visual Workflow Studio
  getWorkflowDefinitions: () => request<any>("/api/v1/workflow-definitions"),
  validateWorkflowDefinition: (payload: any) =>
    request<any>("/api/v1/workflow-definitions/validate", { method: "POST", body: JSON.stringify(payload) }),
  createWorkflowDefinition: (payload: any) =>
    request<any>("/api/v1/workflow-definitions", { method: "POST", body: JSON.stringify(payload) }),
  updateWorkflowDefinition: (id: string, payload: any) =>
    request<any>(`/api/v1/workflow-definitions/${id}`, { method: "PUT", body: JSON.stringify(payload) }),
  executeWorkflowDefinition: (id: string, trigger_payload: any = {}) =>
    request<any>(`/api/v1/workflow-definitions/${id}/execute`, { method: "POST", body: JSON.stringify({ trigger_payload }) }),

  // Executive Intelligence & Agent Studio
  queryExecutiveAgent: (question: string) =>
    request<any>("/api/v1/executive/query", { method: "POST", body: JSON.stringify({ question }) }),
  createAgent: (payload: any) => request<any>("/api/v1/agents", { method: "POST", body: JSON.stringify(payload) }),
  updateAgent: (id: string, payload: any) => request<any>(`/api/v1/agents/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),

  // Audit, Security, Memory & Routing
  getAuditOverview: (limit = 60) => request<any>(`/api/v1/audit/overview?limit=${limit}`),
  updateRoutingPolicy: (id: string, payload: any) =>
    request<any>(`/api/v1/model-routing/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  getMemoryLayers: () => request<any>("/api/v1/memory/layers"),

  // Integrations & MCP
  getIntegrations: () => request<any>("/api/v1/integrations"),
  updateIntegration: (key: string, payload: any) =>
    request<any>(`/api/v1/integrations/${key}`, { method: "PATCH", body: JSON.stringify(payload) }),
  testIntegration: (key: string) => request<any>(`/api/v1/integrations/${key}/test`, { method: "POST" }),
  simulateRoute: (payload: { origin: string; destination: string; units: number }) =>
    request<any>("/api/v1/integrations/logistics/simulate-route", { method: "POST", body: JSON.stringify(payload) }),

  // Demo Mode, Global Search, Orgs
  getDemoStatus: () => request<any>("/api/v1/demo/status"),
  seedDemoMode: () => request<any>("/api/v1/demo/seed", { method: "POST" }),
  globalSearch: (q: string) => request<any>(`/api/v1/search/global?q=${encodeURIComponent(q)}`),
  getMyOrganizations: () => request<any>("/api/v1/organizations/mine"),

  // Extended Business Modules
  getDepartments: () => request<any>("/api/v1/departments"),
  createDepartment: (payload: any) => request<any>("/api/v1/departments", { method: "POST", body: JSON.stringify(payload) }),
  getCrmExtended: () => request<any>("/api/v1/crm/extended"),
  createLead: (payload: any) => request<any>("/api/v1/crm/leads", { method: "POST", body: JSON.stringify(payload) }),
  createTicket: (payload: any) => request<any>("/api/v1/crm/tickets", { method: "POST", body: JSON.stringify(payload) }),
  getWorkforceExtended: () => request<any>("/api/v1/workforce/extended"),
  createLeave: (payload: any) => request<any>("/api/v1/workforce/leaves", { method: "POST", body: JSON.stringify(payload) }),
  getSchedulesExtended: () => request<any>("/api/v1/schedules/extended"),
  createProject: (payload: any) => request<any>("/api/v1/schedules/projects", { method: "POST", body: JSON.stringify(payload) }),
  getFleetExtended: () => request<any>("/api/v1/fleet/extended"),
  createMaintenance: (payload: any) => request<any>("/api/v1/fleet/maintenance", { method: "POST", body: JSON.stringify(payload) }),
  createFuelExpense: (payload: any) => request<any>("/api/v1/fleet/fuel", { method: "POST", body: JSON.stringify(payload) }),
  getFinanceBudgets: () => request<any>("/api/v1/finance/budgets"),
  uploadReceiptOcr: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<any>("/api/v1/finance/receipts/upload", { method: "POST", body: fd });
  },
  requestVendorPayment: (payload: any) =>
    request<any>("/api/v1/finance/vendor-payments/request", { method: "POST", body: JSON.stringify(payload) }),
  getInventoryValuationForecast: () => request<any>("/api/v1/inventory/valuation-forecast"),
  getProcurementRecommendations: () => request<any>("/api/v1/procurement/recommendations"),
  uploadKnowledgeFile: (formData: FormData) =>
    request<any>("/api/v1/knowledge/upload", { method: "POST", body: formData }),
  searchKnowledgeScoped: (q: string, department?: string) =>
    request<any>(`/api/v1/knowledge/search-scoped?q=${encodeURIComponent(q)}${department ? `&department=${encodeURIComponent(department)}` : ""}`),

  // W2 ITSM, W4 Onboarding, W5 Refunds & W6 Legal CLM Portfolios
  getItsmIncidents: () => request<any>("/api/v1/itsm/incidents"),
  createItsmIncident: (payload: {
    title: string;
    description?: string;
    severity?: string;
    category?: string;
    affected_system?: string;
  }) => request<any>("/api/v1/itsm/incidents", { method: "POST", body: JSON.stringify(payload) }),
  getClmContracts: () => request<any>("/api/v1/clm/contracts"),
  createClmContract: (payload: {
    title: string;
    counterparty: string;
    department?: string;
    contract_value: number;
    clause_text: string;
  }) => request<any>("/api/v1/clm/contracts", { method: "POST", body: JSON.stringify(payload) }),
  getOnboardings: () => request<any>("/api/v1/workforce/onboardings"),
  createOnboarding: (payload: {
    employee_name: string;
    email: string;
    department?: string;
    role_title?: string;
    start_date?: string;
    privileged_iam?: boolean;
  }) => request<any>("/api/v1/workforce/onboardings", { method: "POST", body: JSON.stringify(payload) }),
  requestRefund: (payload: { customer_email?: string; amount: number; reason: string }) =>
    request<any>("/api/v1/crm/refunds/request", { method: "POST", body: JSON.stringify(payload) }),

  // Experimental Evaluation Framework
  getEvaluationDataset: () => request<any>("/api/v1/evaluations/dataset"),
  getEvaluationRuns: () => request<any>("/api/v1/evaluations/runs"),
  runEvaluation: (payload: { name: string; partition: string; architectures?: string[]; scale?: string }) =>
    request<any>("/api/v1/evaluations/run", { method: "POST", body: JSON.stringify(payload) }),
  getEvaluationRunDetail: (runId: string) => request<any>(`/api/v1/evaluations/runs/${runId}`),
  downloadEvaluationCsv: (runId: string) =>
    downloadPdf(`/api/v1/evaluations/runs/${runId}/export.csv`, `agentic_os_eval_${runId.slice(0, 8)}.csv`),
};
