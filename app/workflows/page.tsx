"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ColumnDef } from "@tanstack/react-table";
import { Eye, GitBranch, RotateCcw, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { StatusBadge } from "@/components/status-badge";
import { DataTable } from "@/components/data-table";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

export default function WorkflowsPage() {
  const [items, setItems] = useState<any[]>([]);
  const [statusFilter, setStatusFilter] = useState("all");

  const load = useCallback(async () => {
    const res = await api.getWorkflows({ status: statusFilter });
    setItems(res.items || []);
  }, [statusFilter]);

  useEffect(() => {
    load();
  }, [load]);

  const columns: ColumnDef<any>[] = [
    {
      accessorKey: "workflow_code",
      header: "Workflow ID",
      cell: ({ row }) => <span className="font-mono font-medium">{row.original.workflow_code}</span>,
    },
    {
      accessorKey: "instruction",
      header: "Instruction",
      cell: ({ row }) => <span className="line-clamp-2 max-w-md">{row.original.instruction}</span>,
    },
    {
      accessorKey: "status",
      header: "Status",
      cell: ({ row }) => <StatusBadge status={row.original.status} />,
    },
    {
      accessorKey: "progress_pct",
      header: "Progress",
      cell: ({ row }) => <span>{row.original.progress_pct}%</span>,
    },
    {
      accessorKey: "execution_mode",
      header: "Mode",
      cell: ({ row }) => <span className="font-mono text-[11px] text-slate-500">{row.original.execution_mode}</span>,
    },
    {
      id: "actions",
      header: "Actions",
      cell: ({ row }) => (
        <div className="flex items-center gap-1.5">
          <Link href={`/workflows/${row.original.id}`}>
            <Button variant="outline" size="sm" className="h-7 text-xs">
              <Eye className="mr-1 h-3 w-3" />
              Inspect
            </Button>
          </Link>
          <Button
            variant="outline"
            size="sm"
            className="h-7 px-2 text-xs text-amber-600 hover:bg-amber-50"
            title="Terminate & clear whole process (roll back all records)"
            onClick={async () => {
              await api.terminateAndPurgeWorkflow(row.original.id);
              load();
            }}
          >
            <RotateCcw className="h-3 w-3" />
          </Button>
          <Button
            variant="outline"
            size="sm"
            className="h-7 px-2 text-xs text-rose-600 hover:bg-rose-50"
            title="Delete workflow history"
            onClick={async () => {
              await api.deleteWorkflow(row.original.id);
              load();
            }}
          >
            <Trash2 className="h-3 w-3" />
          </Button>
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Select value={statusFilter} onValueChange={setStatusFilter}>
            <SelectTrigger className="w-44 h-9 bg-white dark:bg-slate-900">
              <SelectValue placeholder="Filter status" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All Statuses</SelectItem>
              <SelectItem value="awaiting_approval">Awaiting Approval</SelectItem>
              <SelectItem value="running">Running</SelectItem>
              <SelectItem value="completed">Completed</SelectItem>
              <SelectItem value="failed">Failed</SelectItem>
              <SelectItem value="cancelled">Cancelled</SelectItem>
            </SelectContent>
          </Select>
        </div>
        <Link href="/workflows/visualizer">
          <Button className="bg-blue-600 hover:bg-blue-700 text-white" size="sm">
            <GitBranch className="mr-1.5 h-3.5 w-3.5" />
            Workflow Visualizer
          </Button>
        </Link>
      </div>

      <DataTable data={items} columns={columns} searchPlaceholder="Search workflows..." />
    </div>
  );
}
