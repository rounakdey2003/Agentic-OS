"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, Download, Play, RotateCcw, XCircle } from "lucide-react";
import { useRouter } from "next/navigation";
import { api, downloadPdf } from "@/lib/api";
import { useRealtimeEvents } from "@/hooks/use-realtime-events";
import { StatusBadge } from "@/components/status-badge";
import { WorkflowFlowVisualizer, WorkflowTaskNodeData } from "@/components/flow-visualizer";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export default function WorkflowDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const [detail, setDetail] = useState<any | null>(null);
  const [selectedTask, setSelectedTask] = useState<WorkflowTaskNodeData | null>(null);

  const load = useCallback(async () => {
    if (!params?.id) return;
    const res = await api.getWorkflowDetail(params.id);
    setDetail(res);
  }, [params?.id]);

  useEffect(() => {
    load();
  }, [load]);

  useRealtimeEvents((ev) => {
    if (ev.data?.workflow_id === params?.id) load();
  });

  if (!detail) {
    return <div className="py-12 text-center text-sm text-slate-500">Loading workflow details...</div>;
  }

  const wf = detail.workflow;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Link href="/workflows" className="inline-flex items-center gap-1.5 text-xs text-slate-500 hover:text-slate-900">
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Workflows
        </Link>
        <div className="flex items-center gap-2">
          {wf.status === "awaiting_approval" && (
            <Button
              size="sm"
              onClick={async () => {
                await api.executeWorkflow(wf.id);
                load();
              }}
              className="bg-emerald-600 hover:bg-emerald-700 text-white text-xs"
            >
              <Play className="mr-1.5 h-3.5 w-3.5" />
              Authorize & Execute
            </Button>
          )}
          {wf.status !== "completed" && wf.status !== "cancelled" && (
            <Button
              size="sm"
              variant="outline"
              onClick={async () => {
                await api.cancelWorkflow(wf.id);
                load();
              }}
              className="text-xs text-rose-600"
            >
              <XCircle className="mr-1.5 h-3.5 w-3.5" />
              Cancel
            </Button>
          )}
          <Button
            size="sm"
            variant="outline"
            onClick={async () => {
              await api.terminateAndPurgeWorkflow(wf.id);
              router.push("/workflows");
            }}
            className="text-xs text-rose-600 border-rose-200"
          >
            <RotateCcw className="mr-1.5 h-3.5 w-3.5" />
            Terminate &amp; Clear Process
          </Button>
          <Button
            size="sm"
            variant="outline"
            onClick={() => downloadPdf(`/api/v1/workflows/${wf.id}/report/pdf`, `${wf.workflow_code}_report.pdf`)}
            className="text-xs"
          >
            <Download className="mr-1.5 h-3.5 w-3.5" />
            PDF Report
          </Button>
        </div>
      </div>

      <Card>
        <CardHeader className="pb-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="text-base font-semibold font-mono">{wf.workflow_code}</CardTitle>
              <p className="text-xs text-slate-600 dark:text-slate-400 mt-1">{wf.instruction}</p>
            </div>
            <StatusBadge status={wf.status} />
          </div>
        </CardHeader>
        <CardContent className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
          <div className="rounded border p-2.5"><span className="text-slate-500 block">Progress</span><span className="font-semibold">{wf.progress_pct}%</span></div>
          <div className="rounded border p-2.5"><span className="text-slate-500 block">Duration</span><span className="font-semibold">{wf.duration_ms ? `${wf.duration_ms}ms` : "-"}</span></div>
          <div className="rounded border p-2.5"><span className="text-slate-500 block">Checkpoints</span><span className="font-semibold">{(detail.checkpoints || []).length}</span></div>
          <div className="rounded border p-2.5"><span className="text-slate-500 block">Mode</span><span className="font-mono text-[11px]">{wf.execution_mode}</span></div>
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
        <div className="xl:col-span-8">
          <WorkflowFlowVisualizer
            tasks={detail.tasks || []}
            dependencies={detail.dependencies || []}
            onSelectTask={setSelectedTask}
          />
        </div>
        <div className="xl:col-span-4 space-y-4">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm font-semibold">
                {selectedTask ? `Node: ${selectedTask.title}` : "Click a DAG node to inspect"}
              </CardTitle>
            </CardHeader>
            <CardContent className="text-xs space-y-2">
              {selectedTask ? (
                <>
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-slate-500">{selectedTask.agent_code}</span>
                    <StatusBadge status={selectedTask.status} />
                  </div>
                  {selectedTask.error_details && (
                    <div className="rounded bg-rose-50 p-2 text-rose-700">{selectedTask.error_details}</div>
                  )}
                  <div>
                    <span className="font-medium text-slate-500 block mb-1">Output Payload</span>
                    <pre className="max-h-60 overflow-auto rounded bg-slate-100 dark:bg-slate-900 p-2 text-[11px]">
                      {JSON.stringify(selectedTask.output_data || {}, null, 2)}
                    </pre>
                  </div>
                </>
              ) : (
                <p className="text-slate-500">Select any workflow node in the graph to view agent inputs, outputs, duration, and errors.</p>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm font-semibold">Agent Messages ({(detail.messages || []).length})</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 max-h-60 overflow-y-auto text-xs">
              {(detail.messages || []).map((m: any) => (
                <div key={m.id} className="rounded border border-slate-200 dark:border-slate-800 p-2">
                  <div className="font-mono text-[11px] font-medium">
                    {m.sender_agent} → {m.recipient_agent}
                  </div>
                  <div className="text-[10px] text-slate-500">{m.message_type} · {m.correlation_id}</div>
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
