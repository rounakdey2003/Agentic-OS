"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ColumnDef } from "@tanstack/react-table";
import { Plus } from "lucide-react";
import { api } from "@/lib/api";
import { useRealtimeEvents } from "@/hooks/use-realtime-events";
import { StatusBadge } from "@/components/status-badge";
import { DataTable } from "@/components/data-table";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

export default function LogisticsPage() {
  const [deliveries, setDeliveries] = useState<any[]>([]);
  const [shipments, setShipments] = useState<any[]>([]);
  const [customers, setCustomers] = useState<any[]>([]);
  const [warehouses, setWarehouses] = useState<any[]>([]);
  const [statusFilter, setStatusFilter] = useState("all");
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ customer_id: "", warehouse_id: "", product_units: "1", route_zone: "Standard", distance_km: "10" });

  const load = useCallback(async () => {
    const [logRes, custRes, invRes] = await Promise.all([
      api.getLogisticsOverview({ status: statusFilter }),
      api.getCustomers(),
      api.getInventoryOverview(),
    ]);
    setDeliveries(logRes.deliveries || []);
    setShipments(logRes.shipments || []);
    setCustomers(custRes.items || []);
    setWarehouses(invRes.warehouses || []);
    if (!form.customer_id && custRes.items?.[0]) setForm((f) => ({ ...f, customer_id: custRes.items[0].id }));
    if (!form.warehouse_id && invRes.warehouses?.[0]) setForm((f) => ({ ...f, warehouse_id: invRes.warehouses[0].id }));
  }, [statusFilter, form.customer_id, form.warehouse_id]);

  useEffect(() => {
    load();
  }, [load]);

  useRealtimeEvents(() => load());

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.createDelivery({
      customer_id: form.customer_id,
      warehouse_id: form.warehouse_id,
      product_units: Number(form.product_units),
      route_zone: form.route_zone,
      distance_km: Number(form.distance_km),
    });
    setOpen(false);
    load();
  };

  const columns: ColumnDef<any>[] = [
    { accessorKey: "delivery_code", header: "Delivery ID", cell: ({ row }) => <Link href={`/logistics/${row.original.id}`} className="font-mono text-blue-600 hover:underline">{row.original.delivery_code}</Link> },
    { accessorKey: "customer_name", header: "Client" },
    { accessorKey: "warehouse_name", header: "Origin Warehouse" },
    { accessorKey: "route_zone", header: "Route Zone" },
    { accessorKey: "product_units", header: "Units" },
    { accessorKey: "status", header: "Status", cell: ({ row }) => <StatusBadge status={row.original.status} /> },
    {
      accessorKey: "origin_workflow_id",
      header: "Workflow",
      cell: ({ row }) =>
        row.original.origin_workflow_id ? (
          <Link href={`/workflows/${row.original.origin_workflow_id}`} className="text-xs text-blue-600 hover:underline">
            View Origin
          </Link>
        ) : (
          <span className="text-xs text-slate-400">Manual</span>
        ),
    },
  ];

  const shipmentCols: ColumnDef<any>[] = [
    { accessorKey: "shipment_code", header: "Shipment ID", cell: ({ row }) => <span className="font-mono font-medium">{row.original.shipment_code}</span> },
    { accessorKey: "route_summary", header: "Route Summary" },
    { accessorKey: "total_units", header: "Total Units" },
    { accessorKey: "status", header: "Status", cell: ({ row }) => <StatusBadge status={row.original.status} /> },
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Select value={statusFilter} onValueChange={setStatusFilter}>
          <SelectTrigger className="w-44 h-9 bg-white dark:bg-slate-900">
            <SelectValue placeholder="Status" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All Statuses</SelectItem>
            <SelectItem value="pending">Pending</SelectItem>
            <SelectItem value="planned">Planned</SelectItem>
            <SelectItem value="assigned">Assigned</SelectItem>
            <SelectItem value="in_transit">In Transit</SelectItem>
            <SelectItem value="delivered">Delivered</SelectItem>
            <SelectItem value="cancelled">Cancelled</SelectItem>
          </SelectContent>
        </Select>

        <Dialog open={open} onOpenChange={setOpen}>
          <DialogTrigger asChild>
            <Button size="sm" className="bg-blue-600 hover:bg-blue-700 text-white">
              <Plus className="mr-1.5 h-3.5 w-3.5" />
              New Delivery Order
            </Button>
          </DialogTrigger>
          <DialogContent>
            <DialogHeader><DialogTitle>Create Delivery Order</DialogTitle></DialogHeader>
            <form onSubmit={handleCreate} className="space-y-3 text-sm">
              <div>
                <Label>Client</Label>
                <Select value={form.customer_id} onValueChange={(v) => setForm({ ...form, customer_id: v })}>
                  <SelectTrigger className="mt-1"><SelectValue /></SelectTrigger>
                  <SelectContent>{customers.map((c) => <SelectItem key={c.id} value={c.id}>{c.company}</SelectItem>)}</SelectContent>
                </Select>
              </div>
              <div>
                <Label>Origin Warehouse</Label>
                <Select value={form.warehouse_id} onValueChange={(v) => setForm({ ...form, warehouse_id: v })}>
                  <SelectTrigger className="mt-1"><SelectValue /></SelectTrigger>
                  <SelectContent>{warehouses.map((w) => <SelectItem key={w.id} value={w.id}>{w.name}</SelectItem>)}</SelectContent>
                </Select>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div><Label>Units</Label><Input type="number" min={1} value={form.product_units} onChange={(e) => setForm({ ...form, product_units: e.target.value })} className="mt-1" /></div>
                <div><Label>Distance (km)</Label><Input type="number" min={1} value={form.distance_km} onChange={(e) => setForm({ ...form, distance_km: e.target.value })} className="mt-1" /></div>
              </div>
              <div><Label>Route Zone</Label><Input value={form.route_zone} onChange={(e) => setForm({ ...form, route_zone: e.target.value })} className="mt-1" /></div>
              <Button type="submit" className="w-full bg-blue-600 hover:bg-blue-700 text-white">Create Delivery</Button>
            </form>
          </DialogContent>
        </Dialog>
      </div>

      <Tabs defaultValue="deliveries">
        <TabsList>
          <TabsTrigger value="deliveries">Deliveries ({deliveries.length})</TabsTrigger>
          <TabsTrigger value="shipments">Shipments ({shipments.length})</TabsTrigger>
          <Link href="/fleet" className="ml-2 inline-flex items-center rounded-md border border-slate-200 dark:border-slate-700 px-3 py-1 text-xs font-medium hover:bg-slate-50 dark:hover:bg-slate-800">
            Transport &amp; Fleet →
          </Link>
        </TabsList>
        <TabsContent value="deliveries" className="mt-4">
          <DataTable data={deliveries} columns={columns} searchPlaceholder="Search delivery ID, zone, tracking..." />
        </TabsContent>
        <TabsContent value="shipments" className="mt-4">
          <DataTable data={shipments} columns={shipmentCols} searchPlaceholder="Search shipments..." />
        </TabsContent>
      </Tabs>
    </div>
  );
}
