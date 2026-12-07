"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ColumnDef } from "@tanstack/react-table";
import { Plus } from "lucide-react";
import { api } from "@/lib/api";
import { StatusBadge } from "@/components/status-badge";
import { DataTable } from "@/components/data-table";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

export default function CustomersPage() {
  const [customers, setCustomers] = useState<any[]>([]);
  const [ext, setExt] = useState<{ leads: any[]; tickets: any[] }>({ leads: [], tickets: [] });
  const [open, setOpen] = useState(false);
  const [leadOpen, setLeadOpen] = useState(false);
  const [form, setForm] = useState({ code: "", name: "", company: "", email: "", phone: "", address: "", city: "", zone: "General" });
  const [leadForm, setLeadForm] = useState({ company: "", contact_name: "", email: "", stage: "qualified", estimated_value: "25000" });

  const load = useCallback(async () => {
    const [res, extRes] = await Promise.all([api.getCustomers(), api.getCrmExtended().catch(() => ({ leads: [], tickets: [] }))]);
    setCustomers(res.items || []);
    setExt(extRes);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.createCustomer(form);
    setOpen(false);
    load();
  };

  const handleCreateLead = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.createLead({ ...leadForm, estimated_value: Number(leadForm.estimated_value) });
    setLeadOpen(false);
    setLeadForm({ company: "", contact_name: "", email: "", stage: "qualified", estimated_value: "25000" });
    load();
  };

  const columns: ColumnDef<any>[] = [
    { accessorKey: "code", header: "Code", cell: ({ row }) => <Link href={`/customers/${row.original.id}`} className="font-mono text-blue-600 hover:underline">{row.original.code}</Link> },
    { accessorKey: "company", header: "Company" },
    { accessorKey: "name", header: "Contact" },
    { accessorKey: "zone", header: "Zone" },
    { accessorKey: "tier", header: "Tier" },
    { accessorKey: "status", header: "Status", cell: ({ row }) => <StatusBadge status={row.original.status} /> },
  ];

  return (
    <div className="space-y-4">
      <div className="flex justify-end gap-2">
        <Dialog open={leadOpen} onOpenChange={setLeadOpen}>
          <DialogTrigger asChild>
            <Button size="sm" variant="outline"><Plus className="mr-1.5 h-3.5 w-3.5" />Add Lead</Button>
          </DialogTrigger>
          <DialogContent>
            <DialogHeader><DialogTitle>Create Sales Pipeline Lead</DialogTitle></DialogHeader>
            <form onSubmit={handleCreateLead} className="space-y-3 text-xs">
              <div><Label>Company</Label><Input required value={leadForm.company} onChange={(e) => setLeadForm({ ...leadForm, company: e.target.value })} className="mt-1" /></div>
              <div><Label>Contact Name</Label><Input required value={leadForm.contact_name} onChange={(e) => setLeadForm({ ...leadForm, contact_name: e.target.value })} className="mt-1" /></div>
              <div className="grid grid-cols-2 gap-2">
                <div><Label>Email</Label><Input type="email" value={leadForm.email} onChange={(e) => setLeadForm({ ...leadForm, email: e.target.value })} className="mt-1" /></div>
                <div><Label>Est. Value</Label><Input type="number" value={leadForm.estimated_value} onChange={(e) => setLeadForm({ ...leadForm, estimated_value: e.target.value })} className="mt-1" /></div>
              </div>
              <Button type="submit" className="w-full bg-blue-600 hover:bg-blue-700 text-white">Save Lead</Button>
            </form>
          </DialogContent>
        </Dialog>

        <Dialog open={open} onOpenChange={setOpen}>
          <DialogTrigger asChild>
            <Button size="sm" className="bg-blue-600 hover:bg-blue-700 text-white">
              <Plus className="mr-1.5 h-3.5 w-3.5" />Add Customer
            </Button>
          </DialogTrigger>
          <DialogContent>
            <DialogHeader><DialogTitle>Add Enterprise Client</DialogTitle></DialogHeader>
            <form onSubmit={handleCreate} className="space-y-3 text-sm">
              <div className="grid grid-cols-2 gap-2">
                <div><Label>Code</Label><Input required value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} placeholder="CL-001" className="mt-1" /></div>
                <div><Label>City</Label><Input value={form.city} onChange={(e) => setForm({ ...form, city: e.target.value })} className="mt-1" /></div>
              </div>
              <div><Label>Zone / Region</Label><Input value={form.zone} onChange={(e) => setForm({ ...form, zone: e.target.value })} className="mt-1" /></div>
              <div><Label>Company</Label><Input required value={form.company} onChange={(e) => setForm({ ...form, company: e.target.value })} className="mt-1" /></div>
              <div><Label>Contact Name</Label><Input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="mt-1" /></div>
              <div><Label>Email</Label><Input required type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} className="mt-1" /></div>
              <div><Label>Address</Label><Input value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} className="mt-1" /></div>
              <Button type="submit" className="w-full bg-blue-600 hover:bg-blue-700 text-white">Save Customer</Button>
            </form>
          </DialogContent>
        </Dialog>
      </div>

      <Tabs defaultValue="customers">
        <TabsList>
          <TabsTrigger value="customers">Customers ({customers.length})</TabsTrigger>
          <TabsTrigger value="leads">Sales Pipeline ({ext.leads.length})</TabsTrigger>
          <TabsTrigger value="tickets">Support Tickets ({ext.tickets.length})</TabsTrigger>
        </TabsList>
        <TabsContent value="customers" className="mt-4"><DataTable data={customers} columns={columns} searchPlaceholder="Search clients or zones..." /></TabsContent>
        <TabsContent value="leads" className="mt-4 grid grid-cols-1 md:grid-cols-3 gap-4">
          {ext.leads.map((l) => (
            <Card key={l.id}>
              <CardContent className="p-4 text-xs space-y-1">
                <div className="flex justify-between"><span className="font-mono text-slate-400">{l.lead_code}</span><StatusBadge status={l.stage} /></div>
                <p className="font-semibold text-sm">{l.company}</p>
                <p className="text-slate-500">{l.contact_name} · {l.email}</p>
                <p className="text-emerald-600 font-semibold">Est. Value: {Number(l.estimated_value).toLocaleString()}</p>
              </CardContent>
            </Card>
          ))}
        </TabsContent>
        <TabsContent value="tickets" className="mt-4 space-y-2">
          {ext.tickets.map((t) => (
            <Card key={t.id}>
              <CardContent className="p-3.5 text-xs flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="font-semibold">{t.ticket_number} — {t.subject}</p>
                  <p className="text-slate-500">{t.customer_name} · Category: {t.category} · Sentiment: <strong>{t.sentiment}</strong></p>
                </div>
                <StatusBadge status={t.status} />
              </CardContent>
            </Card>
          ))}
        </TabsContent>
      </Tabs>
    </div>
  );
}
