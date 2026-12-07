"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { api } from "@/lib/api";
import { StatusBadge } from "@/components/status-badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export default function EmployeeDetailPage() {
  const params = useParams<{ id: string }>();
  const [data, setData] = useState<any | null>(null);

  useEffect(() => {
    if (!params?.id) return;
    api.getEmployeeDetail(params.id).then(setData);
  }, [params?.id]);

  if (!data) return <div className="py-12 text-center text-sm text-slate-500">Loading employee...</div>;
  const e = data.employee;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <Link href="/workforce" className="inline-flex items-center gap-1.5 text-xs text-slate-500 hover:text-slate-900">
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Workforce
        </Link>
        <StatusBadge status={e.availability_status} />
      </div>
      <Card>
        <CardHeader><CardTitle className="text-base">{e.full_name} ({e.employee_code})</CardTitle></CardHeader>
        <CardContent className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
          <div className="rounded border p-3"><span className="text-slate-500 block">Department</span><span className="font-semibold">{e.department}</span></div>
          <div className="rounded border p-3"><span className="text-slate-500 block">Role</span><span className="font-semibold">{e.role_title}</span></div>
          <div className="rounded border p-3"><span className="text-slate-500 block">Workload</span><span className="font-semibold">{e.current_workload_pct}%</span></div>
          <div className="rounded border p-3"><span className="text-slate-500 block">Skills</span><span className="font-semibold">{(e.skills || []).join(", ")}</span></div>
        </CardContent>
      </Card>
      <Card>
        <CardHeader className="pb-2"><CardTitle className="text-sm font-semibold">Workflow Allocations</CardTitle></CardHeader>
        <CardContent className="space-y-2 text-xs">
          {(data.assignments || []).length ? (
            data.assignments.map((a: any) => (
              <div key={a.id} className="rounded border p-2.5 flex justify-between">
                <span>{a.role_in_operation} (+{a.workload_pct}% load)</span>
                {a.origin_workflow_id && <Link href={`/workflows/${a.origin_workflow_id}`} className="text-blue-600 hover:underline">Workflow</Link>}
              </div>
            ))
          ) : (
            <p className="text-slate-500">No workflow assignments yet.</p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
