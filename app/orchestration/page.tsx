"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Activity, Database, GitBranch, MessageSquare, RefreshCw, Send, Zap } from "lucide-react";
import { api } from "@/lib/api";
import { useRealtimeEvents } from "@/hooks/use-realtime-events";
import { StatusBadge } from "@/components/status-badge";
import { WorkflowFlowVisualizer } from "@/components/flow-visualizer";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

export default function OrchestrationCenterPage() {
  const [workflows, setWorkflows] = useState<any[]>([]);
  const [selectedWfId, setSelectedWfId] = useState("");
  const [detail, setDetail] = useState<any | null>(null);
  const [events, setEvents] = useState<any[]>([]);
  const [memory, setMemory] = useState<any | null>(null);
  const [evForm, setEvForm] = useState({ source: "new_order", event_type: "order.received", event_key: "", instruction: "" });
  const [evStatus, setEvStatus] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    try {
      const [wfRes, evRes, memRes] = await Promise.all([
        api.getWorkflows(),
        api.getEvents(),
        api.getMemoryLayers(),
      ]);
      const items = wfRes.items || [];
      setWorkflows(items);
      if (!selectedWfId && items.length > 0) {
        setSelectedWfId(items[0].id);
      }
      setEvents(evRes.items || []);
      setMemory(memRes);
    } catch {
      // ignore
    }
  }, [selectedWfId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  useEffect(() => {
    if (!selectedWfId) return;
    api.getWorkflowDetail(selectedWfId).then(setDetail).catch(() => {});
  }, [selectedWfId]);

  useRealtimeEvents(() => {
    loadAll();
    if (selectedWfId) api.getWorkflowDetail(selectedWfId).then(setDetail).catch(() => {});
  });

  const handleIngestEvent = async (e: React.FormEvent) => {
    e.preventDefault();
    setEvStatus(null);
    const res = await api.ingestEvent({
      source: evForm.source,
      event_type: evForm.event_type,
      event_key: evForm.event_key || undefined,
      payload: evForm.instruction ? { auto_execute_instruction: evForm.instruction } : { triggered_by: "orchestration_center" },
      auto_route: true,
    });
    setEvStatus(res.deduplicated ? `Deduplicated existing event (${res.event.event_key})` : `Ingested & ${res.event.status} (${res.event.classification})`);
    setEvForm({ ...evForm, event_key: "", instruction: "" });
    loadAll();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold">Central Orchestration Kernel &amp; Event Bus</h2>
          <p className="text-xs text-slate-500">
            Real-time multi-agent collaboration traces, DAG execution state, Event &amp; Trigger Bus, and 3-layer Memory.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Link href="/workflows/studio"><Button size="sm" variant="outline" className="h-8 text-xs"><GitBranch className="mr-1.5 h-3.5 w-3.5" />Open Studio Builder</Button></Link>
          <Button size="sm" variant="outline" className="h-8 text-xs" onClick={loadAll}><RefreshCw className="mr-1.5 h-3.5 w-3.5" />Refresh</Button>
        </div>
      </div>

      <Tabs defaultValue="collaboration">
        <TabsList>
          <TabsTrigger value="collaboration">Multi-Agent Collaboration</TabsTrigger>
          <TabsTrigger value="events">Event &amp; Trigger Bus ({events.length})</TabsTrigger>
          <TabsTrigger value="memory">3-Layer Memory Subsystem</TabsTrigger>
        </TabsList>

        <TabsContent value="collaboration" className="space-y-4 mt-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <Select value={selectedWfId} onValueChange={setSelectedWfId}>
              <SelectTrigger className="w-96 bg-white dark:bg-slate-900 text-xs">
                <SelectValue placeholder="Select workflow execution to inspect" />
              </SelectTrigger>
              <SelectContent>
                {workflows.map((w) => (
                  <SelectItem key={w.id} value={w.id}>
                    {w.workflow_code} — {w.status} — {w.instruction.slice(0, 48)}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            {detail?.workflow && (
              <div className="flex items-center gap-2">
                <StatusBadge status={detail.workflow.status} />
                <Link href={`/workflows/${detail.workflow.id}`} className="text-xs text-blue-600 hover:underline">Full Trace</Link>
              </div>
            )}
          </div>

          {detail ? (
            <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
              <div className="xl:col-span-8">
                <Card>
                  <CardHeader className="pb-2">
                    <CardTitle className="text-sm font-semibold">Live Execution Graph</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <WorkflowFlowVisualizer tasks={detail.tasks || []} dependencies={detail.dependencies || []} />
                  </CardContent>
                </Card>
              </div>
              <div className="xl:col-span-4 space-y-4">
                <Card>
                  <CardHeader className="pb-2">
                    <CardTitle className="flex items-center gap-2 text-sm font-semibold">
                      <MessageSquare className="h-4 w-4 text-blue-600" />
                      Agent-to-Agent Message Contracts
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="max-h-96 overflow-y-auto space-y-2 text-xs">
                    {(detail.messages || []).map((m: any) => (
                      <div key={m.id} className="rounded border border-slate-200 dark:border-slate-800 p-2">
                        <div className="flex items-center justify-between font-mono text-[11px]">
                          <span className="font-semibold text-blue-600">{m.sender_agent} → {m.recipient_agent}</span>
                          <span className="text-slate-400">{m.message_type}</span>
                        </div>
                        <p className="mt-1 text-[11px] text-slate-500 truncate">
                          {JSON.stringify(m.output_data || m.input_data || {})}
                        </p>
                      </div>
                    ))}
                    {(detail.messages || []).length === 0 && (
                      <p className="text-slate-500">No inter-agent messages recorded for this workflow yet.</p>
                    )}
                  </CardContent>
                </Card>
              </div>
            </div>
          ) : (
            <Card><CardContent className="py-10 text-center text-xs text-slate-500">No workflow executions yet. Submit an instruction in Command Center or run a Studio workflow.</CardContent></Card>
          )}
        </TabsContent>

        <TabsContent value="events" className="space-y-4 mt-4">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-2 text-sm font-semibold"><Zap className="h-4 w-4 text-blue-600" />Ingest Enterprise Event (Deduplication &amp; Auto-Routing)</CardTitle>
              <CardDescription className="text-xs">Simulate webhook, order, purchase order, invoice, or sensor triggers into the persistent Event Bus.</CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleIngestEvent} className="grid grid-cols-1 md:grid-cols-5 gap-2 text-xs">
                <Select value={evForm.source} onValueChange={(v) => setEvForm({ ...evForm, source: v })}>
                  <SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="new_order">new_order</SelectItem>
                    <SelectItem value="purchase_order">purchase_order</SelectItem>
                    <SelectItem value="invoice_upload">invoice_upload</SelectItem>
                    <SelectItem value="delivery_update">delivery_update</SelectItem>
                    <SelectItem value="scheduled_trigger">scheduled_trigger</SelectItem>
                    <SelectItem value="webhook">webhook</SelectItem>
                  </SelectContent>
                </Select>
                <Input required placeholder="Event type (e.g. order.created)" value={evForm.event_type} onChange={(e) => setEvForm({ ...evForm, event_type: e.target.value })} />
                <Input placeholder="Optional Dedup Key" value={evForm.event_key} onChange={(e) => setEvForm({ ...evForm, event_key: e.target.value })} />
                <Input placeholder="Optional Auto-Run Instruction" value={evForm.instruction} onChange={(e) => setEvForm({ ...evForm, instruction: e.target.value })} />
                <Button type="submit" className="bg-blue-600 hover:bg-blue-700 text-white"><Send className="mr-1.5 h-3.5 w-3.5" />Emit Event</Button>
              </form>
              {evStatus && <p className="mt-2 text-xs text-emerald-600 font-medium">{evStatus}</p>}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2"><CardTitle className="text-sm font-semibold">Event Execution History</CardTitle></CardHeader>
            <CardContent className="space-y-2 text-xs">
              {events.map((ev) => (
                <div key={ev.id} className="flex flex-wrap items-center justify-between gap-2 rounded border border-slate-200 dark:border-slate-800 p-2.5">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-semibold">{ev.event_type}</span>
                      <span className="rounded bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 text-[10px]">{ev.source}</span>
                      <span className="rounded bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300 px-1.5 py-0.5 text-[10px]">{ev.classification}</span>
                    </div>
                    <p className="text-[11px] text-slate-500 mt-0.5 font-mono">key: {ev.event_key} · retries: {ev.retry_count}/{ev.max_retries}</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge status={ev.status} />
                    {ev.status === "failed" && (
                      <Button size="sm" variant="outline" className="h-7 text-[11px]" onClick={async () => { await api.retryEvent(ev.id); loadAll(); }}>
                        Retry
                      </Button>
                    )}
                  </div>
                </div>
              ))}
              {events.length === 0 && <p className="text-slate-500 py-4 text-center">No events ingested yet.</p>}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="memory" className="grid grid-cols-1 lg:grid-cols-3 gap-4 mt-4">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-2 text-sm font-semibold"><Activity className="h-4 w-4 text-blue-600" />1. Working Memory</CardTitle>
              <CardDescription className="text-xs">Durable execution checkpoints &amp; state snapshots.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2 text-xs max-h-80 overflow-y-auto">
              {(memory?.working_memory || []).map((c: any) => (
                <div key={c.id} className="rounded border p-2">
                  <p className="font-semibold">#{c.checkpoint_index} · {c.step_name}</p>
                  <p className="text-[11px] font-mono text-slate-400">{c.workflow_id.slice(0, 12)}...</p>
                </div>
              ))}
              {(memory?.working_memory || []).length === 0 && <p className="text-slate-500">No active checkpoints.</p>}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-2 text-sm font-semibold"><Database className="h-4 w-4 text-emerald-600" />2. Episodic Memory</CardTitle>
              <CardDescription className="text-xs">Historical workflow outcomes &amp; lessons learned.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2 text-xs max-h-80 overflow-y-auto">
              {(memory?.episodic_memory || []).map((m: any) => (
                <div key={m.id} className="rounded border p-2">
                  <p className="font-medium">{m.summary}</p>
                  <p className="text-[11px] text-slate-500 mt-1">{(m.lessons_learned || []).join(" · ")}</p>
                </div>
              ))}
              {(memory?.episodic_memory || []).length === 0 && <p className="text-slate-500">No episodic memories recorded yet.</p>}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-2 text-sm font-semibold"><Database className="h-4 w-4 text-indigo-600" />3. Semantic Memory (Vector RAG)</CardTitle>
              <CardDescription className="text-xs">Qdrant + PostgreSQL vector knowledge index.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2 text-xs">
              <div className="rounded border p-3 space-y-1">
                <p><span className="text-slate-400">Indexed Documents:</span> <strong>{memory?.semantic_memory?.documents_count ?? 0}</strong></p>
                <p><span className="text-slate-400">Vector Backend:</span> <strong className="font-mono">{memory?.semantic_memory?.vector_backend?.mode || "local_db_vector_fallback"}</strong></p>
                <p><span className="text-slate-400">Qdrant Connected:</span> <strong>{String(memory?.semantic_memory?.vector_backend?.connected ?? false)}</strong></p>
              </div>
              <Link href="/knowledge"><Button size="sm" variant="outline" className="w-full text-xs">Manage Knowledge Documents</Button></Link>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}
