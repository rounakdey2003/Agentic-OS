"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Activity, Bot, CheckSquare, Package, Receipt, Truck, Users } from "lucide-react";
import { api } from "@/lib/api";
import { useRealtimeEvents } from "@/hooks/use-realtime-events";
import { StatusBadge } from "@/components/status-badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const PIE_COLORS = ["#2563eb", "#10b981", "#f59e0b", "#6366f1", "#e11d48"];

export default function ExecutiveDashboardPage() {
  const [data, setData] = useState<any | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await api.getDashboardOverview();
      setData(res);
    } catch {
      // handled gracefully
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useRealtimeEvents(() => {
    load();
  });

  if (!data) {
    return <div className="py-12 text-center text-sm text-slate-500">Loading real-time executive metrics...</div>;
  }

  const k = data.kpis || {};
  const charts = data.charts || {};

  const kpiCards = [
    { label: "Total Orders", value: k.total_orders, icon: Package },
    { label: "Deliveries (Done / Pending)", value: `${k.successful_deliveries} / ${k.pending_deliveries}`, icon: Truck },
    { label: "Active Workflows", value: `${k.active_workflows} (${k.completed_workflows} done)`, icon: Activity },
    { label: "Active Agents", value: `${k.active_agents} / 12`, icon: Bot },
    { label: "Pending Approvals", value: k.pending_approvals, icon: CheckSquare },
    { label: "Settled Revenue", value: `INR ${Number(k.revenue || 0).toLocaleString()}`, icon: Receipt },
    { label: "Expenses (Est / Actual)", value: `INR ${Number(k.estimated_expenses || 0).toLocaleString()} / ${Number(k.actual_expenses || 0).toLocaleString()}`, icon: Receipt },
    { label: "Utilization (Staff / Fleet)", value: `${k.employee_utilization}% / ${k.vehicle_utilization}%`, icon: Users },
  ];

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {kpiCards.map((c) => {
          const Icon = c.icon;
          return (
            <Card key={c.label} className="border-slate-200 dark:border-slate-800">
              <CardContent className="p-4 flex items-start justify-between gap-2">
                <div>
                  <p className="text-xs text-slate-500">{c.label}</p>
                  <p className="mt-1 text-lg font-semibold text-slate-900 dark:text-slate-100">{c.value}</p>
                </div>
                <Icon className="h-4 w-4 text-blue-600 shrink-0 mt-0.5" />
              </CardContent>
            </Card>
          );
        })}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold">Deliveries &amp; Units by Zone</CardTitle>
          </CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.delivery_by_zone || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="zone" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="units" name="Units" fill="#2563eb" radius={[4, 4, 0, 0]} />
                <Bar dataKey="deliveries" name="Deliveries" fill="#10b981" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold">Employee Workload Distribution (%)</CardTitle>
          </CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.employee_workload || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="workload" name="Workload %" fill="#6366f1" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold">Agent Execution Telemetry</CardTitle>
          </CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.agent_performance || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="agent" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="success" name="Succeeded" fill="#10b981" radius={[4, 4, 0, 0]} />
                <Bar dataKey="errors" name="Errors" fill="#e11d48" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold">Expense Breakdown (Actual + Estimated)</CardTitle>
          </CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={charts.expense_breakdown || []}
                  dataKey="amount"
                  nameKey="category"
                  cx="50%"
                  cy="50%"
                  outerRadius={88}
                  label
                >
                  {(charts.expense_breakdown || []).map((_: any, i: number) => (
                    <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-sm font-semibold">Real-Time Activity & Audit Feed</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2 max-h-80 overflow-y-auto">
          {(data.activity_feed || []).slice(0, 14).map((ev: any) => (
            <div
              key={ev.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-slate-100 dark:border-slate-800 px-3 py-2 text-xs"
            >
              <div className="flex items-center gap-2 min-w-0">
                <StatusBadge status={ev.type} />
                <span className="font-mono text-[11px] text-slate-500">{ev.actor}</span>
                <span className="truncate text-slate-800 dark:text-slate-200">{ev.message}</span>
              </div>
              <div className="flex items-center gap-2 text-[11px] text-slate-400">
                {ev.workflow_id && (
                  <Link href={`/workflows/${ev.workflow_id}`} className="text-blue-600 hover:underline">
                    Workflow
                  </Link>
                )}
                <span>{new Date(ev.created_at).toLocaleTimeString()}</span>
              </div>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
