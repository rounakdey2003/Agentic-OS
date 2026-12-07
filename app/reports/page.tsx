"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { FlaskConical, LayoutDashboard } from "lucide-react";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export default function AnalyticsIntelligencePage() {
  const [data, setData] = useState<any | null>(null);

  useEffect(() => {
    api.getReportsSummary("all").then(setData).catch(() => {});
  }, []);

  if (!data) return <div className="py-12 text-center text-sm text-slate-500">Compiling operational analytics &amp; intelligence...</div>;

  const inv = data.inventory_report || [];
  const fleet = data.fleet_report || [];
  const k = data.overview?.kpis || {};
  const charts = data.overview?.charts || {};

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold">Analytics &amp; Business Intelligence</h2>
          <p className="text-xs text-slate-500">Real metrics computed from persisted organizational records, workflows, and agent executions.</p>
        </div>
        <div className="flex items-center gap-2">
          <Link href="/dashboard"><Button size="sm" variant="outline" className="text-xs"><LayoutDashboard className="mr-1.5 h-3.5 w-3.5" />Executive KPI View</Button></Link>
          <Link href="/evaluations"><Button size="sm" className="bg-blue-600 hover:bg-blue-700 text-white text-xs"><FlaskConical className="mr-1.5 h-3.5 w-3.5" />M.Tech Experimental Eval</Button></Link>
        </div>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        {[
          { label: "Workflow Success Rate", val: `${k.workflow_success_rate ?? 100}%` },
          { label: "Operational Efficiency", val: `${k.operational_efficiency ?? 100}%` },
          { label: "Inventory Value", val: Number(k.inventory_value || 0).toLocaleString() },
          { label: "Pending POs", val: k.pending_purchase_orders ?? 0 },
          { label: "Available Staff", val: `${k.available_employees ?? 0} / ${k.total_employees ?? 0}` },
        ].map((item) => (
          <Card key={item.label}>
            <CardContent className="p-3.5">
              <p className="text-[11px] text-slate-500">{item.label}</p>
              <p className="mt-1 text-lg font-semibold">{item.val}</p>
            </CardContent>
          </Card>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader className="pb-2"><CardTitle className="text-sm font-semibold">Revenue vs Expenses</CardTitle></CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.revenue_vs_expenses || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="metric" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="amount" name="Amount" fill="#2563eb" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2"><CardTitle className="text-sm font-semibold">Departmental Workload &amp; Performance</CardTitle></CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.department_performance || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="department" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="avg_workload" name="Avg Workload %" fill="#6366f1" radius={[4, 4, 0, 0]} />
                <Bar dataKey="staff" name="Staff Count" fill="#10b981" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2"><CardTitle className="text-sm font-semibold">Inventory Availability vs Reserved</CardTitle></CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={inv}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="sku" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="available" name="Available" fill="#10b981" radius={[4, 4, 0, 0]} />
                <Bar dataKey="reserved" name="Reserved" fill="#f59e0b" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2"><CardTitle className="text-sm font-semibold">Fleet Capacity &amp; Cost/km</CardTitle></CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={fleet}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="registration_no" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="capacity_units" name="Capacity (Units)" fill="#2563eb" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
