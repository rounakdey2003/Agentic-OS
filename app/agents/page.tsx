"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, Bot, Cpu, Plus, Settings2 } from "lucide-react";
import { api } from "@/lib/api";
import { useRealtimeEvents } from "@/hooks/use-realtime-events";
import { StatusBadge } from "@/components/status-badge";
import { AgentCollaborationGraph } from "@/components/flow-visualizer";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";

export default function AgentStudioPage() {
  const [agents, setAgents] = useState<any[]>([]);
  const [messages, setMessages] = useState<any[]>([]);
  const [createOpen, setCreateOpen] = useState(false);
  const [editAgent, setEditAgent] = useState<any | null>(null);
  const [deptFilter, setDeptFilter] = useState("all");
  const [newForm, setNewForm] = useState({
    code: "",
    name: "",
    department: "Operations",
    responsibility: "",
    routing_tier: "balanced",
    model_name: "gpt-4o-mini",
    system_instructions: "",
  });

  const load = useCallback(async () => {
    try {
      const [agRes, wfRes] = await Promise.all([api.getAgents(), api.getWorkflows()]);
      setAgents(agRes.items || []);
      const wfs = wfRes.items || [];
      if (wfs.length > 0) {
        const detail = await api.getWorkflowDetail(wfs[0].id);
        setMessages(detail.messages || []);
      }
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useRealtimeEvents((ev) => {
    if (ev.event_type.startsWith("agent.") || ev.event_type.startsWith("task.")) {
      load();
    }
  });

  const handleCreateAgent = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.createAgent({
      ...newForm,
      capabilities: ["custom_execution"],
      allowed_tools: ["verify_persisted_records"],
      permissions_scope: ["workflow:read"],
    });
    setCreateOpen(false);
    setNewForm({ code: "", name: "", department: "Operations", responsibility: "", routing_tier: "balanced", model_name: "gpt-4o-mini", system_instructions: "" });
    load();
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editAgent) return;
    await api.updateAgent(editAgent.id, {
      department: editAgent.department,
      routing_tier: editAgent.routing_tier,
      model_name: editAgent.model_name,
      system_instructions: editAgent.system_instructions,
      responsibility: editAgent.responsibility,
    });
    setEditAgent(null);
    load();
  };

  const departments = Array.from(new Set(agents.map((a) => a.department || "Operations")));
  const filtered = deptFilter === "all" ? agents : agents.filter((a) => (a.department || "Operations") === deptFilter);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold">AI Agent Studio ({agents.length} Registered Agents)</h2>
          <p className="text-xs text-slate-500">
            Configure specialized department agents, model routing tiers, tool permissions, and system instructions.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Select value={deptFilter} onValueChange={setDeptFilter}>
            <SelectTrigger className="w-44 h-8 text-xs bg-white dark:bg-slate-900">
              <SelectValue placeholder="Filter Department" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All Departments</SelectItem>
              {departments.map((d) => (
                <SelectItem key={d} value={d}>{d}</SelectItem>
              ))}
            </SelectContent>
          </Select>

          <Dialog open={createOpen} onOpenChange={setCreateOpen}>
            <DialogTrigger asChild>
              <Button size="sm" className="h-8 bg-blue-600 hover:bg-blue-700 text-white text-xs">
                <Plus className="mr-1.5 h-3.5 w-3.5" />
                Deploy New Agent
              </Button>
            </DialogTrigger>
            <DialogContent>
              <DialogHeader><DialogTitle>Deploy Specialized AI Agent</DialogTitle></DialogHeader>
              <form onSubmit={handleCreateAgent} className="space-y-3 text-xs">
                <div className="grid grid-cols-2 gap-2">
                  <div><Label>Agent Code</Label><Input required placeholder="e.g. quality_audit" value={newForm.code} onChange={(e) => setNewForm({ ...newForm, code: e.target.value })} className="mt-1" /></div>
                  <div><Label>Department</Label><Input required value={newForm.department} onChange={(e) => setNewForm({ ...newForm, department: e.target.value })} className="mt-1" /></div>
                </div>
                <div><Label>Display Name</Label><Input required placeholder="Quality Audit Agent" value={newForm.name} onChange={(e) => setNewForm({ ...newForm, name: e.target.value })} className="mt-1" /></div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <Label>Routing Tier</Label>
                    <Select value={newForm.routing_tier} onValueChange={(v) => setNewForm({ ...newForm, routing_tier: v })}>
                      <SelectTrigger className="mt-1"><SelectValue /></SelectTrigger>
                      <SelectContent>
                        <SelectItem value="fast">Fast (Low Cost)</SelectItem>
                        <SelectItem value="balanced">Balanced</SelectItem>
                        <SelectItem value="reasoning">Reasoning (Complex)</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                  <div><Label>Model</Label><Input value={newForm.model_name} onChange={(e) => setNewForm({ ...newForm, model_name: e.target.value })} className="mt-1" /></div>
                </div>
                <div><Label>Responsibility</Label><Textarea required rows={2} value={newForm.responsibility} onChange={(e) => setNewForm({ ...newForm, responsibility: e.target.value })} className="mt-1" /></div>
                <div><Label>System Instructions</Label><Textarea rows={3} value={newForm.system_instructions} onChange={(e) => setNewForm({ ...newForm, system_instructions: e.target.value })} className="mt-1" /></div>
                <Button type="submit" className="w-full bg-blue-600 hover:bg-blue-700 text-white">Register Agent</Button>
              </form>
            </DialogContent>
          </Dialog>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {filtered.map((a) => (
          <Card key={a.id} className="h-full flex flex-col justify-between border-slate-200 dark:border-slate-800">
            <CardHeader className="pb-2">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2 min-w-0">
                  <div className="rounded-md bg-blue-50 dark:bg-blue-950/60 p-2 text-blue-600 shrink-0">
                    <Bot className="h-4 w-4" />
                  </div>
                  <div className="min-w-0">
                    <CardTitle className="text-sm font-semibold truncate">{a.name}</CardTitle>
                    <p className="text-[11px] font-mono text-slate-500 truncate">{a.code} · {a.department || "Operations"}</p>
                  </div>
                </div>
                <StatusBadge status={a.status} />
              </div>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              <p className="text-slate-600 dark:text-slate-400 line-clamp-2">{a.responsibility}</p>
              <div className="flex flex-wrap items-center gap-1.5 text-[10px]">
                <span className="inline-flex items-center gap-1 rounded bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 font-mono">
                  <Cpu className="h-3 w-3 text-blue-500" />
                  {a.routing_tier || "balanced"} · {a.model_name || "gpt-4o-mini"}
                </span>
                <span className="rounded bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5">
                  Tools: {(a.allowed_tools || []).length}
                </span>
              </div>
              {a.current_task && (
                <div className="rounded bg-blue-50/70 dark:bg-blue-950/40 px-2.5 py-1.5 text-blue-800 dark:text-blue-300">
                  Current task: {a.current_task}
                </div>
              )}
              <div className="grid grid-cols-3 gap-2 border-t border-slate-100 dark:border-slate-800 pt-2.5 text-[11px]">
                <div><span className="text-slate-400 block">Runs</span><span className="font-semibold">{a.execution_count}</span></div>
                <div><span className="text-slate-400 block">Success</span><span className="font-semibold text-emerald-600">{a.success_rate}%</span></div>
                <div><span className="text-slate-400 block">Errors</span><span className="font-semibold text-rose-600">{a.error_count}</span></div>
              </div>
              <div className="flex items-center justify-between pt-1">
                <Button variant="outline" size="sm" className="h-7 text-[11px]" onClick={() => setEditAgent({ ...a })}>
                  <Settings2 className="mr-1 h-3 w-3" /> Configure
                </Button>
                <Link href={`/agents/${a.code}`} className="inline-flex items-center gap-1 text-[11px] text-blue-600 font-medium hover:underline">
                  Inspect Telemetry <ArrowRight className="h-3 w-3" />
                </Link>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>

      {editAgent && (
        <Dialog open={Boolean(editAgent)} onOpenChange={(o) => !o && setEditAgent(null)}>
          <DialogContent>
            <DialogHeader><DialogTitle>Configure {editAgent.name}</DialogTitle></DialogHeader>
            <form onSubmit={handleSaveEdit} className="space-y-3 text-xs">
              <div className="grid grid-cols-2 gap-2">
                <div><Label>Department</Label><Input value={editAgent.department || ""} onChange={(e) => setEditAgent({ ...editAgent, department: e.target.value })} className="mt-1" /></div>
                <div>
                  <Label>Routing Tier</Label>
                  <Select value={editAgent.routing_tier || "balanced"} onValueChange={(v) => setEditAgent({ ...editAgent, routing_tier: v })}>
                    <SelectTrigger className="mt-1"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="fast">fast</SelectItem>
                      <SelectItem value="balanced">balanced</SelectItem>
                      <SelectItem value="reasoning">reasoning</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
              </div>
              <div><Label>Preferred Model</Label><Input value={editAgent.model_name || ""} onChange={(e) => setEditAgent({ ...editAgent, model_name: e.target.value })} className="mt-1" /></div>
              <div><Label>Responsibility</Label><Textarea rows={2} value={editAgent.responsibility || ""} onChange={(e) => setEditAgent({ ...editAgent, responsibility: e.target.value })} className="mt-1" /></div>
              <div><Label>System Instructions</Label><Textarea rows={4} value={editAgent.system_instructions || ""} onChange={(e) => setEditAgent({ ...editAgent, system_instructions: e.target.value })} className="mt-1" /></div>
              <Button type="submit" className="w-full bg-blue-600 hover:bg-blue-700 text-white">Save Agent Configuration</Button>
            </form>
          </DialogContent>
        </Dialog>
      )}

      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-sm font-semibold">Agent Collaboration Topology (React Flow)</CardTitle>
          <CardDescription className="text-xs">Live message passing and task handoffs across specialized agents.</CardDescription>
        </CardHeader>
        <CardContent>
          <AgentCollaborationGraph agents={agents} messages={messages} />
        </CardContent>
      </Card>
    </div>
  );
}
