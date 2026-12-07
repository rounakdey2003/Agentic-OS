"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Cpu, Lock, RefreshCw, ShieldAlert, ShieldCheck } from "lucide-react";
import { api } from "@/lib/api";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

export default function AuditSecurityPage() {
  const [data, setData] = useState<any | null>(null);

  const load = useCallback(() => {
    api.getAuditOverview(80).then(setData).catch(() => {});
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const summary = data?.summary || {};

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold">Audit &amp; Security Governance Console</h2>
          <p className="text-xs text-slate-500">
            Policy Guardrail Bus decisions, PII redaction logs, prompt-injection blocks, immutable audit trails, and model routing telemetry.
          </p>
        </div>
        <Button size="sm" variant="outline" className="h-8 text-xs" onClick={load}>
          <RefreshCw className="mr-1.5 h-3.5 w-3.5" />Refresh Logs
        </Button>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-6 gap-3">
        {[
          { label: "Audit Events", val: summary.total_audit_logs ?? 0 },
          { label: "Guardrail Blocks", val: summary.guardrail_blocks ?? 0 },
          { label: "PII Redactions", val: summary.pii_redactions ?? 0 },
          { label: "Injection Blocks", val: summary.injection_blocks ?? 0 },
          { label: "Measured Model Calls", val: summary.measured_model_calls ?? 0 },
          { label: "Measured Cost (USD)", val: `$${Number(summary.measured_cost_usd || 0).toFixed(4)}` },
        ].map((c) => (
          <Card key={c.label}>
            <CardContent className="p-3.5">
              <p className="text-[11px] text-slate-500">{c.label}</p>
              <p className="mt-1 text-lg font-semibold">{c.val}</p>
            </CardContent>
          </Card>
        ))}
      </div>

      <Tabs defaultValue="guardrails">
        <TabsList>
          <TabsTrigger value="guardrails">Policy Guardrail Decisions</TabsTrigger>
          <TabsTrigger value="audits">Immutable Audit Trail</TabsTrigger>
          <TabsTrigger value="models">Model Routing &amp; Cost Logs</TabsTrigger>
          <TabsTrigger value="executions">Agent Executions</TabsTrigger>
        </TabsList>

        <TabsContent value="guardrails" className="mt-4">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-2 text-sm font-semibold"><ShieldAlert className="h-4 w-4 text-blue-600" />OPA Policy Guardrail Bus Decisions</CardTitle>
              <CardDescription className="text-xs">Every sensitive tool, PII scan, injection check, and monetary gate recorded deterministically.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2 text-xs">
              {(data?.policy_decisions || []).map((g: any) => (
                <div key={g.id} className="rounded border border-slate-200 dark:border-slate-800 p-2.5 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-semibold">{g.operation}</span>
                      <span className="text-slate-500">by {g.actor_id}</span>
                      {g.pii_detected && <span className="rounded bg-amber-100 text-amber-800 px-1.5 py-0.5 text-[10px]">PII REDACTED</span>}
                      {g.injection_detected && <span className="rounded bg-rose-100 text-rose-800 px-1.5 py-0.5 text-[10px]">INJECTION BLOCKED</span>}
                    </div>
                    <p className="text-[11px] text-slate-500 mt-0.5">
                      Rules: {(g.triggered_rules || []).join(", ") || "Baseline"} · {(g.evidence?.reasons || []).join(" ")}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge status={g.risk_level} />
                    <StatusBadge status={g.decision} />
                  </div>
                </div>
              ))}
              {(data?.policy_decisions || []).length === 0 && <p className="text-slate-500 py-4 text-center">No policy decisions logged yet.</p>}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="audits" className="mt-4">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-2 text-sm font-semibold"><Lock className="h-4 w-4 text-emerald-600" />Immutable Audit Trail</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-xs max-h-[520px] overflow-y-auto">
              {(data?.audit_logs || []).map((a: any) => (
                <div key={a.id} className="rounded border border-slate-200 dark:border-slate-800 p-2.5 flex items-center justify-between gap-2">
                  <div>
                    <p className="font-mono font-semibold">{a.action}</p>
                    <p className="text-[11px] text-slate-500">
                      Actor: {a.actor_type}:{a.actor_id} · Resource: {a.resource_type} ({a.resource_id || "-"})
                    </p>
                  </div>
                  <span className="text-[11px] text-slate-400">{new Date(a.created_at).toLocaleString()}</span>
                </div>
              ))}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="models" className="space-y-4 mt-4">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-2 text-sm font-semibold"><Cpu className="h-4 w-4 text-indigo-600" />Active Model Routing Policies</CardTitle>
            </CardHeader>
            <CardContent className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
              {(data?.routing_policies || []).map((rp: any) => (
                <div key={rp.id} className="rounded border p-3 space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold uppercase">{rp.task_complexity}</span>
                    <StatusBadge status={rp.is_active ? "active" : "disabled"} />
                  </div>
                  <p className="text-slate-500">{rp.name}</p>
                  <p className="font-mono text-blue-600">{rp.preferred_model} ({rp.preferred_provider})</p>
                  <p className="text-[11px] text-slate-400">Max tokens: {rp.max_tokens} · SLA: {rp.latency_sla_ms}ms</p>
                </div>
              ))}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2"><CardTitle className="text-sm font-semibold">Measured Model Invocations</CardTitle></CardHeader>
            <CardContent className="space-y-2 text-xs max-h-96 overflow-y-auto">
              {(data?.model_usage || []).map((m: any) => (
                <div key={m.id} className="rounded border p-2 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="font-mono font-semibold">{m.agent_code} · {m.model_used} ({m.task_complexity})</p>
                    <p className="text-[11px] text-slate-500">{m.routing_reason}</p>
                  </div>
                  <div className="text-right font-mono text-[11px]">
                    <p>{m.total_tokens} tok · {m.execution_time_ms}ms</p>
                    <p className="text-emerald-600">${Number(m.estimated_cost_usd).toFixed(6)}</p>
                  </div>
                </div>
              ))}
              {(data?.model_usage || []).length === 0 && <p className="text-slate-500 text-center py-4">Run any workflow or Executive AI query to record model routing telemetry.</p>}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="executions" className="mt-4">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-2 text-sm font-semibold"><ShieldCheck className="h-4 w-4 text-blue-600" />Agent Execution &amp; Tool Invocation History</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-xs max-h-[480px] overflow-y-auto">
              {(data?.agent_executions || []).map((ex: any) => (
                <div key={ex.id} className="rounded border p-2.5 flex items-center justify-between gap-2">
                  <div>
                    <p className="font-mono font-semibold">{ex.agent_code}</p>
                    <p className="text-[11px] text-slate-500">Tools: {(ex.tools_invoked || []).join(", ") || "internal"} · {ex.duration_ms}ms</p>
                  </div>
                  <StatusBadge status={ex.status} />
                </div>
              ))}
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}
