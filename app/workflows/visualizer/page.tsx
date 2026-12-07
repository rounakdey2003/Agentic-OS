"use client";

import React, { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { StatusBadge } from "@/components/status-badge";
import { WorkflowFlowVisualizer, WorkflowTaskNodeData } from "@/components/flow-visualizer";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export default function WorkflowVisualizerPage() {
  const [workflows, setWorkflows] = useState<any[]>([]);
  const [selectedId, setSelectedId] = useState<string>("");
  const [detail, setDetail] = useState<any | null>(null);
  const [selectedTask, setSelectedTask] = useState<WorkflowTaskNodeData | null>(null);

  useEffect(() => {
    api.getWorkflows().then((res) => {
      const items = res.items || [];
      setWorkflows(items);
      if (items.length > 0) setSelectedId(items[0].id);
    });
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    api.getWorkflowDetail(selectedId).then(setDetail);
  }, [selectedId]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Select value={selectedId} onValueChange={setSelectedId}>
          <SelectTrigger className="w-80 bg-white dark:bg-slate-900">
            <SelectValue placeholder="Select a workflow" />
          </SelectTrigger>
          <SelectContent>
            {workflows.map((w) => (
              <SelectItem key={w.id} value={w.id}>
                {w.workflow_code} — {w.status}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        {detail?.workflow && <StatusBadge status={detail.workflow.status} />}
      </div>

      {detail ? (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
          <div className="xl:col-span-9">
            <WorkflowFlowVisualizer
              tasks={detail.tasks || []}
              dependencies={detail.dependencies || []}
              onSelectTask={setSelectedTask}
            />
          </div>
          <div className="xl:col-span-3">
            <Card className="h-full">
              <CardHeader className="pb-2">
                <CardTitle className="text-sm font-semibold">Node Inspector</CardTitle>
              </CardHeader>
              <CardContent className="text-xs space-y-2">
                {selectedTask ? (
                  <>
                    <p className="font-semibold">{selectedTask.title}</p>
                    <p className="font-mono text-slate-500">{selectedTask.agent_code}</p>
                    <StatusBadge status={selectedTask.status} />
                    <pre className="mt-2 max-h-80 overflow-auto rounded bg-slate-100 dark:bg-slate-900 p-2 text-[11px]">
                      {JSON.stringify(selectedTask.output_data || {}, null, 2)}
                    </pre>
                  </>
                ) : (
                  <p className="text-slate-500">Click any node in the workflow DAG to inspect live execution state and outputs.</p>
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      ) : (
        <div className="rounded-lg border border-dashed p-12 text-center text-sm text-slate-500">
          No workflows available yet. Submit an instruction in the AI Command Center to visualize it here.
        </div>
      )}
    </div>
  );
}
