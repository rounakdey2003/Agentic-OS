"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { api } from "@/lib/api";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export default function DeliveryDetailPage() {
  const params = useParams<{ id: string }>();
  const [data, setData] = useState<any | null>(null);

  const load = useCallback(() => {
    if (!params?.id) return;
    api.getDeliveryDetail(params.id).then(setData);
  }, [params?.id]);

  useEffect(() => {
    load();
  }, [load]);

  if (!data) return <div className="py-12 text-center text-sm text-slate-500">Loading delivery details...</div>;

  const d = data.delivery;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <Link href="/logistics" className="inline-flex items-center gap-1.5 text-xs text-slate-500 hover:text-slate-900">
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Logistics
        </Link>
        <div className="flex items-center gap-2">
          <StatusBadge status={d.status} />
          {d.status !== "delivered" && (
            <Button
              size="sm"
              className="bg-emerald-600 hover:bg-emerald-700 text-white text-xs"
              onClick={async () => {
                await api.updateDeliveryStatus(d.id, "delivered", "Marked delivered with POD verification");
                load();
              }}
            >
              Mark Delivered
            </Button>
          )}
        </div>
      </div>

      <Card>
        <CardHeader><CardTitle className="font-mono text-base">{d.delivery_code} · Tracking {d.tracking_code}</CardTitle></CardHeader>
        <CardContent className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
          <div className="rounded border p-3"><span className="text-slate-500 block">Client</span><span className="font-semibold">{data.customer?.company}</span></div>
          <div className="rounded border p-3"><span className="text-slate-500 block">Warehouse</span><span className="font-semibold">{data.warehouse?.name}</span></div>
          <div className="rounded border p-3"><span className="text-slate-500 block">Units / Distance</span><span className="font-semibold">{d.product_units} units · {d.distance_km} km</span></div>
          <div className="rounded border p-3"><span className="text-slate-500 block">Origin Workflow</span>{d.origin_workflow_id ? <Link href={`/workflows/${d.origin_workflow_id}`} className="text-blue-600 hover:underline font-medium">Open Workflow</Link> : <span>Manual</span>}</div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-2"><CardTitle className="text-sm font-semibold">Assigned Fleet & Staff</CardTitle></CardHeader>
        <CardContent className="space-y-2 text-xs">
          {(data.assignments || []).map((a: any) => (
            <div key={a.id} className="rounded border p-3 flex flex-wrap justify-between gap-2">
              <span>Vehicle: <strong>{a.vehicle || "-"}</strong> ({a.registration_no || "-"})</span>
              <span>Driver: <strong>{a.driver || "-"}</strong></span>
              <span>Coordinator: <strong>{a.employee || "-"}</strong></span>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
