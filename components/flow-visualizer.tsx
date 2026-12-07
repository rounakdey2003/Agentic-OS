"use client";

import React, { useMemo } from "react";
import {
  Background,
  Controls,
  Edge,
  MarkerType,
  MiniMap,
  Node,
  Position,
  ReactFlow,
} from "@xyflow/react";

const STATUS_STYLE: Record<string, { border: string; bg: string; dot: string }> = {
  completed: { border: "#10b981", bg: "#ecfdf5", dot: "#059669" },
  running: { border: "#2563eb", bg: "#eff6ff", dot: "#2563eb" },
  failed: { border: "#e11d48", bg: "#fff1f2", dot: "#e11d48" },
  blocked: { border: "#d97706", bg: "#fffbeb", dot: "#d97706" },
  pending: { border: "#cbd5e1", bg: "#f8fafc", dot: "#64748b" },
  skipped: { border: "#cbd5e1", bg: "#f1f5f9", dot: "#94a3b8" },
};

export interface WorkflowTaskNodeData {
  id: string;
  task_key: string;
  title: string;
  node_type: string;
  agent_code: string;
  sequence_order: number;
  status: string;
  duration_ms?: number | null;
  input_data?: Record<string, any>;
  output_data?: Record<string, any>;
  error_details?: string | null;
}

export interface WorkflowDependencyEdgeData {
  id: string;
  source_task_id: string;
  target_task_id: string;
  dependency_type: string;
}

export function WorkflowFlowVisualizer({
  tasks,
  dependencies,
  onSelectTask,
}: {
  tasks: WorkflowTaskNodeData[];
  dependencies: WorkflowDependencyEdgeData[];
  onSelectTask?: (task: WorkflowTaskNodeData) => void;
}) {
  const { nodes, edges } = useMemo(() => {
    const taskById = new Map(tasks.map((t) => [t.id, t]));
    const depthMap = new Map<string, number>();

    // Compute topological depth for clean left-to-right DAG layout
    const incoming = new Map<string, string[]>();
    for (const d of dependencies) {
      const list = incoming.get(d.target_task_id) || [];
      list.push(d.source_task_id);
      incoming.set(d.target_task_id, list);
    }

    const computeDepth = (id: string, seen = new Set<string>()): number => {
      if (depthMap.has(id)) return depthMap.get(id)!;
      if (seen.has(id)) return 0;
      seen.add(id);
      const parents = incoming.get(id) || [];
      const depth = parents.length ? Math.max(...parents.map((p) => computeDepth(p, seen) + 1)) : 0;
      depthMap.set(id, depth);
      return depth;
    };
    tasks.forEach((t) => computeDepth(t.id));

    const layerBuckets = new Map<number, WorkflowTaskNodeData[]>();
    tasks.forEach((t) => {
      const d = depthMap.get(t.id) ?? 0;
      const arr = layerBuckets.get(d) || [];
      arr.push(t);
      layerBuckets.set(d, arr);
    });

    const rfNodes: Node[] = [];
    for (const [layer, bucket] of Array.from(layerBuckets.entries()).sort((a, b) => a[0] - b[0])) {
      bucket.forEach((t, idx) => {
        const style = STATUS_STYLE[t.status] || STATUS_STYLE.pending;
        rfNodes.push({
          id: t.id,
          position: { x: layer * 270, y: idx * 118 },
          sourcePosition: Position.Right,
          targetPosition: Position.Left,
          data: {
            label: (
              <div className="text-left min-w-[205px]">
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                    {t.node_type}
                  </span>
                  <span
                    className="inline-block h-2 w-2 rounded-full"
                    style={{ backgroundColor: style.dot }}
                  />
                </div>
                <div className="text-xs font-semibold text-slate-900 leading-snug">{t.title}</div>
                <div className="mt-1.5 flex items-center justify-between text-[11px] text-slate-600">
                  <span className="font-mono">{t.agent_code}</span>
                  <span>{t.duration_ms != null ? `${t.duration_ms}ms` : t.status}</span>
                </div>
              </div>
            ),
          },
          style: {
            borderRadius: 10,
            border: `1.5px solid ${style.border}`,
            backgroundColor: style.bg,
            padding: 10,
            width: 230,
            boxShadow: "0 1px 2px rgba(15, 23, 42, 0.06)",
          },
        });
      });
    }

    const rfEdges: Edge[] = dependencies
      .filter((d) => taskById.has(d.source_task_id) && taskById.has(d.target_task_id))
      .map((d) => {
        const src = taskById.get(d.source_task_id);
        const animated = src?.status === "running";
        return {
          id: d.id,
          source: d.source_task_id,
          target: d.target_task_id,
          animated,
          markerEnd: { type: MarkerType.ArrowClosed, width: 16, height: 16 },
          style: { stroke: src?.status === "completed" ? "#10b981" : "#94a3b8", strokeWidth: 1.5 },
        };
      });

    return { nodes: rfNodes, edges: rfEdges };
  }, [tasks, dependencies]);

  return (
    <div className="h-[520px] w-full rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950 overflow-hidden">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        fitView
        onNodeClick={(_, node) => {
          const found = tasks.find((t) => t.id === node.id);
          if (found && onSelectTask) onSelectTask(found);
        }}
      >
        <Background gap={18} size={1} />
        <MiniMap zoomable pannable />
        <Controls />
      </ReactFlow>
    </div>
  );
}

export function AgentCollaborationGraph({
  agents,
  messages,
}: {
  agents: Array<{ code: string; name: string; status: string }>;
  messages: Array<{ sender_agent: string; recipient_agent: string; message_type: string }>;
}) {
  const { nodes, edges } = useMemo(() => {
    const rfNodes: Node[] = agents.map((a, idx) => {
      const isMaster = a.code === "master_orchestrator";
      const col = isMaster ? 1 : idx % 3;
      const row = isMaster ? 0 : Math.floor(idx / 3) + 1;
      const active = ["working", "thinking", "planning", "waiting_for_approval"].includes(a.status);
      return {
        id: a.code,
        position: { x: col * 270, y: row * 125 },
        data: {
          label: (
            <div className="text-left">
              <div className="text-xs font-semibold text-slate-900">{a.name}</div>
              <div className="text-[11px] font-mono text-slate-500 mt-0.5">{a.code}</div>
              <div className="text-[10px] uppercase mt-1 font-medium text-blue-600">{a.status}</div>
            </div>
          ),
        },
        style: {
          borderRadius: 10,
          border: `1.5px solid ${active ? "#2563eb" : isMaster ? "#0f172a" : "#cbd5e1"}`,
          backgroundColor: active ? "#eff6ff" : "#ffffff",
          padding: 10,
          width: 225,
        },
      };
    });

    const pairSet = new Set<string>();
    const rfEdges: Edge[] = [];
    messages.forEach((m, idx) => {
      const key = `${m.sender_agent}->${m.recipient_agent}`;
      if (pairSet.has(key)) return;
      pairSet.add(key);
      rfEdges.push({
        id: `msg-${idx}`,
        source: m.sender_agent,
        target: m.recipient_agent,
        label: m.message_type,
        animated: true,
        markerEnd: { type: MarkerType.ArrowClosed },
        style: { stroke: "#2563eb", strokeWidth: 1.5 },
      });
    });

    // If no workflow messages exist yet, show hub-and-spoke orchestrator topology
    if (!rfEdges.length) {
      agents
        .filter((a) => a.code !== "master_orchestrator")
        .forEach((a, idx) => {
          rfEdges.push({
            id: `hub-${idx}`,
            source: "master_orchestrator",
            target: a.code,
            markerEnd: { type: MarkerType.ArrowClosed },
            style: { stroke: "#cbd5e1", strokeWidth: 1.2 },
          });
        });
    }

    return { nodes: rfNodes, edges: rfEdges };
  }, [agents, messages]);

  return (
    <div className="h-[460px] w-full rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950 overflow-hidden">
      <ReactFlow nodes={nodes} edges={edges} fitView>
        <Background gap={18} size={1} />
        <Controls />
      </ReactFlow>
    </div>
  );
}
