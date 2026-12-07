"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { ColumnDef } from "@tanstack/react-table";
import { api } from "@/lib/api";
import { StatusBadge } from "@/components/status-badge";
import { DataTable } from "@/components/data-table";
import { Card, CardContent } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

export default function JobDashboardPage() {
  const [dash, setDash] = useState<any | null>(null);
  const [workflows, setWorkflows] = useState<any[]>([]);
  const [tasks, setTasks] = useState<any[]>([]);

  useEffect(() => {
    Promise.all([api.getDashboardOverview(), api.getWorkflows(), api.getWorkflowTasks()])
      .then(([d, w, t]) => {
        setDash(d);
        setWorkflows(w.items || []);
        setTasks(t.items || []);
      })
      .catch(() => {});
  }, []);

  const k = dash?.kpis || {};
  const completedTasks = tasks.filter((t) => t.status === "completed").length;
  const completionRate = tasks.length ? ((completedTasks / tasks.length) * 100).toFixed(1) : "100.0";

  const wfCols: ColumnDef<any>[] = [
    { accessorKey: "workflow_code", header: "ID", cell: ({ row }) => <Link href={`/workflows/${row.original.id}`} className="font-mono text-blue-600 hover:underline">{row.original.workflow_code}</Link> },
    { accessorKey: "instruction", header: "Objective", cell: ({ row }) => <span className="line-clamp-1 max-w-md">{row.original.instruction}</span> },
    { accessorKey: "priority", header: "Priority", cell: ({ row }) => <StatusBadge status={row.original.priority} /> },
    { accessorKey: "status", header: "Status", cell: ({ row }) => <StatusBadge status={row.original.status} /> },
    { accessorKey: "duration_ms", header: "Duration", cell: ({ row }) => <span>{row.original.duration_ms ? `${row.original.duration_ms}ms` : "-"}</span> },
  ];

  const taskCols: ColumnDef<any>[] = [
    { accessorKey: "title", header: "Task" },
    { accessorKey: "node_type", header: "Stage" },
    { accessorKey: "agent_code", header: "Agent", cell: ({ row }) => <span className="font-mono text-xs">{row.original.agent_code}</span> },
    { accessorKey: "status", header: "Status", cell: ({ row }) => <StatusBadge status={row.original.status} /> },
    { accessorKey: "duration_ms", header: "Duration", cell: ({ row }) => <span>{row.original.duration_ms ? `${row.original.duration_ms}ms` : "-"}</span> },
  ];

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <Card><CardContent className="p-4"><p className="text-xs text-slate-500">Total Workflows</p><p className="text-xl font-semibold mt-1">{k.total_workflows ?? 0}</p></CardContent></Card>
        <Card><CardContent className="p-4"><p className="text-xs text-slate-500">Active / Pending Approvals</p><p className="text-xl font-semibold mt-1">{k.active_workflows ?? 0} / {k.pending_approvals ?? 0}</p></CardContent></Card>
        <Card><CardContent className="p-4"><p className="text-xs text-slate-500">Task Completion Rate</p><p className="text-xl font-semibold mt-1 text-emerald-600">{completionRate}%</p></CardContent></Card>
        <Card><CardContent className="p-4"><p className="text-xs text-slate-500">Avg Execution Duration</p><p className="text-xl font-semibold mt-1">{k.avg_workflow_duration_ms ?? 0}ms</p></CardContent></Card>
      </div>

      <Tabs defaultValue="workflows">
        <TabsList>
          <TabsTrigger value="workflows">Workflows ({workflows.length})</TabsTrigger>
          <TabsTrigger value="tasks">Agent Tasks ({tasks.length})</TabsTrigger>
        </TabsList>
        <TabsContent value="workflows" className="mt-4">
          <DataTable data={workflows} columns={wfCols} searchPlaceholder="Search workflows..." />
        </TabsContent>
        <TabsContent value="tasks" className="mt-4">
          <DataTable data={tasks} columns={taskCols} searchPlaceholder="Search tasks..." />
        </TabsContent>
      </Tabs>
    </div>
  );
}
