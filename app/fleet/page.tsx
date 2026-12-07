"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ColumnDef } from "@tanstack/react-table";
import { Plus, UserPlus } from "lucide-react";
import { api } from "@/lib/api";
import { StatusBadge } from "@/components/status-badge";
import { DataTable } from "@/components/data-table";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

export default function FleetPage() {
  const [vehicles, setVehicles] = useState<any[]>([]);
  const [drivers, setDrivers] = useState<any[]>([]);
  const [vehOpen, setVehOpen] = useState(false);
  const [drvOpen, setDrvOpen] = useState(false);
  const [form, setForm] = useState({ registration_no: "", name: "", vehicle_type: "Cargo Van", capacity_units: "35", cost_per_km: "20", home_city: "" });
  const [drvForm, setDrvForm] = useState({ driver_code: "", full_name: "", phone: "", license_number: "", home_city: "", assigned_vehicle_id: "" });

  const load = useCallback(async () => {
    const res = await api.getTransportOverview();
    setVehicles(res.vehicles || []);
    setDrivers(res.drivers || []);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.createVehicle({
      ...form,
      capacity_units: Number(form.capacity_units),
      cost_per_km: Number(form.cost_per_km),
    });
    setVehOpen(false);
    setForm({ registration_no: "", name: "", vehicle_type: "Cargo Van", capacity_units: "35", cost_per_km: "20", home_city: "" });
    load();
  };

  const handleCreateDriver = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.createDriver({
      ...drvForm,
      assigned_vehicle_id: drvForm.assigned_vehicle_id || null,
    });
    setDrvOpen(false);
    setDrvForm({ driver_code: "", full_name: "", phone: "", license_number: "", home_city: "", assigned_vehicle_id: "" });
    load();
  };

  const vehCols: ColumnDef<any>[] = [
    { accessorKey: "registration_no", header: "Registration", cell: ({ row }) => <Link href={`/fleet/${row.original.id}`} className="font-mono text-blue-600 hover:underline">{row.original.registration_no}</Link> },
    { accessorKey: "name", header: "Vehicle" },
    { accessorKey: "vehicle_type", header: "Type" },
    { accessorKey: "capacity_units", header: "Capacity (Units)" },
    { accessorKey: "cost_per_km", header: "Cost/km" },
    { accessorKey: "status", header: "Status", cell: ({ row }) => <StatusBadge status={row.original.status} /> },
  ];

  const drvCols: ColumnDef<any>[] = [
    { accessorKey: "driver_code", header: "Code", cell: ({ row }) => <span className="font-mono">{row.original.driver_code}</span> },
    { accessorKey: "full_name", header: "Driver" },
    { accessorKey: "phone", header: "Phone" },
    { accessorKey: "license_number", header: "License" },
    { accessorKey: "status", header: "Status", cell: ({ row }) => <StatusBadge status={row.original.status} /> },
  ];

  return (
    <div className="space-y-4">
      <div className="flex justify-end gap-2">
        <Dialog open={drvOpen} onOpenChange={setDrvOpen}>
          <DialogTrigger asChild>
            <Button size="sm" variant="outline">
              <UserPlus className="mr-1.5 h-3.5 w-3.5" />
              Add Driver
            </Button>
          </DialogTrigger>
          <DialogContent>
            <DialogHeader><DialogTitle>Register Driver</DialogTitle></DialogHeader>
            <form onSubmit={handleCreateDriver} className="space-y-3 text-sm">
              <div className="grid grid-cols-2 gap-2">
                <div><Label>Driver Code</Label><Input required value={drvForm.driver_code} onChange={(e) => setDrvForm({ ...drvForm, driver_code: e.target.value })} placeholder="DRV-01" className="mt-1" /></div>
                <div><Label>Home City</Label><Input value={drvForm.home_city} onChange={(e) => setDrvForm({ ...drvForm, home_city: e.target.value })} className="mt-1" /></div>
              </div>
              <div><Label>Full Name</Label><Input required value={drvForm.full_name} onChange={(e) => setDrvForm({ ...drvForm, full_name: e.target.value })} className="mt-1" /></div>
              <div className="grid grid-cols-2 gap-2">
                <div><Label>License Number</Label><Input required value={drvForm.license_number} onChange={(e) => setDrvForm({ ...drvForm, license_number: e.target.value })} className="mt-1" /></div>
                <div><Label>Phone</Label><Input value={drvForm.phone} onChange={(e) => setDrvForm({ ...drvForm, phone: e.target.value })} className="mt-1" /></div>
              </div>
              <Button type="submit" className="w-full bg-blue-600 hover:bg-blue-700 text-white">Register Driver</Button>
            </form>
          </DialogContent>
        </Dialog>

        <Dialog open={vehOpen} onOpenChange={setVehOpen}>
          <DialogTrigger asChild>
            <Button size="sm" className="bg-blue-600 hover:bg-blue-700 text-white">
              <Plus className="mr-1.5 h-3.5 w-3.5" />
              Add Vehicle
            </Button>
          </DialogTrigger>
          <DialogContent>
            <DialogHeader><DialogTitle>Register Fleet Vehicle</DialogTitle></DialogHeader>
            <form onSubmit={handleCreate} className="space-y-3 text-sm">
              <div><Label>Registration No</Label><Input required value={form.registration_no} onChange={(e) => setForm({ ...form, registration_no: e.target.value })} className="mt-1" /></div>
              <div><Label>Vehicle Name</Label><Input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="mt-1" /></div>
              <div><Label>Home City</Label><Input value={form.home_city} onChange={(e) => setForm({ ...form, home_city: e.target.value })} className="mt-1" /></div>
              <div className="grid grid-cols-2 gap-2">
                <div><Label>Capacity Units</Label><Input type="number" value={form.capacity_units} onChange={(e) => setForm({ ...form, capacity_units: e.target.value })} className="mt-1" /></div>
                <div><Label>Cost / km</Label><Input type="number" value={form.cost_per_km} onChange={(e) => setForm({ ...form, cost_per_km: e.target.value })} className="mt-1" /></div>
              </div>
              <Button type="submit" className="w-full bg-blue-600 hover:bg-blue-700 text-white">Register Vehicle</Button>
            </form>
          </DialogContent>
        </Dialog>
      </div>

      <Tabs defaultValue="vehicles">
        <TabsList>
          <TabsTrigger value="vehicles">Vehicles ({vehicles.length})</TabsTrigger>
          <TabsTrigger value="drivers">Drivers ({drivers.length})</TabsTrigger>
        </TabsList>
        <TabsContent value="vehicles" className="mt-4"><DataTable data={vehicles} columns={vehCols} searchPlaceholder="Search vehicles..." /></TabsContent>
        <TabsContent value="drivers" className="mt-4"><DataTable data={drivers} columns={drvCols} searchPlaceholder="Search drivers..." /></TabsContent>
      </Tabs>
    </div>
  );
}
