"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { CalendarDays, Plus } from "lucide-react";
import { api } from "@/lib/api";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";

export default function SchedulingPage() {
  const [items, setItems] = useState<any[]>([]);
  const [view, setView] = useState<"day" | "week" | "month">("week");
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({
    title: "",
    schedule_type: "delivery",
    location: "",
    start_time: new Date(Date.now() + 86400000).toISOString().slice(0, 16),
    end_time: new Date(Date.now() + 86400000 + 3 * 3600000).toISOString().slice(0, 16),
  });

  const load = useCallback(async () => {
    const res = await api.getSchedules();
    setItems(res.items || []);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const now = Date.now();
  const cutoffMs = view === "day" ? 86400000 : view === "week" ? 7 * 86400000 : 30 * 86400000;
  const filtered = items.filter((s) => {
    const t = new Date(s.start_time).getTime();
    return Math.abs(t - now) <= cutoffMs;
  });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.createSchedule({
      ...form,
      start_time: new Date(form.start_time).toISOString(),
      end_time: new Date(form.end_time).toISOString(),
    });
    setOpen(false);
    load();
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Tabs value={view} onValueChange={(v) => setView(v as any)}>
          <TabsList>
            <TabsTrigger value="day">Day View</TabsTrigger>
            <TabsTrigger value="week">Week View</TabsTrigger>
            <TabsTrigger value="month">Month View</TabsTrigger>
          </TabsList>
        </Tabs>

        <Dialog open={open} onOpenChange={setOpen}>
          <DialogTrigger asChild>
            <Button size="sm" className="bg-blue-600 hover:bg-blue-700 text-white">
              <Plus className="mr-1.5 h-3.5 w-3.5" />
              Schedule Event
            </Button>
          </DialogTrigger>
          <DialogContent>
            <DialogHeader><DialogTitle>Create Operational Schedule</DialogTitle></DialogHeader>
            <form onSubmit={handleCreate} className="space-y-3 text-sm">
              <div><Label>Title</Label><Input required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} className="mt-1" /></div>
              <div><Label>Location</Label><Input value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} className="mt-1" /></div>
              <div className="grid grid-cols-2 gap-2">
                <div><Label>Start</Label><Input type="datetime-local" value={form.start_time} onChange={(e) => setForm({ ...form, start_time: e.target.value })} className="mt-1" /></div>
                <div><Label>End</Label><Input type="datetime-local" value={form.end_time} onChange={(e) => setForm({ ...form, end_time: e.target.value })} className="mt-1" /></div>
              </div>
              <Button type="submit" className="w-full bg-blue-600 hover:bg-blue-700 text-white">Save Schedule</Button>
            </form>
          </DialogContent>
        </Dialog>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {filtered.length ? (
          filtered.map((s) => (
            <Card key={s.id}>
              <CardHeader className="pb-2">
                <div className="flex items-start justify-between gap-2">
                  <CardTitle className="flex items-center gap-2 text-sm font-semibold">
                    <CalendarDays className="h-4 w-4 text-blue-600 shrink-0" />
                    <span>{s.title}</span>
                  </CardTitle>
                  <StatusBadge status={s.status} />
                </div>
              </CardHeader>
              <CardContent className="text-xs space-y-1.5 text-slate-600 dark:text-slate-400">
                <p>Type: <span className="capitalize font-medium text-slate-800 dark:text-slate-200">{s.schedule_type}</span> · {s.location}</p>
                <p>Start: {new Date(s.start_time).toLocaleString()}</p>
                <p>End: {new Date(s.end_time).toLocaleString()}</p>
                {s.origin_workflow_id && (
                  <Link href={`/workflows/${s.origin_workflow_id}`} className="text-blue-600 hover:underline inline-block pt-1">
                    Originating Workflow
                  </Link>
                )}
              </CardContent>
            </Card>
          ))
        ) : (
          <div className="col-span-full rounded-lg border border-dashed p-10 text-center text-sm text-slate-500">
            No schedules in selected {view} window.
          </div>
        )}
      </div>
    </div>
  );
}
