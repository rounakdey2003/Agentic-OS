"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  addEdge,
  Background,
  Connection,
  Controls,
  Edge,
  Node,
  ReactFlow,
  useEdgesState,
  useNodesState,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { CheckCircle2, Play, Plus, Save, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

const NODE_TYPES_PALETTE = [
  "Trigger",
  "AI Agent",
  "Business Action",
  "Condition",
  "Approval",
  "Parallel Execution",
  "Delay",
  "Data Transformation",
  "Notification",
  "End",
];

const DEFAULT_NODES: Node[] = [
  { id: "n1", position: { x: 60, y: 120 }, data: { label: "Order Trigger", nodeType: "Trigger", agent_code: "master_orchestrator" } },
  { id: "n2", position: { x: 300, y: 120 }, data: { label: "Inventory Check", nodeType: "AI Agent", agent_code: "inventory", action: "detect_low_stock" } },
  { id: "n3", position: { x: 540, y: 120 }, data: { label: "Compliance Gate", nodeType: "Approval", agent_code: "compliance_policy", threshold: 15000 } },
  { id: "n4", position: { x: 780, y: 120 }, data: { label: "Operation Complete", nodeType: "End", agent_code: "reporting_analytics" } },
];

const DEFAULT_EDGES: Edge[] = [
  { id: "e1-2", source: "n1", target: "n2" },
  { id: "e2-3", source: "n2", target: "n3" },
  { id: "e3-4", source: "n3", target: "n4" },
];

export default function WorkflowAutomationStudioPage() {
  const [definitions, setDefinitions] = useState<any[]>([]);
  const [agents, setAgents] = useState<any[]>([]);
  const [selectedDefId, setSelectedDefId] = useState<string>("new");
  const [name, setName] = useState("Custom Enterprise Automation");
  const [description, setDescription] = useState("Executable multi-agent workflow built in React Flow Studio.");
  const [category, setCategory] = useState("Operations");
  const [triggerType, setTriggerType] = useState("manual");
  const [nodes, setNodes, onNodesChange] = useNodesState<Node>(DEFAULT_NODES);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>(DEFAULT_EDGES);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<{ type: "ok" | "err"; text: string } | null>(null);
  const [lastExec, setLastExec] = useState<any | null>(null);

  const loadStudio = useCallback(async () => {
    try {
      const [defsRes, agRes] = await Promise.all([api.getWorkflowDefinitions(), api.getAgents()]);
      const items = defsRes.items || [];
      setDefinitions(items);
      setAgents(agRes.items || []);
      if (items.length > 0 && selectedDefId === "new") {
        const first = items[0];
        setSelectedDefId(first.id);
        setName(first.name);
        setDescription(first.description || "");
        setCategory(first.category || "Operations");
        setTriggerType(first.trigger_type || "manual");
        setNodes((first.nodes || []).map((n: any) => ({ ...n, data: { ...n.data, label: `${n.data?.nodeType || "Node"}: ${n.data?.label || n.id}` } })));
        setEdges(first.edges || []);
      }
    } catch {
      // ignore
    }
  }, [selectedDefId, setEdges, setNodes]);

  useEffect(() => {
    loadStudio();
  }, [loadStudio]);

  const onConnect = useCallback((params: Connection) => {
    setEdges((eds) => addEdge(params, eds));
  }, [setEdges]);

  const selectDefinition = (id: string) => {
    setSelectedDefId(id);
    setStatusMsg(null);
    if (id === "new") {
      setName("New Enterprise Workflow");
      setDescription("");
      setNodes(DEFAULT_NODES);
      setEdges(DEFAULT_EDGES);
      return;
    }
    const found = definitions.find((d) => d.id === id);
    if (found) {
      setName(found.name);
      setDescription(found.description || "");
      setCategory(found.category || "Operations");
      setTriggerType(found.trigger_type || "manual");
      setNodes(found.nodes || []);
      setEdges(found.edges || []);
    }
  };

  const addPaletteNode = (nodeType: string) => {
    const id = `n${Date.now().toString().slice(-4)}`;
    const newNode: Node = {
      id,
      position: { x: 120 + (nodes.length % 4) * 200, y: 80 + Math.floor(nodes.length / 4) * 110 },
      data: {
        label: nodeType,
        nodeType,
        agent_code: nodeType === "Approval" ? "compliance_policy" : "master_orchestrator",
        action: "",
      },
    };
    setNodes((nds) => [...nds, newNode]);
    setSelectedNodeId(id);
  };

  const selectedNode = nodes.find((n) => n.id === selectedNodeId) || null;

  const updateSelectedNodeData = (patch: Record<string, any>) => {
    if (!selectedNodeId) return;
    setNodes((nds) =>
      nds.map((n) => (n.id === selectedNodeId ? { ...n, data: { ...n.data, ...patch } } : n))
    );
  };

  const handleValidate = async () => {
    setStatusMsg(null);
    const res = await api.validateWorkflowDefinition({ name, description, category, trigger_type: triggerType, nodes, edges });
    setStatusMsg({
      type: res.valid ? "ok" : "err",
      text: res.valid ? `Valid DAG (${res.node_count} nodes, ${res.edge_count} edges)` : res.errors.join("; "),
    });
  };

  const handleSave = async () => {
    setStatusMsg(null);
    try {
      const payload = { name, description, category, trigger_type: triggerType, nodes, edges };
      if (selectedDefId === "new") {
        const res = await api.createWorkflowDefinition(payload);
        setSelectedDefId(res.id);
        setStatusMsg({ type: "ok", text: `Saved workflow '${name}'.` });
      } else {
        const res = await api.updateWorkflowDefinition(selectedDefId, payload);
        setStatusMsg({ type: "ok", text: `Updated workflow (v${res.version}).` });
      }
      const defsRes = await api.getWorkflowDefinitions();
      setDefinitions(defsRes.items || []);
    } catch (err: any) {
      setStatusMsg({ type: "err", text: err?.message || "Save failed." });
    }
  };

  const handleExecute = async () => {
    setStatusMsg(null);
    try {
      let targetId = selectedDefId;
      if (targetId === "new") {
        const created = await api.createWorkflowDefinition({ name, description, category, trigger_type: triggerType, nodes, edges });
        targetId = created.id;
        setSelectedDefId(targetId);
      }
      const execRes = await api.executeWorkflowDefinition(targetId, { initiated_from: "workflow_studio" });
      setLastExec(execRes);
      setStatusMsg({
        type: "ok",
        text: `Executed ${execRes.workflow_code} -> status: ${execRes.status} (${execRes.duration_ms}ms)`,
      });
      loadStudio();
    } catch (err: any) {
      setStatusMsg({ type: "err", text: err?.message || "Execution failed." });
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <Select value={selectedDefId} onValueChange={selectDefinition}>
            <SelectTrigger className="w-72 bg-white dark:bg-slate-900 text-xs">
              <SelectValue placeholder="Choose Saved Workflow" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="new">+ Create New Visual Workflow</SelectItem>
              {definitions.map((d) => (
                <SelectItem key={d.id} value={d.id}>{d.name} (v{d.version})</SelectItem>
              ))}
            </SelectContent>
          </Select>
          <Input value={name} onChange={(e) => setName(e.target.value)} className="w-60 h-9 text-xs bg-white dark:bg-slate-900" placeholder="Workflow Name" />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" variant="outline" className="text-xs" onClick={handleValidate}>
            <CheckCircle2 className="mr-1.5 h-3.5 w-3.5" />Validate DAG
          </Button>
          <Button size="sm" variant="outline" className="text-xs" onClick={handleSave}>
            <Save className="mr-1.5 h-3.5 w-3.5" />Save Workflow
          </Button>
          <Button size="sm" className="bg-blue-600 hover:bg-blue-700 text-white text-xs" onClick={handleExecute}>
            <Play className="mr-1.5 h-3.5 w-3.5" />Execute Workflow
          </Button>
        </div>
      </div>

      {statusMsg && (
        <div className={`rounded-md border px-3 py-2 text-xs ${statusMsg.type === "ok" ? "border-emerald-300 bg-emerald-50 text-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300" : "border-rose-300 bg-rose-50 text-rose-800 dark:bg-rose-950/40 dark:text-rose-300"}`}>
          {statusMsg.text}
        </div>
      )}

      {/* Node Palette */}
      <Card>
        <CardHeader className="py-2.5">
          <CardTitle className="text-xs font-semibold">Node Palette (Click to Add to Canvas)</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-1.5 pb-3">
          {NODE_TYPES_PALETTE.map((nt) => (
            <Button key={nt} size="sm" variant="outline" className="h-7 text-[11px]" onClick={() => addPaletteNode(nt)}>
              <Plus className="mr-1 h-3 w-3 text-blue-600" />{nt}
            </Button>
          ))}
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <div className="xl:col-span-9 h-[480px] rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-hidden">
          <ReactFlow
            nodes={nodes}
            edges={edges}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onConnect={onConnect}
            onNodeClick={(_, n) => setSelectedNodeId(n.id)}
            fitView
          >
            <Background />
            <Controls />
          </ReactFlow>
        </div>

        <div className="xl:col-span-3 space-y-4">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm font-semibold">Node Configuration</CardTitle>
              <CardDescription className="text-xs">Select any node on the canvas to configure agent, action, and conditions.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              {selectedNode ? (
                <>
                  <div>
                    <Label>Node Type</Label>
                    <Input value={String(selectedNode.data?.nodeType || "")} disabled className="mt-1 bg-slate-50 dark:bg-slate-800" />
                  </div>
                  <div>
                    <Label>Node Label</Label>
                    <Input
                      value={String(selectedNode.data?.label || "")}
                      onChange={(e) => updateSelectedNodeData({ label: e.target.value })}
                      className="mt-1"
                    />
                  </div>
                  <div>
                    <Label>Assigned Agent</Label>
                    <Select
                      value={String(selectedNode.data?.agent_code || "master_orchestrator")}
                      onValueChange={(v) => updateSelectedNodeData({ agent_code: v })}
                    >
                      <SelectTrigger className="mt-1"><SelectValue /></SelectTrigger>
                      <SelectContent>
                        {agents.map((a) => (
                          <SelectItem key={a.code} value={a.code}>{a.name}</SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                  <div>
                    <Label>Action / Condition Expression</Label>
                    <Input
                      placeholder="detect_low_stock / balance_workload"
                      value={String(selectedNode.data?.action || selectedNode.data?.condition || "")}
                      onChange={(e) => updateSelectedNodeData({ action: e.target.value, condition: e.target.value })}
                      className="mt-1"
                    />
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    className="w-full text-rose-600"
                    onClick={() => {
                      setNodes((nds) => nds.filter((n) => n.id !== selectedNode.id));
                      setEdges((eds) => eds.filter((e) => e.source !== selectedNode.id && e.target !== selectedNode.id));
                      setSelectedNodeId(null);
                    }}
                  >
                    <Trash2 className="mr-1.5 h-3.5 w-3.5" />Remove Node
                  </Button>
                </>
              ) : (
                <p className="text-slate-500">Click any node in the React Flow canvas to edit its properties or connect edges between handles.</p>
              )}
            </CardContent>
          </Card>

          {lastExec && (
            <Card>
              <CardHeader className="pb-2"><CardTitle className="text-sm font-semibold">Latest Run</CardTitle></CardHeader>
              <CardContent className="text-xs space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-semibold">{lastExec.workflow_code}</span>
                  <StatusBadge status={lastExec.status} />
                </div>
                <p className="text-slate-500">Duration: {lastExec.duration_ms}ms</p>
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
