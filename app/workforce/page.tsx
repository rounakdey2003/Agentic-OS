"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ColumnDef } from "@tanstack/react-table";
import { Plus } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "@/lib/api";
import { StatusBadge } from "@/components/status-badge";
import { DataTable } from "@/components/data-table";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

export default function WorkforcePage() {
  const [employees, setEmployees] = useState<any[]>([]);
  const [ext, setExt] = useState<{ leaves: any[]; tasks: any[] }>({ leaves: [], tasks: [] });
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ employee_code: "", full_name: "", email: "", department: "Logistics", role_title: "Dispatch Coordinator" });

  const load = useCallback(async () => {
    const [res, extRes] = await Promise.all([api.getEmployeesOverview(), api.getWorkforceExtended().catch(() => ({ leaves: [], tasks: [] }))]);
    setEmployees(res.employees || []);
    setExt(extRes);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.createEmployee({ ...form, skills: ["dispatch", "coordination"] });
    setOpen(false);
    load();
  };

  const columns: ColumnDef<any>[] = [
    { accessorKey: "employee_code", header: "Code", cell: ({ row }) => <Link href={`/workforce/${row.original.id}`} className="font-mono text-blue-600 hover:underline">{row.original.employee_code}</Link> },
    { accessorKey: "full_name", header: "Name" },
    { accessorKey: "department", header: "Department" },
    { accessorKey: "role_title", header: "Role" },
    { accessorKey: "current_workload_pct", header: "Workload", cell: ({ row }) => <span>{row.original.current_workload_pct}%</span> },
    { accessorKey: "availability_status", header: "Status", cell: ({ row }) => <StatusBadge status={row.original.availability_status} /> },
  ];

  return (
    <div className="space-y-6">
      <div className="flex justify-end">
        <Dialog open={open} onOpenChange={setOpen}>
          <DialogTrigger asChild>
            <Button size="sm" className="bg-blue-600 hover:bg-blue-700 text-white">
              <Plus className="mr-1.5 h-3.5 w-3.5" />Add Employee
            </Button>
          </DialogTrigger>
          <DialogContent>
            <DialogHeader><DialogTitle>Add Employee</DialogTitle></DialogHeader>
            <form onSubmit={handleCreate} className="space-y-3 text-sm">
              <div><Label>Employee Code</Label><Input required value={form.employee_code} onChange={(e) => setForm({ ...form, employee_code: e.target.value })} placeholder="EMP-120" className="mt-1" /></div>
              <div><Label>Full Name</Label><Input required value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} className="mt-1" /></div>
              <div><Label>Email</Label><Input required type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} className="mt-1" /></div>
              <div className="grid grid-cols-2 gap-2">
                <div><Label>Department</Label><Input value={form.department} onChange={(e) => setForm({ ...form, department: e.target.value })} className="mt-1" /></div>
                <div><Label>Role</Label><Input value={form.role_title} onChange={(e) => setForm({ ...form, role_title: e.target.value })} className="mt-1" /></div>
              </div>
              <Button type="submit" className="w-full bg-blue-600 hover:bg-blue-700 text-white">Save Employee</Button>
            </form>
          </DialogContent>
        </Dialog>
      </div>

      <Card>
        <CardHeader className="pb-2"><CardTitle className="text-sm font-semibold">Workforce Utilization (%)</CardTitle></CardHeader>
        <CardContent className="h-60">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={employees.map((e) => ({ name: e.full_name.split(" ")[0], workload: e.current_workload_pct }))}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="name" tick={{ fontSize: 11 }} />
              <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
              <Tooltip />
              <Bar dataKey="workload" fill="#2563eb" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>

      <Tabs defaultValue="directory">
        <TabsList>
          <TabsTrigger value="directory">Employee Directory ({employees.length})</TabsTrigger>
          <TabsTrigger value="tasks">Operational Tasks ({ext.tasks.length})</TabsTrigger>
          <TabsTrigger value="leaves">Leave Records ({ext.leaves.length})</TabsTrigger>
        </TabsList>
        <TabsContent value="directory" className="mt-4"><DataTable data={employees} columns={columns} searchPlaceholder="Search employees..." /></TabsContent>
        <TabsContent value="tasks" className="mt-4 space-y-2">
          {ext.tasks.map((t) => (
            <Card key={t.id}>
              <CardContent className="p-3.5 text-xs flex items-center justify-between gap-2">
                <div>
                  <p className="font-semibold">{t.title}</p>
                  <p className="text-slate-500">{t.department} · Assigned: {t.assigned_employee_name} · Priority: {t.priority}</p>
                </div>
                <StatusBadge status={t.status} />
              </CardContent>
            </Card>
          ))}
        </TabsContent>
        <TabsContent value="leaves" className="mt-4 space-y-2">
          {ext.leaves.map((lv) => (
            <Card key={lv.id}>
              <CardContent className="p-3.5 text-xs flex items-center justify-between gap-2">
                <div>
                  <p className="font-semibold">{lv.employee_name} — {lv.leave_type} Leave</p>
                  <p className="text-slate-500">{new Date(lv.start_date).toLocaleDateString()} to {new Date(lv.end_date).toLocaleDateString()} · {lv.reason}</p>
                </div>
                <StatusBadge status={lv.status} />
              </CardContent>
            </Card>
          ))}
        </TabsContent>
      </Tabs>
    </div>
  );
}
