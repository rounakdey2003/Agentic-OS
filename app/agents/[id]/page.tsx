"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, Bot, Wrench } from "lucide-react";
import { api } from "@/lib/api";
import { StatusBadge } from "@/components/status-badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function AgentDetailPage() {
  const params = useParams<{ id: string }>();
  const [data, setData] = useState<any | null>(null);

  useEffect(() => {
    if (!params?.id) return;
    api.getAgentDetail(params.id).then(setData).catch(() => {});
  }, [params?.id]);

  if (!data) {
    return <div className="py-12 text-center text-sm text-slate-500">Loading agent details...</div>;
  }

  const a = data.agent;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <Link href="/agents" className="inline-flex items-center gap-1.5 text-xs text-slate-500 hover:text-slate-900">
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Agent Control Center
        </Link>
        <StatusBadge status={a.status} />
      </div>

      <Card>
        <CardHeader>
          <div className="flex items-center gap-3">
            <div className="rounded-lg bg-blue-50 dark:bg-blue-950/60 p-2.5 text-blue-600">
              <Bot className="h-5 w-5" />
            </div>
            <div>
              <CardTitle className="text-base font-semibold">{a.name}</CardTitle>
              <CardDescription className="text-xs font-mono">{a.code}</CardDescription>
            </div>
          </div>
        </CardHeader>
        <CardContent className="space-y-4 text-xs">
          <p className="text-slate-700 dark:text-slate-300">{a.responsibility}</p>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="rounded border p-3"><span className="text-slate-500 block">Executions</span><span className="text-base font-semibold">{a.execution_count}</span></div>
            <div className="rounded border p-3"><span className="text-slate-500 block">Success Rate</span><span className="text-base font-semibold text-emerald-600">{a.success_rate}%</span></div>
            <div className="rounded border p-3"><span className="text-slate-500 block">Errors</span><span className="text-base font-semibold text-rose-600">{a.error_count}</span></div>
            <div className="rounded border p-3"><span className="text-slate-500 block">Permissions</span><span className="font-mono text-[11px]">{(a.permissions_scope || []).join(", ")}</span></div>
          </div>
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center gap-2 text-sm font-semibold">
              <Wrench className="h-4 w-4 text-slate-500" />
              Assigned Tools
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-xs">
            {(data.tools || []).map((t: any) => (
              <div key={t.id} className="rounded border border-slate-200 dark:border-slate-800 p-2.5">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-semibold">{t.tool_name}</span>
                  <span className="text-[10px] rounded bg-slate-100 dark:bg-slate-800 px-2 py-0.5">{t.permission_required}</span>
                </div>
                <p className="mt-1 text-slate-500">{t.description}</p>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold">Execution History & Logs</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 max-h-96 overflow-y-auto text-xs">
            {(data.executions || []).length ? (
              data.executions.map((e: any) => (
                <div key={e.id} className="rounded border border-slate-200 dark:border-slate-800 p-2.5 space-y-1">
                  <div className="flex items-center justify-between">
                    <StatusBadge status={e.status} />
                    <span className="text-slate-400">{e.duration_ms}ms</span>
                  </div>
                  <p className="text-slate-700 dark:text-slate-300">{(e.logs || []).join(" ")}</p>
                  {e.error_message && <p className="text-rose-600">{e.error_message}</p>}
                  <Link href={`/workflows/${e.workflow_id}`} className="text-blue-600 hover:underline inline-block">
                    Inspect Workflow
                  </Link>
                </div>
              ))
            ) : (
              <p className="text-slate-500 py-6 text-center">No executions recorded yet.</p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
