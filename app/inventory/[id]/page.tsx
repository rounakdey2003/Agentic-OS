"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { api } from "@/lib/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export default function ProductDetailPage() {
  const params = useParams<{ id: string }>();
  const [data, setData] = useState<any | null>(null);

  useEffect(() => {
    if (!params?.id) return;
    api.getProductDetail(params.id).then(setData);
  }, [params?.id]);

  if (!data) return <div className="py-12 text-center text-sm text-slate-500">Loading product...</div>;

  const p = data.product;

  return (
    <div className="space-y-6">
      <Link href="/inventory" className="inline-flex items-center gap-1.5 text-xs text-slate-500 hover:text-slate-900">
        <ArrowLeft className="h-3.5 w-3.5" />
        Back to Inventory
      </Link>

      <Card>
        <CardHeader><CardTitle className="text-base">{p.name} ({p.sku})</CardTitle></CardHeader>
        <CardContent className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
          <div className="rounded border p-3"><span className="text-slate-500 block">Category</span><span className="font-semibold">{p.category}</span></div>
          <div className="rounded border p-3"><span className="text-slate-500 block">Unit Price</span><span className="font-semibold">INR {p.unit_price.toLocaleString()}</span></div>
          <div className="rounded border p-3"><span className="text-slate-500 block">Weight</span><span className="font-semibold">{p.unit_weight_kg} kg</span></div>
          <div className="rounded border p-3"><span className="text-slate-500 block">Reorder Threshold</span><span className="font-semibold">{p.reorder_threshold} units</span></div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-2"><CardTitle className="text-sm font-semibold">Stock Movements Audit</CardTitle></CardHeader>
        <CardContent className="space-y-2 text-xs">
          {(data.movements || []).map((m: any) => (
            <div key={m.id} className="rounded border p-2.5 flex justify-between gap-2">
              <span className="font-medium capitalize">{m.movement_type} · {m.quantity} units</span>
              <span className="text-slate-500">{m.notes}</span>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
