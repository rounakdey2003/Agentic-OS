"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { api } from "@/lib/api";
import { StatusBadge } from "@/components/status-badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export default function CustomerDetailPage() {
  const params = useParams<{ id: string }>();
  const [data, setData] = useState<any | null>(null);

  useEffect(() => {
    if (!params?.id) return;
    api.getCustomerDetail(params.id).then(setData);
  }, [params?.id]);

  if (!data) return <div className="py-12 text-center text-sm text-slate-500">Loading client profile...</div>;
  const c = data.customer;

  return (
    <div className="space-y-6">
      <Link href="/customers" className="inline-flex items-center gap-1.5 text-xs text-slate-500 hover:text-slate-900">
        <ArrowLeft className="h-3.5 w-3.5" />
        Back to Customers
      </Link>
      <Card>
        <CardHeader><CardTitle className="text-base">{c.company} ({c.code})</CardTitle></CardHeader>
        <CardContent className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
          <div className="rounded border p-3"><span className="text-slate-500 block">Primary Contact</span><span className="font-semibold">{c.name} · {c.email}</span></div>
          <div className="rounded border p-3"><span className="text-slate-500 block">Location</span><span className="font-semibold">{c.address}</span></div>
          <div className="rounded border p-3"><span className="text-slate-500 block">Zone & Tier</span><span className="font-semibold">{c.zone} · {c.tier}</span></div>
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader className="pb-2"><CardTitle className="text-sm font-semibold">Orders & Deliveries</CardTitle></CardHeader>
          <CardContent className="space-y-2 text-xs">
            {(data.deliveries || []).map((d: any) => (
              <div key={d.id} className="rounded border p-2.5 flex justify-between items-center">
                <Link href={`/logistics/${d.id}`} className="font-mono text-blue-600 hover:underline">{d.delivery_code}</Link>
                <span>{d.product_units} units</span>
                <StatusBadge status={d.status} />
              </div>
            ))}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2"><CardTitle className="text-sm font-semibold">Notification History</CardTitle></CardHeader>
          <CardContent className="space-y-2 text-xs">
            {(data.notifications || []).map((n: any) => (
              <div key={n.id} className="rounded border p-2.5 flex justify-between items-center">
                <div><p className="font-medium">{n.title}</p><p className="text-slate-500">{n.channel}</p></div>
                <StatusBadge status={n.delivery_status} />
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
