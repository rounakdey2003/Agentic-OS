"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ColumnDef } from "@tanstack/react-table";
import { AlertTriangle, Building2, Plus } from "lucide-react";
import { api } from "@/lib/api";
import { DataTable } from "@/components/data-table";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

export default function InventoryPage() {
  const [items, setItems] = useState<any[]>([]);
  const [warehouses, setWarehouses] = useState<any[]>([]);
  const [valuation, setValuation] = useState<any | null>(null);
  const [whFilter, setWhFilter] = useState("all");
  const [whOpen, setWhOpen] = useState(false);
  const [prodOpen, setProdOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [whForm, setWhForm] = useState({ code: "", name: "", city: "", address: "", capacity_units: "5000" });
  const [form, setForm] = useState({
    sku: "",
    name: "",
    category: "General",
    unit_price: "0",
    initial_quantity: "0",
    reorder_threshold: "20",
    warehouse_id: "",
  });

  const load = useCallback(async () => {
    const [res, valRes] = await Promise.all([
      api.getInventoryOverview({ warehouse_id: whFilter }),
      api.getInventoryValuationForecast().catch(() => null),
    ]);
    setItems(res.items || []);
    setValuation(valRes);
    const whs = res.warehouses || [];
    setWarehouses(whs);
    if (!form.warehouse_id && whs[0]) {
      setForm((f) => ({ ...f, warehouse_id: whs[0].id }));
    }
  }, [whFilter, form.warehouse_id]);

  useEffect(() => {
    load();
  }, [load]);

  const handleCreateWarehouse = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    await api.createWarehouse({
      ...whForm,
      capacity_units: Number(whForm.capacity_units),
    });
    setWhOpen(false);
    setWhForm({ code: "", name: "", city: "", address: "", capacity_units: "5000" });
    load();
  };

  const handleCreateProduct = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await api.createProduct({
        sku: form.sku,
        name: form.name,
        category: form.category,
        unit_price: Number(form.unit_price),
        initial_quantity: Number(form.initial_quantity),
        reorder_threshold: Number(form.reorder_threshold),
        warehouse_id: form.warehouse_id || undefined,
      });
      setProdOpen(false);
      setForm((f) => ({ ...f, sku: "", name: "", unit_price: "0", initial_quantity: "0", reorder_threshold: "20" }));
      load();
    } catch (err: any) {
      setError(err?.message || "Failed to add product.");
    }
  };

  const columns: ColumnDef<any>[] = [
    { accessorKey: "sku", header: "SKU", cell: ({ row }) => <Link href={`/inventory/${row.original.product_id}`} className="font-mono text-blue-600 hover:underline">{row.original.sku}</Link> },
    { accessorKey: "product_name", header: "Product" },
    { accessorKey: "warehouse_name", header: "Warehouse" },
    { accessorKey: "on_hand", header: "On Hand" },
    { accessorKey: "reserved", header: "Reserved" },
    {
      accessorKey: "available",
      header: "Available",
      cell: ({ row }) => (
        <span className={row.original.low_stock ? "font-semibold text-rose-600 inline-flex items-center gap-1" : "font-semibold text-emerald-600"}>
          {row.original.available}
          {row.original.low_stock && <AlertTriangle className="h-3.5 w-3.5" />}
        </span>
      ),
    },
    {
      id: "adjust",
      header: "Quick Restock",
      cell: ({ row }) => (
        <Button
          size="sm"
          variant="outline"
          className="h-7 text-xs"
          onClick={async () => {
            await api.adjustInventory(row.original.inventory_id, 25, "Manual restock +25 units");
            load();
          }}
        >
          +25 Units
        </Button>
      ),
    },
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Select value={whFilter} onValueChange={setWhFilter}>
          <SelectTrigger className="w-60 h-9 bg-white dark:bg-slate-900">
            <SelectValue placeholder="Filter warehouse" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All Warehouses ({warehouses.length})</SelectItem>
            {warehouses.map((w) => (
              <SelectItem key={w.id} value={w.id}>{w.name}</SelectItem>
            ))}
          </SelectContent>
        </Select>

        <div className="flex items-center gap-2">
          <Dialog open={whOpen} onOpenChange={setWhOpen}>
            <DialogTrigger asChild>
              <Button size="sm" variant="outline">
                <Building2 className="mr-1.5 h-3.5 w-3.5" />
                Add Warehouse
              </Button>
            </DialogTrigger>
            <DialogContent>
              <DialogHeader><DialogTitle>Register Warehouse</DialogTitle></DialogHeader>
              <form onSubmit={handleCreateWarehouse} className="space-y-3 text-sm">
                <div className="grid grid-cols-2 gap-2">
                  <div><Label>Code</Label><Input required value={whForm.code} onChange={(e) => setWhForm({ ...whForm, code: e.target.value })} placeholder="WH-01" className="mt-1" /></div>
                  <div><Label>City</Label><Input required value={whForm.city} onChange={(e) => setWhForm({ ...whForm, city: e.target.value })} className="mt-1" /></div>
                </div>
                <div><Label>Warehouse Name</Label><Input required value={whForm.name} onChange={(e) => setWhForm({ ...whForm, name: e.target.value })} className="mt-1" /></div>
                <div><Label>Address</Label><Input value={whForm.address} onChange={(e) => setWhForm({ ...whForm, address: e.target.value })} className="mt-1" /></div>
                <div><Label>Capacity (Units)</Label><Input type="number" value={whForm.capacity_units} onChange={(e) => setWhForm({ ...whForm, capacity_units: e.target.value })} className="mt-1" /></div>
                <Button type="submit" className="w-full bg-blue-600 hover:bg-blue-700 text-white">Save Warehouse</Button>
              </form>
            </DialogContent>
          </Dialog>

          <Dialog open={prodOpen} onOpenChange={setProdOpen}>
            <DialogTrigger asChild>
              <Button size="sm" className="bg-blue-600 hover:bg-blue-700 text-white">
                <Plus className="mr-1.5 h-3.5 w-3.5" />
                Add Product
              </Button>
            </DialogTrigger>
            <DialogContent>
              <DialogHeader><DialogTitle>Create Product &amp; Initial Stock</DialogTitle></DialogHeader>
              <form onSubmit={handleCreateProduct} className="space-y-3 text-sm">
                <div>
                  <Label>Warehouse</Label>
                  <Select value={form.warehouse_id} onValueChange={(v) => setForm({ ...form, warehouse_id: v })}>
                    <SelectTrigger className="mt-1"><SelectValue placeholder="Select warehouse" /></SelectTrigger>
                    <SelectContent>
                      {warehouses.map((w) => (
                        <SelectItem key={w.id} value={w.id}>{w.name} ({w.code})</SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div><Label>SKU</Label><Input required value={form.sku} onChange={(e) => setForm({ ...form, sku: e.target.value })} className="mt-1" /></div>
                <div><Label>Product Name</Label><Input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="mt-1" /></div>
                <div className="grid grid-cols-3 gap-2">
                  <div><Label>Unit Price</Label><Input type="number" step="0.01" value={form.unit_price} onChange={(e) => setForm({ ...form, unit_price: e.target.value })} className="mt-1" /></div>
                  <div><Label>Initial Qty</Label><Input type="number" value={form.initial_quantity} onChange={(e) => setForm({ ...form, initial_quantity: e.target.value })} className="mt-1" /></div>
                  <div><Label>Reorder Min</Label><Input type="number" value={form.reorder_threshold} onChange={(e) => setForm({ ...form, reorder_threshold: e.target.value })} className="mt-1" /></div>
                </div>
                {error && <p className="text-xs text-rose-600">{error}</p>}
                <Button type="submit" className="w-full bg-blue-600 hover:bg-blue-700 text-white">Save Product</Button>
              </form>
            </DialogContent>
          </Dialog>
        </div>
      </div>

      {valuation && (
        <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 px-4 py-3 flex flex-wrap items-center justify-between gap-3 text-xs">
          <span>
            Total Inventory Valuation: <strong className="text-sm">{Number(valuation.total_valuation || 0).toLocaleString()}</strong>
          </span>
          <span className="text-slate-500">
            AI 7-Day Demand Forecast: {(valuation.items || []).filter((i: any) => i.reorder_recommended).length} SKU(s) recommended for reorder
          </span>
        </div>
      )}

      <DataTable data={items} columns={columns} searchPlaceholder="Search SKU or product..." />
    </div>
  );
}
