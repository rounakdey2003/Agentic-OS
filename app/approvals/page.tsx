"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { CheckCircle2, ShieldAlert, XCircle } from "lucide-react";
import { api } from "@/lib/api";
import { useRealtimeEvents } from "@/hooks/use-realtime-events";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

export default function ApprovalsPage() {
  const [items, setItems] = useState<any[]>([]);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(async () => {
    const res = await api.getApprovals();
    setItems(res.items || []);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useRealtimeEvents(() => load());

  const decide = async (id: string, decision: "approved" | "rejected" | "changes_requested") => {
    setBusyId(id);
    try {
      await api.decideApproval(id, decision, notes[id] || `Reviewed and marked ${decision}`);
      await load();
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-4">
      {items.length ? (
        items.map((ap) => (
          <Card key={ap.id} className={ap.status === "pending" ? "border-amber-300 dark:border-amber-700" : ""}>
            <CardHeader className="pb-2">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <CardTitle className="flex items-center gap-2 text-sm font-semibold">
                    <ShieldAlert className="h-4 w-4 text-amber-600" />
                    {ap.requested_action}
                  </CardTitle>
                  <CardDescription className="text-xs mt-1">
                    Requested by <span className="font-mono">{ap.requesting_agent}</span> · Policies:{" "}
                    {(ap.policy_requirements || []).join(", ") || "Standard Governance"}
                  </CardDescription>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={ap.risk_level} />
                  <StatusBadge status={ap.status} />
                </div>
              </div>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              <p className="text-slate-700 dark:text-slate-300">{ap.business_reason}</p>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                <div className="rounded border p-2"><span className="text-slate-500 block">Financial Impact</span><span className="font-semibold">INR {Number(ap.financial_impact || 0).toLocaleString()}</span></div>
                <div className="rounded border p-2"><span className="text-slate-500 block">Units</span><span className="font-semibold">{ap.relevant_data?.total_units ?? "-"}</span></div>
                <div className="rounded border p-2"><span className="text-slate-500 block">Clients</span><span className="font-semibold">{ap.relevant_data?.customer_count ?? "-"}</span></div>
                <div className="rounded border p-2"><span className="text-slate-500 block">Workflow</span><Link href={`/workflows/${ap.workflow_id}`} className="text-blue-600 hover:underline font-medium">Inspect Plan</Link></div>
              </div>

              {ap.status === "pending" ? (
                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <Input
                    value={notes[ap.id] || ""}
                    onChange={(e) => setNotes({ ...notes, [ap.id]: e.target.value })}
                    placeholder="Optional audit note..."
                    className="h-8 max-w-xs text-xs"
                  />
                  <Button
                    size="sm"
                    disabled={busyId === ap.id}
                    onClick={() => decide(ap.id, "approved")}
                    className="bg-emerald-600 hover:bg-emerald-700 text-white h-8 text-xs"
                  >
                    <CheckCircle2 className="mr-1.5 h-3.5 w-3.5" />
                    Approve & Execute
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={busyId === ap.id}
                    onClick={() => decide(ap.id, "changes_requested")}
                    className="h-8 text-xs"
                  >
                    Request Changes
                  </Button>
                  <Button
                    size="sm"
                    variant="destructive"
                    disabled={busyId === ap.id}
                    onClick={() => decide(ap.id, "rejected")}
                    className="h-8 text-xs"
                  >
                    <XCircle className="mr-1.5 h-3.5 w-3.5" />
                    Reject
                  </Button>
                </div>
              ) : (
                <p className="text-slate-500">Decision note: {ap.decision_notes || "-"}</p>
              )}
            </CardContent>
          </Card>
        ))
      ) : (
        <Card><CardContent className="py-12 text-center text-sm text-slate-500">No approval requests in queue.</CardContent></Card>
      )}
    </div>
  );
}
