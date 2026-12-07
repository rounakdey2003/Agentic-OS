"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { api } from "@/lib/api";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export default function VehicleDetailPage() {
  const params = useParams<{ id: string }>();
  const [data, setData] = useState<any | null>(null);

  const load = useCallback(() => {
    if (!params?.id) return;
    api.getVehicleDetail(params.id).then(setData);
  }, [params?.id]);

  useEffect(() => {
    load();
  }, [load]);

  if (!data) return <div className="py-12 text-center text-sm text-slate-500">Loading vehicle...</div>;
  const v = data.vehicle;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <Link href="/fleet" className="inline-flex items-center gap-1.5 text-xs text-slate-500 hover:text-slate-900">
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Fleet
        </Link>
        <div className="flex items-center gap-2">
          <StatusBadge status={v.status} />
          {v.status !== "available" && (
            <Button
              size="sm"
              variant="outline"
              onClick={async () => {
                await api.updateVehicle(v.id, { status: "available" });
                load();
              }}
            >
              Mark Available
            </Button>
          )}
        </div>
      </div>

      <Card>
        <CardHeader><CardTitle className="text-base">{v.name} · {v.registration_no}</CardTitle></CardHeader>
        <CardContent className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
          <div className="rounded border p-3"><span className="text-slate-500 block">Type</span><span className="font-semibold">{v.vehicle_type}</span></div>
          <div className="rounded border p-3"><span className="text-slate-500 block">Capacity</span><span className="font-semibold">{v.capacity_units} units / {v.capacity_kg} kg</span></div>
          <div className="rounded border p-3"><span className="text-slate-500 block">Rate</span><span className="font-semibold">INR {v.cost_per_km}/km</span></div>
          <div className="rounded border p-3"><span className="text-slate-500 block">Fuel</span><span className="font-semibold">{v.fuel_type}</span></div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-2"><CardTitle className="text-sm font-semibold">Route Assignments</CardTitle></CardHeader>
        <CardContent className="space-y-2 text-xs">
          {(data.assignments || []).length ? (
            data.assignments.map((a: any) => (
              <div key={a.id} className="rounded border p-2.5 flex flex-wrap justify-between gap-2">
                <span className="font-medium">{a.route_name} ({a.allocated_units} units)</span>
                <span>Est. INR {a.estimated_cost}</span>
                {a.origin_workflow_id && <Link href={`/workflows/${a.origin_workflow_id}`} className="text-blue-600 hover:underline">Workflow</Link>}
              </div>
            ))
          ) : (
            <p className="text-slate-500">No route assignments recorded.</p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
