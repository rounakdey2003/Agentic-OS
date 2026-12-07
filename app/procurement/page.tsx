"use client";

import React, { useCallback, useEffect, useState } from "react";
import { ColumnDef } from "@tanstack/react-table";
import { AlertTriangle, Plus } from "lucide-react";
import { api } from "@/lib/api";
import { StatusBadge } from "@/components/status-badge";
import { DataTable } from "@/components/data-table";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

export default function ProcurementPage() {
  const [data, setData] = useState<any | null>(null);
  const [supOpen, setSupOpen] = useState(false);
  const [supForm, setSupForm] = useState({ code: "", name: "", contact_email: "", phone: "", city: "", lead_time_days: "3" });

  const load = useCallback(async () => {
    const res = await api.getProcurementOverview();
    setData(res);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleAddSupplier = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.createSupplier({
      ...supForm,
      lead_time_days: Number(supForm.lead_time_days),
    });
    setSupOpen(false);
    setSupForm({ code: "", name: "", contact_email: "", phone: "", city: "", lead_time_days: "3" });
    load();
  };

  const prCols: ColumnDef<any>[] = [
    { accessorKey: "request_number", header: "Request #", cell: ({ row }) => <span className="font-mono">{row.original.request_number}</span> },
    { accessorKey: "product_name", header: "Product" },
    { accessorKey: "quantity", header: "Qty" },
    { accessorKey: "estimated_cost", header: "Est. Cost", cell: ({ row }) => <span>{Number(row.original.estimated_cost).toLocaleString()}</span> },
    { accessorKey: "approval_status", header: "Status", cell: ({ row }) => <StatusBadge status={row.original.approval_status} /> },
    {
      id: "convert",
      header: "Action",
      cell: ({ row }) =>
        row.original.approval_status !== "converted" ? (
          <Button
            size="sm"
            variant="outline"
            className="h-7 text-xs"
            onClick={async () => {
              await api.convertPrToPo(row.original.id);
              load();
            }}
          >
            Issue PO
          </Button>
        ) : (
          <span className="text-xs text-emerald-600">PO Issued</span>
        ),
    },
  ];

  const poCols: ColumnDef<any>[] = [
    { accessorKey: "po_number", header: "PO #", cell: ({ row }) => <span className="font-mono">{row.original.po_number}</span> },
    { accessorKey: "product_name", header: "Product" },
    { accessorKey: "supplier_name", header: "Supplier" },
    { accessorKey: "quantity", header: "Qty" },
    { accessorKey: "total_cost", header: "Cost", cell: ({ row }) => <span>{Number(row.original.total_cost).toLocaleString()}</span> },
    { accessorKey: "status", header: "Status", cell: ({ row }) => <StatusBadge status={row.original.status} /> },
  ];

  const supCols: ColumnDef<any>[] = [
    { accessorKey: "code", header: "Code", cell: ({ row }) => <span className="font-mono">{row.original.code}</span> },
    { accessorKey: "name", header: "Supplier" },
    { accessorKey: "city", header: "City" },
    { accessorKey: "lead_time_days", header: "Lead Time (d)" },
    { accessorKey: "rating", header: "Rating" },
  ];

  return (
    <div className="space-y-6">
      <div className="flex justify-end">
        <Dialog open={supOpen} onOpenChange={setSupOpen}>
          <DialogTrigger asChild>
            <Button size="sm" className="bg-blue-600 hover:bg-blue-700 text-white">
              <Plus className="mr-1.5 h-3.5 w-3.5" />
              Add Supplier
            </Button>
          </DialogTrigger>
          <DialogContent>
            <DialogHeader><DialogTitle>Register Supplier</DialogTitle></DialogHeader>
            <form onSubmit={handleAddSupplier} className="space-y-3 text-sm">
              <div className="grid grid-cols-2 gap-2">
                <div><Label>Supplier Code</Label><Input required value={supForm.code} onChange={(e) => setSupForm({ ...supForm, code: e.target.value })} placeholder="SUP-01" className="mt-1" /></div>
                <div><Label>City</Label><Input value={supForm.city} onChange={(e) => setSupForm({ ...supForm, city: e.target.value })} className="mt-1" /></div>
              </div>
              <div><Label>Supplier Name</Label><Input required value={supForm.name} onChange={(e) => setSupForm({ ...supForm, name: e.target.value })} className="mt-1" /></div>
              <div className="grid grid-cols-2 gap-2">
                <div><Label>Email</Label><Input type="email" value={supForm.contact_email} onChange={(e) => setSupForm({ ...supForm, contact_email: e.target.value })} className="mt-1" /></div>
                <div><Label>Lead Time (days)</Label><Input type="number" min={1} value={supForm.lead_time_days} onChange={(e) => setSupForm({ ...supForm, lead_time_days: e.target.value })} className="mt-1" /></div>
              </div>
              <Button type="submit" className="w-full bg-blue-600 hover:bg-blue-700 text-white">Save Supplier</Button>
            </form>
          </DialogContent>
        </Dialog>
      </div>

      {(data?.low_stock_recommendations || []).length > 0 && (
        <Card className="border-amber-200 dark:border-amber-800 bg-amber-50/60 dark:bg-amber-950/30">
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center gap-2 text-sm font-semibold text-amber-900 dark:text-amber-200">
              <AlertTriangle className="h-4 w-4 text-amber-600" />
              Low-Stock Replenishment Recommendations
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-xs">
            {data.low_stock_recommendations.map((rec: any, i: number) => (
              <div key={i} className="flex flex-wrap items-center justify-between gap-2 rounded bg-white dark:bg-slate-900 p-2.5 border">
                <span>
                  <strong>{rec.product_name}</strong> ({rec.sku}) — Available: {rec.available} / Threshold: {rec.min_stock_level}
                </span>
                <Button
                  size="sm"
                  className="bg-blue-600 hover:bg-blue-700 text-white h-7 text-xs"
                  onClick={async () => {
                    await api.createPurchaseRequest({
                      product_id: rec.product_id,
                      warehouse_id: rec.warehouse_id,
                      quantity: rec.recommended_order_qty,
                      reason: `Low-stock replenishment recommendation (${rec.available} < ${rec.min_stock_level})`,
                    });
                    load();
                  }}
                >
                  Create PR ({rec.recommended_order_qty} units)
                </Button>
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      <Tabs defaultValue="requests">
        <TabsList>
          <TabsTrigger value="requests">Purchase Requests ({(data?.purchase_requests || []).length})</TabsTrigger>
          <TabsTrigger value="orders">Purchase Orders ({(data?.purchase_orders || []).length})</TabsTrigger>
          <TabsTrigger value="suppliers">Suppliers ({(data?.suppliers || []).length})</TabsTrigger>
        </TabsList>
        <TabsContent value="requests" className="mt-4"><DataTable data={data?.purchase_requests || []} columns={prCols} searchPlaceholder="Search PRs..." /></TabsContent>
        <TabsContent value="orders" className="mt-4"><DataTable data={data?.purchase_orders || []} columns={poCols} searchPlaceholder="Search POs..." /></TabsContent>
        <TabsContent value="suppliers" className="mt-4"><DataTable data={data?.suppliers || []} columns={supCols} searchPlaceholder="Search suppliers..." /></TabsContent>
      </Tabs>
    </div>
  );
}
