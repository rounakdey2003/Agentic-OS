"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  Download,
  FileText,
  GitBranch,
  History,
  Play,
  RotateCcw,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
  XCircle,
} from "lucide-react";
import { api, downloadPdf } from "@/lib/api";
import { useRealtimeEvents } from "@/hooks/use-realtime-events";
import { StatusBadge } from "@/components/status-badge";
import { WorkflowFlowVisualizer } from "@/components/flow-visualizer";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

type CommandSuggestion = {
  id: string;
  title: string;
  prompt: string;
  category?: string;
  portfolio?: string;
};

const DEFAULT_AI_SUGGESTIONS: CommandSuggestion[] = [
  {
    id: "full_dispatch",
    category: "Logistics & Fleet",
    portfolio: "W3",
    title: "Full Multi-Department Dispatch",
    prompt:
      "Tomorrow, deliver 25 products from our warehouse to 5 clients. Assign suitable vehicles and drivers, allocate employees, organize delivery schedules, calculate transportation expenses, generate receipts, and notify every client.",
  },
  {
    id: "express_today",
    category: "Logistics & Fleet",
    portfolio: "W3",
    title: "Same-Day Express Fulfillment",
    prompt:
      "Today, deliver 12 products from our warehouse to 3 clients. Assign an available vehicle and driver, allocate logistics staff, organize delivery schedules, calculate transportation expenses, generate receipts, and notify clients.",
  },
  {
    id: "fleet_replan",
    category: "Logistics & Fleet",
    portfolio: "W3",
    title: "High-Volume Fleet Replan (HITL)",
    prompt:
      "Tomorrow, deliver 120 products from our warehouse to 10 clients. Check fleet capacity and replan multi-wave trips if required, allocate employees, calculate estimated transportation expenses, generate receipts, and notify every client.",
  },
  {
    id: "low_stock_p2p",
    category: "Procurement & Inventory",
    portfolio: "W1",
    title: "Auto-Replenish Low-Stock SKUs",
    prompt:
      "Inspect inventory levels across all warehouses, identify SKUs below reorder threshold, evaluate supplier reliability, create purchase requisitions, and prepare purchase orders.",
  },
  {
    id: "itsm_iam_triage",
    category: "ITSM & Workforce",
    portfolio: "W2",
    title: "ITSM Triage & Workforce Balance",
    prompt:
      "Analyze open ITSM incidents and employee utilization across departments, assign available staff under the 85% workload cap, and escalate privileged IAM access changes for approval.",
  },
  {
    id: "hr_onboarding_wave",
    category: "ITSM & Workforce",
    portfolio: "W4",
    title: "Employee Onboarding Provisioning",
    prompt:
      "Coordinate new hire onboarding across HR, IT, and Finance: verify equipment allocation, schedule orientation tasks, validate payroll setup, and gate admin IAM permissions.",
  },
  {
    id: "clm_finance_audit",
    category: "Compliance & Finance",
    portfolio: "W6",
    title: "Contract Risk & Finance Audit",
    prompt:
      "Audit department budgets against recent transportation expenses, flag high-risk vendor contracts exceeding policy thresholds under SOP-CLM-v2.4, and route approvals to the controller.",
  },
];

export default function CommandCenterPage() {
  const [instruction, setInstruction] = useState("");
  const [scenarios, setScenarios] = useState<CommandSuggestion[]>(DEFAULT_AI_SUGGESTIONS);
  const [suggestionCategory, setSuggestionCategory] = useState<string>("All");
  const [history, setHistory] = useState<any[]>([]);
  const [readiness, setReadiness] = useState<{ warehouses: number; products: number; customers: number; vehicles: number; employees: number } | null>(null);
  const [activeDetail, setActiveDetail] = useState<any | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [deciding, setDeciding] = useState(false);
  const [injecting, setInjecting] = useState(false);
  const [execLoading, setExecLoading] = useState(false);
  const [execResult, setExecResult] = useState<any | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadSidebarData = useCallback(async () => {
    const [exRes, histRes, invRes, custRes, fleetRes, empRes] = await Promise.allSettled([
      api.getCommandExamples(),
      api.getCommandHistory(12),
      api.getInventoryOverview(),
      api.getCustomers(),
      api.getTransportOverview(),
      api.getEmployeesOverview(),
    ]);

    if (exRes.status === "fulfilled" && (exRes.value.scenarios || []).length > 0) {
      setScenarios(exRes.value.scenarios);
    }
    const items = histRes.status === "fulfilled" ? histRes.value.items || [] : [];
    if (histRes.status === "fulfilled") {
      setHistory(items);
    }
    if (
      invRes.status === "fulfilled" ||
      custRes.status === "fulfilled" ||
      fleetRes.status === "fulfilled" ||
      empRes.status === "fulfilled"
    ) {
      setReadiness({
        warehouses: invRes.status === "fulfilled" ? (invRes.value.warehouses || []).length : 0,
        products: invRes.status === "fulfilled" ? (invRes.value.items || []).length : 0,
        customers: custRes.status === "fulfilled" ? (custRes.value.items || []).length : 0,
        vehicles: fleetRes.status === "fulfilled" ? (fleetRes.value.vehicles || []).length : 0,
        employees: empRes.status === "fulfilled" ? (empRes.value.employees || []).length : 0,
      });
    }
    if (!activeDetail && items.length > 0) {
      try {
        const latest = await api.getWorkflowDetail(items[0].id);
        setActiveDetail(latest);
      } catch {
        // ignore transient detail fetch failure
      }
    }
  }, [activeDetail]);

  useEffect(() => {
    loadSidebarData();
  }, [loadSidebarData]);

  const refreshActiveWorkflow = useCallback(async (wfId?: string) => {
    const id = wfId || activeDetail?.workflow?.id;
    if (!id) return;
    try {
      const latest = await api.getWorkflowDetail(id);
      setActiveDetail(latest);
      const histRes = await api.getCommandHistory(12);
      setHistory(histRes.items || []);
    } catch {
      // ignore
    }
  }, [activeDetail?.workflow?.id]);

  useRealtimeEvents((evt) => {
    const wfId = evt.data?.workflow_id;
    if (wfId && wfId === activeDetail?.workflow?.id) {
      refreshActiveWorkflow(wfId);
    }
  });

  const handleSubmitCommand = async (autoApprove = false) => {
    if (!instruction.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      const res = await api.submitCommand({ instruction: instruction.trim(), priority: "high", auto_approve: autoApprove });
      setActiveDetail(res);
      const histRes = await api.getCommandHistory(12);
      setHistory(histRes.items || []);
    } catch (err: any) {
      setError(err?.message || "Failed to process natural-language instruction.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleApproval = async (approvalId: string, decision: "approved" | "rejected" | "changes_requested") => {
    setDeciding(true);
    setError(null);
    try {
      await api.decideApproval(approvalId, decision, `Decision '${decision}' submitted from AI Command Center.`);
      await refreshActiveWorkflow();
    } catch (err: any) {
      setError(err?.message || "Failed to submit approval decision.");
    } finally {
      setDeciding(false);
    }
  };

  const handleCancelWorkflow = async (workflowId: string) => {
    try {
      await api.cancelWorkflow(workflowId);
      await refreshActiveWorkflow(workflowId);
    } catch (err: any) {
      setError(err?.message || "Unable to cancel workflow.");
    }
  };

  const handleTerminateAndPurge = async (workflowId: string) => {
    setError(null);
    try {
      await api.terminateAndPurgeWorkflow(workflowId);
      await loadSidebarData();
      const histRes = await api.getCommandHistory(12);
      const remaining = histRes.items || [];
      setHistory(remaining);
      if (remaining.length > 0) {
        const next = await api.getWorkflowDetail(remaining[0].id);
        setActiveDetail(next);
      } else {
        setActiveDetail(null);
      }
    } catch (err: any) {
      setError(err?.message || "Unable to terminate and clear workflow process.");
    }
  };

  const handleLoadReferenceData = async () => {
    setInjecting(true);
    setError(null);
    try {
      await api.seedDemoMode();
      await loadSidebarData();
    } catch (err: any) {
      setError(err?.message || "Failed to load demo dataset.");
    } finally {
      setInjecting(false);
    }
  };

  const handleExecutiveAsk = async (customPrompt?: string) => {
    const q = (customPrompt || instruction).trim();
    if (!q) return;
    setExecLoading(true);
    setError(null);
    try {
      const res = await api.queryExecutiveAgent(q);
      setExecResult(res);
    } catch (err: any) {
      setError(err?.message || "Executive Intelligence Agent query failed.");
    } finally {
      setExecLoading(false);
    }
  };

  const handleDeleteHistoryItem = async (e: React.MouseEvent, workflowId: string) => {
    e.stopPropagation();
    setError(null);
    try {
      await api.deleteWorkflow(workflowId);
      const histRes = await api.getCommandHistory(12);
      const remaining = histRes.items || [];
      setHistory(remaining);
      if (activeDetail?.workflow?.id === workflowId) {
        if (remaining.length > 0) {
          const next = await api.getWorkflowDetail(remaining[0].id);
          setActiveDetail(next);
        } else {
          setActiveDetail(null);
        }
      }
    } catch (err: any) {
      setError(err?.message || "Unable to remove history task.");
    }
  };

  const handleClearHistory = async () => {
    setError(null);
    try {
      await api.clearCommandHistory();
      const histRes = await api.getCommandHistory(12);
      const remaining = histRes.items || [];
      setHistory(remaining);
      if (remaining.length === 0) {
        setActiveDetail(null);
      }
    } catch (err: any) {
      setError(err?.message || "Unable to clear history.");
    }
  };

  const wf = activeDetail?.workflow;
  const understanding = wf?.understanding || {};
  const tasks = activeDetail?.tasks || [];
  const dependencies = activeDetail?.dependencies || [];
  const pendingApproval = (activeDetail?.approvals || []).find((a: any) => a.status === "pending");
  const report = wf?.final_report;

  return (
    <div className="space-y-6">
      {/* Primary Natural-Language Command Bar */}
      <Card className="border-slate-200 dark:border-slate-800 shadow-sm">
        <CardHeader className="pb-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="flex items-center gap-2 text-base font-semibold">
                <Sparkles className="h-4 w-4 text-blue-600" />
                AI Command Center
              </CardTitle>
              <CardDescription className="text-xs mt-0.5">
                Issue a single natural-language objective. The Master Orchestrator coordinates 12 specialized agents across all business modules.
              </CardDescription>
            </div>
            {wf && (
              <div className="flex items-center gap-2 text-xs">
                <span className="font-mono text-slate-500">{wf.workflow_code}</span>
                <StatusBadge status={wf.status} />
              </div>
            )}
          </div>
        </CardHeader>
        <CardContent className="space-y-3">
          <Textarea
            rows={3}
            value={instruction}
            onChange={(e) => setInstruction(e.target.value)}
            onKeyDown={(e) => {
              if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
                e.preventDefault();
                handleSubmitCommand(false);
              }
            }}
            placeholder="Describe the business operation you want Agentic OS to plan, validate, and execute..."
            className="resize-none text-sm bg-slate-50/70 dark:bg-slate-900 border-slate-200 dark:border-slate-700"
          />

          {scenarios.length > 0 && (() => {
            const categories = ["All", ...Array.from(new Set(scenarios.map((s) => s.category || "Operations")))];
            const query = instruction.trim().toLowerCase();
            const filtered = scenarios.filter((sc) => {
              const catOk = suggestionCategory === "All" || (sc.category || "Operations") === suggestionCategory;
              if (!catOk) return false;
              if (!query || query.length >= 45) return true;
              return (
                sc.title.toLowerCase().includes(query) ||
                sc.prompt.toLowerCase().includes(query) ||
                (sc.portfolio || "").toLowerCase().includes(query)
              );
            });
            const visible = filtered.length > 0 ? filtered : scenarios.filter((sc) => suggestionCategory === "All" || (sc.category || "Operations") === suggestionCategory);
            return (
              <div className="space-y-2 rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/60 p-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-slate-700 dark:text-slate-200">
                    <Sparkles className="h-3.5 w-3.5 text-blue-600 dark:text-blue-400" />
                    AI Command Suggestions
                    {query && query.length < 45 && filtered.length > 0 && (
                      <span className="text-[10px] font-normal text-blue-600 dark:text-blue-400">
                        (matching &ldquo;{instruction.trim()}&rdquo;)
                      </span>
                    )}
                  </span>
                  <div className="flex flex-wrap gap-1">
                    {categories.map((cat) => (
                      <button
                        key={cat}
                        type="button"
                        onClick={() => setSuggestionCategory(cat)}
                        className={`rounded px-2 py-0.5 text-[10px] font-medium transition-colors ${
                          suggestionCategory === cat
                            ? "bg-blue-600 text-white"
                            : "bg-white dark:bg-slate-800 text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700 hover:border-blue-400"
                        }`}
                      >
                        {cat}
                      </button>
                    ))}
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  {visible.map((sc) => (
                    <button
                      key={sc.id}
                      type="button"
                      title={sc.prompt}
                      onClick={() => setInstruction(sc.prompt)}
                      className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2.5 py-1 text-[11px] font-medium text-slate-700 dark:text-slate-200 hover:border-blue-500 hover:text-blue-600 dark:hover:text-blue-400 transition-colors"
                    >
                      {sc.portfolio && (
                        <span className="rounded bg-blue-50 dark:bg-blue-950/70 px-1 py-0.5 font-mono text-[9px] font-semibold text-blue-700 dark:text-blue-300">
                          {sc.portfolio}
                        </span>
                      )}
                      <span>{sc.title}</span>
                    </button>
                  ))}
                </div>
              </div>
            );
          })()}

          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-slate-500">
              {readiness && (
                <>
                  <span>Active data:</span>
                  <Link href="/inventory" className="rounded border px-2 py-0.5 hover:border-blue-400">
                    {readiness.warehouses} Warehouses · {readiness.products} SKUs
                  </Link>
                  <Link href="/customers" className="rounded border px-2 py-0.5 hover:border-blue-400">
                    {readiness.customers} Clients
                  </Link>
                  <Link href="/fleet" className="rounded border px-2 py-0.5 hover:border-blue-400">
                    {readiness.vehicles} Vehicles
                  </Link>
                  <Link href="/workforce" className="rounded border px-2 py-0.5 hover:border-blue-400">
                    {readiness.employees} Staff
                  </Link>
                  <Link href="/settings" className="rounded border border-blue-200 text-blue-600 px-2 py-0.5 hover:bg-blue-50">
                    Import CSV
                  </Link>
                  <button
                    type="button"
                    disabled={injecting}
                    onClick={handleLoadReferenceData}
                    className="rounded border border-emerald-300 dark:border-emerald-700 text-emerald-700 dark:text-emerald-300 px-2 py-0.5 font-medium hover:bg-emerald-50 dark:hover:bg-emerald-950/40 disabled:opacity-50"
                  >
                    {injecting ? "Injecting..." : "Inject Reference Data"}
                  </button>
                </>
              )}
            </div>

            <div className="flex items-center gap-2">
              <span className="hidden sm:inline text-[11px] text-slate-400">Ctrl/Cmd + Enter</span>
              <Button
                variant="outline"
                onClick={() => handleExecutiveAsk()}
                disabled={execLoading || !instruction.trim()}
                className="text-xs"
              >
                <Sparkles className="mr-1.5 h-3.5 w-3.5 text-indigo-600" />
                {execLoading ? "Analyzing..." : "Ask Executive AI"}
              </Button>
              <Button
                onClick={() => handleSubmitCommand(false)}
                disabled={submitting || !instruction.trim()}
                className="bg-blue-600 hover:bg-blue-700 text-white"
              >
                <Send className="mr-2 h-3.5 w-3.5" />
                {submitting ? "Orchestrating..." : "Plan & Orchestrate"}
              </Button>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
            <span className="font-medium text-slate-500">Executive Queries:</span>
            {[
              "Why are operational costs increasing?",
              "Which deliveries are likely to be delayed?",
              "Which vendors are consistently late?",
              "What actions should management prioritize?",
              "Create a purchase requisition for products below their reorder threshold.",
              "Assign available employees to pending warehouse tasks.",
            ].map((qText) => (
              <button
                key={qText}
                type="button"
                onClick={() => {
                  setInstruction(qText);
                  handleExecutiveAsk(qText);
                }}
                className="rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-2 py-0.5 text-slate-700 dark:text-slate-200 hover:border-indigo-500 hover:text-indigo-600 dark:hover:text-indigo-400"
              >
                {qText}
              </button>
            ))}
          </div>

          {execResult && (
            <div className="rounded-lg border border-indigo-200 dark:border-indigo-900 bg-indigo-50/40 dark:bg-indigo-950/20 p-3.5 text-xs space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-indigo-900 dark:text-indigo-200">
                  Executive Intelligence Agent · {execResult.intent}
                </span>
                <span className="font-mono text-[10px] text-slate-500">
                  {execResult.model_routing?.model} · {execResult.latency_ms}ms
                </span>
              </div>
              <ul className="list-disc pl-4 space-y-1 text-slate-700 dark:text-slate-300">
                {(execResult.findings || []).map((f: string, idx: number) => <li key={idx}>{f}</li>)}
              </ul>
              {(execResult.executed_actions || []).length > 0 && (
                <div className="rounded bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-900 p-2 text-emerald-800 dark:text-emerald-300">
                  <strong>Executed Actions:</strong> {(execResult.executed_actions || []).join(" | ")}
                </div>
              )}
              {(execResult.recommendations || []).length > 0 && (
                <div className="text-slate-600 dark:text-slate-400">
                  <strong>Recommendations:</strong> {(execResult.recommendations || []).join(" · ")}
                </div>
              )}
            </div>
          )}

          {error && (
            <div className="rounded-md border border-rose-200 bg-rose-50 dark:bg-rose-950/40 dark:border-rose-900 px-3 py-2 text-xs text-rose-700 dark:text-rose-300">
              {error}
            </div>
          )}
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
        {/* Main Orchestration Workspace */}
        <div className="xl:col-span-9 space-y-5">
          {!wf ? (
            <Card className="border-dashed border-slate-300 dark:border-slate-700">
              <CardContent className="py-14 text-center text-sm text-slate-500">
                Submit a natural-language instruction above to launch multi-agent planning, validation, and execution.
              </CardContent>
            </Card>
          ) : (
            <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="space-y-5">
              {/* Workflow Failed / Blocked Reason Banner */}
              {wf.status === "failed" && wf.error_message && (
                <Card className="border-rose-300 dark:border-rose-800 bg-rose-50/70 dark:bg-rose-950/30">
                  <CardHeader className="pb-2">
                    <CardTitle className="flex items-center gap-2 text-sm font-semibold text-rose-900 dark:text-rose-200">
                      <XCircle className="h-4 w-4 text-rose-600" />
                      Workflow Stopped — Missing Resources or Policy Constraint
                    </CardTitle>
                    <CardDescription className="text-xs text-rose-800 dark:text-rose-300">
                      {wf.error_message}
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="flex flex-wrap items-center gap-2 text-xs">
                    <Button
                      size="sm"
                      disabled={injecting}
                      onClick={handleLoadReferenceData}
                      className="bg-emerald-600 hover:bg-emerald-700 text-white h-7 text-xs"
                    >
                      {injecting ? "Injecting Reference Data..." : "Inject Reference Example Data"}
                    </Button>
                    <Link href="/settings">
                      <Button size="sm" variant="outline" className="h-7 text-xs">
                        Download Sample CSVs &amp; Import
                      </Button>
                    </Link>
                    <Link href="/inventory">
                      <Button size="sm" variant="outline" className="h-7 text-xs">Add Warehouse &amp; Inventory</Button>
                    </Link>
                    <Link href="/customers">
                      <Button size="sm" variant="outline" className="h-7 text-xs">Add Customers</Button>
                    </Link>
                    <Link href="/fleet">
                      <Button size="sm" variant="outline" className="h-7 text-xs">Add Fleet &amp; Drivers</Button>
                    </Link>
                  </CardContent>
                </Card>
              )}

              {/* Pending Human Approval Banner */}
              {pendingApproval && (
                <Card className="border-amber-300 dark:border-amber-700 bg-amber-50/70 dark:bg-amber-950/30">
                  <CardHeader className="pb-2">
                    <div className="flex items-center justify-between gap-2">
                      <CardTitle className="flex items-center gap-2 text-sm font-semibold text-amber-900 dark:text-amber-200">
                        <ShieldCheck className="h-4 w-4 text-amber-600" />
                        Human Approval Required Before Execution
                      </CardTitle>
                      <StatusBadge status={pendingApproval.risk_level} />
                    </div>
                    <CardDescription className="text-xs text-amber-800 dark:text-amber-300">
                      {pendingApproval.business_reason}
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
                      <div className="rounded bg-white/80 dark:bg-slate-900 p-2 border border-amber-200 dark:border-amber-800">
                        <span className="text-slate-500 block">Warehouse</span>
                        <span className="font-medium">{pendingApproval.relevant_data?.warehouse}</span>
                      </div>
                      <div className="rounded bg-white/80 dark:bg-slate-900 p-2 border border-amber-200 dark:border-amber-800">
                        <span className="text-slate-500 block">Units / Clients</span>
                        <span className="font-medium">
                          {pendingApproval.relevant_data?.total_units} units → {pendingApproval.relevant_data?.customer_count} clients
                        </span>
                      </div>
                      <div className="rounded bg-white/80 dark:bg-slate-900 p-2 border border-amber-200 dark:border-amber-800">
                        <span className="text-slate-500 block">Fleet & Staff</span>
                        <span className="font-medium">
                          {pendingApproval.relevant_data?.vehicles_assigned} vehicles · {pendingApproval.relevant_data?.employees_assigned} staff
                        </span>
                      </div>
                      <div className="rounded bg-white/80 dark:bg-slate-900 p-2 border border-amber-200 dark:border-amber-800">
                        <span className="text-slate-500 block">Est. Transport Cost</span>
                        <span className="font-medium">INR {Number(pendingApproval.financial_impact || 0).toLocaleString()}</span>
                      </div>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <Button
                        size="sm"
                        disabled={deciding}
                        onClick={() => handleApproval(pendingApproval.id, "approved")}
                        className="bg-emerald-600 hover:bg-emerald-700 text-white"
                      >
                        <Play className="mr-1.5 h-3.5 w-3.5" />
                        {deciding ? "Executing..." : "Approve & Execute Workflow"}
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={deciding}
                        onClick={() => handleApproval(pendingApproval.id, "changes_requested")}
                      >
                        Request Changes
                      </Button>
                      <Button
                        size="sm"
                        variant="destructive"
                        disabled={deciding}
                        onClick={() => handleApproval(pendingApproval.id, "rejected")}
                      >
                        <XCircle className="mr-1.5 h-3.5 w-3.5" />
                        Reject
                      </Button>
                    </div>
                  </CardContent>
                </Card>
              )}

              {/* Execution Mode & Progress Bar */}
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 px-4 py-3">
                <div className="space-y-0.5">
                  <div className="flex items-center gap-2 text-xs">
                    <span className="font-medium text-slate-700 dark:text-slate-200">
                      Orchestration Progress: {wf.progress_pct}%
                    </span>
                    <span className="rounded bg-slate-100 dark:bg-slate-800 px-2 py-0.5 text-[10px] font-mono text-slate-600 dark:text-slate-400">
                      mode: {wf.execution_mode}
                    </span>
                  </div>
                  {wf.fallback_reason && (
                    <p className="text-[11px] text-amber-600 dark:text-amber-400">{wf.fallback_reason}</p>
                  )}
                </div>
                <div className="flex items-center gap-2">
                  <Link href={`/workflows/${wf.id}`}>
                    <Button variant="outline" size="sm" className="text-xs">
                      <GitBranch className="mr-1.5 h-3.5 w-3.5" />
                      Workflow Detail
                    </Button>
                  </Link>
                  {wf.status !== "completed" && wf.status !== "cancelled" && (
                    <Button variant="outline" size="sm" onClick={() => handleCancelWorkflow(wf.id)} className="text-xs text-amber-600">
                      Cancel &amp; Compensate
                    </Button>
                  )}
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => handleTerminateAndPurge(wf.id)}
                    className="text-xs text-rose-600 border-rose-200 hover:bg-rose-50 dark:border-rose-900 dark:hover:bg-rose-950/40"
                    title="Terminate workflow and roll back/delete all orders, deliveries, reservations, assignments, schedules, expenses, and receipts created by it"
                  >
                    <RotateCcw className="mr-1.5 h-3.5 w-3.5" />
                    Terminate &amp; Clear Process
                  </Button>
                </div>
              </div>

              <Tabs defaultValue={report && Object.keys(report).length ? "report" : "understanding"} className="space-y-4">
                <TabsList className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
                  <TabsTrigger value="understanding">AI Understanding</TabsTrigger>
                  <TabsTrigger value="execution">Execution Plan ({tasks.length})</TabsTrigger>
                  <TabsTrigger value="dag">Live DAG Visualizer</TabsTrigger>
                  <TabsTrigger value="report">Final Report</TabsTrigger>
                </TabsList>

                <TabsContent value="understanding">
                  <Card>
                    <CardHeader className="pb-2">
                      <CardTitle className="text-sm font-semibold">Structured Instruction Analysis</CardTitle>
                    </CardHeader>
                    <CardContent className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
                      <div className="space-y-2">
                        <div>
                          <span className="text-slate-500">Detected Intent</span>
                          <p className="font-medium text-slate-900 dark:text-slate-100 mt-0.5">{understanding.intent}</p>
                        </div>
                        <div>
                          <span className="text-slate-500">Business Objective</span>
                          <p className="font-medium text-slate-900 dark:text-slate-100 mt-0.5">{understanding.business_objective}</p>
                        </div>
                        <div className="grid grid-cols-2 gap-2 pt-1">
                          <div className="rounded border border-slate-200 dark:border-slate-800 p-2">
                            <span className="text-slate-500 block">Total Units</span>
                            <span className="text-sm font-semibold">{understanding.total_units}</span>
                          </div>
                          <div className="rounded border border-slate-200 dark:border-slate-800 p-2">
                            <span className="text-slate-500 block">Target Clients</span>
                            <span className="text-sm font-semibold">{understanding.customer_count}</span>
                          </div>
                          <div className="rounded border border-slate-200 dark:border-slate-800 p-2">
                            <span className="text-slate-500 block">Source Location</span>
                            <span className="text-sm font-semibold">{understanding.source_location}</span>
                          </div>
                          <div className="rounded border border-slate-200 dark:border-slate-800 p-2">
                            <span className="text-slate-500 block">Target Schedule</span>
                            <span className="text-sm font-semibold capitalize">{understanding.target_date_label}</span>
                          </div>
                        </div>
                      </div>
                      <div className="space-y-2">
                        <div>
                          <span className="text-slate-500">Departments Engaged</span>
                          <div className="flex flex-wrap gap-1 mt-1">
                            {(understanding.departments || []).map((d: string) => (
                              <span key={d} className="rounded bg-blue-50 dark:bg-blue-950/60 px-2 py-0.5 text-[11px] font-medium text-blue-700 dark:text-blue-300">
                                {d}
                              </span>
                            ))}
                          </div>
                        </div>
                        <div>
                          <span className="text-slate-500">Validated Constraints</span>
                          <ul className="mt-1 list-disc pl-4 space-y-0.5 text-slate-700 dark:text-slate-300">
                            {(understanding.constraints || []).map((c: string, i: number) => (
                              <li key={i}>{c}</li>
                            ))}
                          </ul>
                        </div>
                        {(understanding.missing_information || []).length > 0 && (
                          <div className="rounded border border-amber-200 bg-amber-50 dark:bg-amber-950/30 dark:border-amber-800 p-2 text-amber-800 dark:text-amber-300">
                            <span className="font-medium block">Identified Assumptions / Missing Info</span>
                            <ul className="list-disc pl-4 mt-0.5">
                              {understanding.missing_information.map((m: string, i: number) => (
                                <li key={i}>{m}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                      </div>
                    </CardContent>
                  </Card>
                </TabsContent>

                <TabsContent value="execution">
                  <Card>
                    <CardHeader className="pb-2">
                      <CardTitle className="text-sm font-semibold">Task Delegation & Live Status</CardTitle>
                    </CardHeader>
                    <CardContent className="space-y-2">
                      {tasks.map((t: any) => (
                        <div
                          key={t.id}
                          className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-slate-200 dark:border-slate-800 px-3 py-2 text-xs"
                        >
                          <div className="flex items-center gap-2.5 min-w-0">
                            <span className="font-mono text-[11px] text-slate-400 w-5">#{t.sequence_order}</span>
                            <div>
                              <p className="font-medium text-slate-900 dark:text-slate-100">{t.title}</p>
                              <p className="text-[11px] text-slate-500">
                                {t.node_type} · <span className="font-mono">{t.agent_code}</span>
                              </p>
                            </div>
                          </div>
                          <div className="flex items-center gap-2">
                            {t.duration_ms != null && (
                              <span className="text-[11px] text-slate-400">{t.duration_ms}ms</span>
                            )}
                            <StatusBadge status={t.status} />
                          </div>
                        </div>
                      ))}
                    </CardContent>
                  </Card>
                </TabsContent>

                <TabsContent value="dag">
                  <WorkflowFlowVisualizer tasks={tasks} dependencies={dependencies} />
                </TabsContent>

                <TabsContent value="report">
                  {report && Object.keys(report).length ? (
                    <Card>
                      <CardHeader className="flex flex-row items-center justify-between pb-3">
                        <div>
                          <CardTitle className="flex items-center gap-2 text-sm font-semibold">
                            <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                            Verified Execution Report
                          </CardTitle>
                          <CardDescription className="text-xs mt-0.5">{report.summary}</CardDescription>
                        </div>
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => downloadPdf(`/api/v1/workflows/${wf.id}/report/pdf`, `${wf.workflow_code}_report.pdf`)}
                          className="text-xs"
                        >
                          <Download className="mr-1.5 h-3.5 w-3.5" />
                          Download PDF
                        </Button>
                      </CardHeader>
                      <CardContent className="space-y-4 text-xs">
                        {/* Persisted Records Grid */}
                        <div>
                          <p className="font-medium text-slate-700 dark:text-slate-300 mb-2">Created & Verified Business Records</p>
                          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-2">
                            {[
                              { label: "Orders", val: report.created_records?.orders, href: "/logistics" },
                              { label: "Deliveries", val: report.created_records?.deliveries, href: "/logistics" },
                              { label: "Vehicles", val: report.created_records?.vehicle_assignments, href: "/fleet" },
                              { label: "Employees", val: report.created_records?.employee_assignments, href: "/workforce" },
                              { label: "Schedules", val: report.created_records?.schedules, href: "/scheduling" },
                              { label: "Receipts", val: report.created_records?.receipts, href: "/finance" },
                            ].map((item) => (
                              <Link
                                key={item.label}
                                href={item.href}
                                className="rounded-md border border-slate-200 dark:border-slate-800 p-2.5 hover:border-blue-400 transition-colors"
                              >
                                <span className="text-slate-500 block">{item.label}</span>
                                <span className="text-base font-semibold flex items-center justify-between mt-0.5">
                                  {item.val ?? 0}
                                  <ArrowRight className="h-3 w-3 text-slate-400" />
                                </span>
                              </Link>
                            ))}
                          </div>
                        </div>

                        {/* Financial Impact */}
                        <div className="rounded-md border border-slate-200 dark:border-slate-800 p-3 bg-slate-50/70 dark:bg-slate-900">
                          <p className="font-semibold text-slate-800 dark:text-slate-200">Financial Impact (Verified Separation)</p>
                          <p className="mt-1 text-slate-600 dark:text-slate-400">
                            Estimated Transportation Expense:{" "}
                            <span className="font-semibold text-slate-900 dark:text-slate-100">
                              INR {Number(report.financial_impact?.estimated_transport_cost_inr || 0).toLocaleString()}
                            </span>{" "}
                            · Receipts Generated: {report.financial_impact?.receipts_generated} · Invoices:{" "}
                            {report.financial_impact?.invoices_generated}
                          </p>
                          <p className="mt-1 text-[11px] text-amber-700 dark:text-amber-400">
                            {report.financial_impact?.note}
                          </p>
                        </div>

                        {/* Warnings */}
                        {(report.warnings || []).length > 0 && (
                          <div className="rounded-md border border-amber-200 bg-amber-50 dark:bg-amber-950/30 dark:border-amber-800 p-3">
                            <p className="flex items-center gap-1.5 font-semibold text-amber-900 dark:text-amber-200">
                              <AlertTriangle className="h-3.5 w-3.5" />
                              Operational Warnings & Notes
                            </p>
                            <ul className="mt-1 list-disc pl-4 space-y-0.5 text-amber-800 dark:text-amber-300">
                              {report.warnings.map((w: string, i: number) => (
                                <li key={i}>{w}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                      </CardContent>
                    </Card>
                  ) : (
                    <Card>
                      <CardContent className="py-10 text-center text-xs text-slate-500">
                        {wf.status === "failed"
                          ? `Workflow failed: ${wf.error_message}`
                          : "Final report will appear once the workflow finishes execution."}
                      </CardContent>
                    </Card>
                  )}
                </TabsContent>
              </Tabs>
            </motion.div>
          )}
        </div>

        {/* Command History Sidebar */}
        <div className="xl:col-span-3 space-y-4">
          <Card>
            <CardHeader className="pb-2 flex flex-row items-center justify-between space-y-0">
              <CardTitle className="flex items-center gap-2 text-sm font-semibold">
                <History className="h-4 w-4 text-slate-500" />
                Command History
              </CardTitle>
              {history.length > 0 && (
                <button
                  type="button"
                  onClick={handleClearHistory}
                  className="text-[11px] text-slate-500 hover:text-rose-600 transition-colors"
                  title="Clear finished history tasks"
                >
                  Clear
                </button>
              )}
            </CardHeader>
            <CardContent className="space-y-2 max-h-[600px] overflow-y-auto">
              {history.length ? (
                history.map((item) => (
                  <div
                    key={item.id}
                    role="button"
                    tabIndex={0}
                    onClick={() => refreshActiveWorkflow(item.id)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") refreshActiveWorkflow(item.id);
                    }}
                    className={`group w-full cursor-pointer text-left rounded-md border p-2.5 text-xs transition-colors ${
                      wf?.id === item.id
                        ? "border-blue-500 bg-blue-50/60 dark:bg-blue-950/40"
                        : "border-slate-200 dark:border-slate-800 hover:bg-slate-50 dark:hover:bg-slate-800/50"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-1 mb-1">
                      <span className="font-mono text-[10px] text-slate-500">{item.workflow_code}</span>
                      <div className="flex items-center gap-1.5">
                        <StatusBadge status={item.status} />
                        <button
                          type="button"
                          onClick={(e) => handleDeleteHistoryItem(e, item.id)}
                          title="Remove from history"
                          className="rounded p-0.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600 dark:hover:bg-rose-950/40 transition-colors"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                    <p className="line-clamp-2 text-slate-800 dark:text-slate-200 font-medium">{item.instruction}</p>
                    <div className="mt-1.5 flex items-center gap-2 text-[10px] text-slate-400">
                      <Clock className="h-3 w-3" />
                      <span>{new Date(item.created_at).toLocaleString()}</span>
                    </div>
                  </div>
                ))
              ) : (
                <p className="text-xs text-slate-500 py-4 text-center">No commands executed yet.</p>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-2 text-sm font-semibold">
                <FileText className="h-4 w-4 text-slate-500" />
                Quick Links
              </CardTitle>
            </CardHeader>
            <CardContent className="grid grid-cols-1 gap-1.5 text-xs">
              <Link href="/approvals" className="rounded border border-slate-200 dark:border-slate-800 px-2.5 py-1.5 hover:bg-slate-50 dark:hover:bg-slate-800">
                Open Approval Center
              </Link>
              <Link href="/agents" className="rounded border border-slate-200 dark:border-slate-800 px-2.5 py-1.5 hover:bg-slate-50 dark:hover:bg-slate-800">
                Inspect 12 Specialized Agents
              </Link>
              <Link href="/workflows/visualizer" className="rounded border border-slate-200 dark:border-slate-800 px-2.5 py-1.5 hover:bg-slate-50 dark:hover:bg-slate-800">
                Open Fullscreen DAG Visualizer
              </Link>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
