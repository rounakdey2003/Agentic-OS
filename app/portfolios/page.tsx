"use client";

import { useEffect, useState } from "react";
import { Briefcase, FileCheck2, Layers, RefreshCw, ServerCog, ShieldAlert, UserPlus } from "lucide-react";

import { api } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export default function PortfoliosPage() {
  const [tab, setTab] = useState<"itsm" | "clm" | "onboarding" | "refunds">("itsm");
  const [incidents, setIncidents] = useState<any[]>([]);
  const [contracts, setContracts] = useState<any[]>([]);
  const [onboardings, setOnboardings] = useState<any[]>([]);
  const [message, setMessage] = useState<string>("");

  // W2 ITSM form
  const [incTitle, setIncTitle] = useState("");
  const [incDesc, setIncDesc] = useState("");
  const [incSeverity, setIncSeverity] = useState("P2");
  const [incSys, setIncSys] = useState("Okta SSO");

  // W6 CLM form
  const [clmTitle, setClmTitle] = useState("");
  const [clmCounterparty, setClmCounterparty] = useState("");
  const [clmValue, setClmValue] = useState("35000");
  const [clmClause, setClmClause] = useState("");

  // W4 Onboarding form
  const [obName, setObName] = useState("");
  const [obEmail, setObEmail] = useState("");
  const [obDept, setObDept] = useState("Operations");
  const [obRole, setObRole] = useState("Operations Specialist");
  const [obPriv, setObPriv] = useState(false);

  // W5 Refund form
  const [refEmail, setRefEmail] = useState("");
  const [refAmount, setRefAmount] = useState("1250");
  const [refReason, setRefReason] = useState("");

  const refresh = async () => {
    const [incRes, clmRes, obRes] = await Promise.all([
      api.getItsmIncidents().catch(() => ({ items: [] })),
      api.getClmContracts().catch(() => ({ items: [] })),
      api.getOnboardings().catch(() => ({ items: [] })),
    ]);
    setIncidents(incRes.items || []);
    setContracts(clmRes.items || []);
    setOnboardings(obRes.items || []);
  };

  useEffect(() => {
    refresh();
  }, []);

  const submitIncident = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!incTitle.trim()) return;
    const res = await api.createItsmIncident({
      title: incTitle,
      description: incDesc,
      severity: incSeverity,
      affected_system: incSys,
    });
    setMessage(`W2 ITSM ${res.ticket_number}: ${res.decision_label} (Risk R=${res.risk_score}) — ${res.remediation_plan}`);
    setIncTitle("");
    setIncDesc("");
    await refresh();
  };

  const submitContract = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!clmTitle.trim() || !clmCounterparty.trim()) return;
    const res = await api.createClmContract({
      title: clmTitle,
      counterparty: clmCounterparty,
      contract_value: Number(clmValue) || 0,
      clause_text: clmClause,
    });
    setMessage(`W6 CLM ${res.contract_number}: ${res.compliance_status} (${res.risk_level} risk, R=${res.risk_score})`);
    setClmTitle("");
    setClmCounterparty("");
    setClmClause("");
    await refresh();
  };

  const submitOnboarding = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!obName.trim() || !obEmail.trim()) return;
    const res = await api.createOnboarding({
      employee_name: obName,
      email: obEmail,
      department: obDept,
      role_title: obRole,
      privileged_iam: obPriv,
    });
    setMessage(`W4 HR Onboarding: ${res.status} (${res.decision_label}, R=${res.risk_score})`);
    setObName("");
    setObEmail("");
    await refresh();
  };

  const submitRefund = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!refReason.trim()) return;
    const res = await api.requestRefund({
      customer_email: refEmail,
      amount: Number(refAmount) || 0,
      reason: refReason,
    });
    setMessage(`W5 Support Refund Gate Created: ${res.status} (${res.decision_label}, R=${res.risk_score}) — Review in Approval Center.`);
    setRefReason("");
    setRefEmail("");
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-slate-900 dark:text-white flex items-center gap-2">
            <Layers className="h-5 w-5 text-blue-600 dark:text-blue-400" />
            Cross-Departmental Enterprise Portfolios (W1–W6)
          </h2>
          <p className="text-xs text-slate-600 dark:text-slate-400 mt-0.5">
            Industry-agnostic Agentic OS operations across IT Service Management (W2), HR Onboarding (W4), Support Refunds (W5), and Legal CLM (W6).
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={refresh}>
          <RefreshCw className="h-3.5 w-3.5 mr-1.5" />
          Refresh Records
        </Button>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-6 gap-3 text-xs">
        {[
          { code: "W1", name: "Procure-to-Pay", sub: "Procurement & Finance" },
          { code: "W2", name: "ITSM & IAM", sub: `${incidents.length} incidents` },
          { code: "W3", name: "Order-to-Cash", sub: "Logistics & Fleet" },
          { code: "W4", name: "HR Onboarding", sub: `${onboardings.length} cohorts` },
          { code: "W5", name: "Support Refunds", sub: "CRM & HITL Gate" },
          { code: "W6", name: "Legal CLM", sub: `${contracts.length} contracts` },
        ].map((p) => (
          <Card key={p.code}>
            <CardContent className="p-3">
              <Badge variant="navy" className="mb-1">{p.code}</Badge>
              <div className="font-semibold text-slate-900 dark:text-slate-100">{p.name}</div>
              <div className="text-[11px] text-slate-500">{p.sub}</div>
            </CardContent>
          </Card>
        ))}
      </div>

      {message && (
        <div className="rounded-lg border border-blue-500/30 bg-blue-500/10 px-4 py-2.5 text-xs text-blue-700 dark:text-blue-300">
          {message}
        </div>
      )}

      <div className="flex flex-wrap gap-2 border-b border-slate-200 dark:border-slate-800 pb-3">
        <Button variant={tab === "itsm" ? "default" : "outline"} size="sm" onClick={() => setTab("itsm")}>
          <ServerCog className="h-4 w-4 mr-1.5" /> W2: ITSM Incidents
        </Button>
        <Button variant={tab === "clm" ? "default" : "outline"} size="sm" onClick={() => setTab("clm")}>
          <FileCheck2 className="h-4 w-4 mr-1.5" /> W6: Contract CLM
        </Button>
        <Button variant={tab === "onboarding" ? "default" : "outline"} size="sm" onClick={() => setTab("onboarding")}>
          <UserPlus className="h-4 w-4 mr-1.5" /> W4: HR Onboarding
        </Button>
        <Button variant={tab === "refunds" ? "default" : "outline"} size="sm" onClick={() => setTab("refunds")}>
          <ShieldAlert className="h-4 w-4 mr-1.5" /> W5: Refund Gate
        </Button>
      </div>

      {tab === "itsm" && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm font-semibold">Submit ITSM Incident (Auto-Triage)</CardTitle>
              <CardDescription className="text-xs">Autonomous runbook vs Security HITL escalation based on R(a_t)</CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={submitIncident} className="space-y-3 text-xs">
                <div>
                  <Label className="text-xs">Incident Title</Label>
                  <Input value={incTitle} onChange={(e) => setIncTitle(e.target.value)} placeholder="e.g. Grant IAM admin role on ERP prod" required />
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <Label className="text-xs">Severity</Label>
                    <select value={incSeverity} onChange={(e) => setIncSeverity(e.target.value)} className="w-full h-9 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 text-xs">
                      <option value="P1">P1 Critical</option>
                      <option value="P2">P2 High</option>
                      <option value="P3">P3 Normal</option>
                    </select>
                  </div>
                  <div>
                    <Label className="text-xs">Affected System</Label>
                    <Input value={incSys} onChange={(e) => setIncSys(e.target.value)} />
                  </div>
                </div>
                <div>
                  <Label className="text-xs">Description</Label>
                  <Input value={incDesc} onChange={(e) => setIncDesc(e.target.value)} placeholder="Logs, IAM scope, error context" />
                </div>
                <Button type="submit" className="w-full">Triage via ITSM Agent</Button>
              </form>
            </CardContent>
          </Card>

          <Card className="lg:col-span-2">
            <CardHeader className="pb-2"><CardTitle className="text-sm font-semibold">ITSM Incident Queue</CardTitle></CardHeader>
            <CardContent className="space-y-2.5 text-xs">
              {incidents.length === 0 ? (
                <p className="text-slate-500 py-4 text-center">No ITSM incidents logged yet.</p>
              ) : (
                incidents.map((inc) => (
                  <div key={inc.id} className="rounded-lg border border-slate-200 dark:border-slate-800 p-3 flex flex-col gap-1">
                    <div className="flex items-center justify-between gap-2">
                      <div className="font-semibold flex items-center gap-2">
                        <Badge variant="info">{inc.ticket_number}</Badge>
                        <span>{inc.title}</span>
                      </div>
                      <Badge variant={inc.status === "escalated_hitl" ? "destructive" : "default"}>
                        {inc.status} (R={Number(inc.risk_score).toFixed(2)})
                      </Badge>
                    </div>
                    <p className="text-slate-600 dark:text-slate-400">{inc.remediation_plan || inc.description}</p>
                    <div className="text-[11px] text-slate-400">System: {inc.affected_system} · Severity: {inc.severity}</div>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {tab === "clm" && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm font-semibold">Analyze Contract (SOP-CLM-v2.4)</CardTitle>
              <CardDescription className="text-xs">Flags uncapped liability, missing DPA, or auto-renewal traps</CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={submitContract} className="space-y-3 text-xs">
                <div>
                  <Label className="text-xs">Contract Title</Label>
                  <Input value={clmTitle} onChange={(e) => setClmTitle(e.target.value)} placeholder="Cloud Telemetry MSA" required />
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <Label className="text-xs">Counterparty</Label>
                    <Input value={clmCounterparty} onChange={(e) => setClmCounterparty(e.target.value)} placeholder="Vendor Corp" required />
                  </div>
                  <div>
                    <Label className="text-xs">Value (USD)</Label>
                    <Input type="number" value={clmValue} onChange={(e) => setClmValue(e.target.value)} />
                  </div>
                </div>
                <div>
                  <Label className="text-xs">Key Clauses / Redlines</Label>
                  <Input value={clmClause} onChange={(e) => setClmClause(e.target.value)} placeholder="e.g. unlimited liability waiver, auto-renew" />
                </div>
                <Button type="submit" className="w-full">Run Legal CLM Agent</Button>
              </form>
            </CardContent>
          </Card>

          <Card className="lg:col-span-2">
            <CardHeader className="pb-2"><CardTitle className="text-sm font-semibold">Contract Reviews</CardTitle></CardHeader>
            <CardContent className="space-y-2.5 text-xs">
              {contracts.length === 0 ? (
                <p className="text-slate-500 py-4 text-center">No contract reviews submitted yet.</p>
              ) : (
                contracts.map((c) => (
                  <div key={c.id} className="rounded-lg border border-slate-200 dark:border-slate-800 p-3 space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <div className="font-semibold flex items-center gap-2">
                        <Badge variant="info">{c.contract_number}</Badge>
                        <span>{c.title}</span>
                      </div>
                      <Badge variant={c.compliance_status === "hitl_required" ? "destructive" : "default"}>
                        {c.compliance_status} · ${Number(c.contract_value).toLocaleString()}
                      </Badge>
                    </div>
                    <p className="text-slate-600 dark:text-slate-400">{c.reviewer_notes}</p>
                    {c.flagged_clauses?.length > 0 && (
                      <div className="flex flex-wrap gap-1 pt-1">
                        {c.flagged_clauses.map((cl: string, i: number) => (
                          <Badge key={i} variant="warning">{cl}</Badge>
                        ))}
                      </div>
                    )}
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {tab === "onboarding" && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm font-semibold">Initiate W4 Employee Onboarding</CardTitle>
            </CardHeader>
            <CardContent>
              <form onSubmit={submitOnboarding} className="space-y-3 text-xs">
                <div><Label className="text-xs">Full Name</Label><Input value={obName} onChange={(e) => setObName(e.target.value)} required /></div>
                <div><Label className="text-xs">Email</Label><Input type="email" value={obEmail} onChange={(e) => setObEmail(e.target.value)} required /></div>
                <div className="grid grid-cols-2 gap-2">
                  <div><Label className="text-xs">Department</Label><Input value={obDept} onChange={(e) => setObDept(e.target.value)} /></div>
                  <div><Label className="text-xs">Role Title</Label><Input value={obRole} onChange={(e) => setObRole(e.target.value)} /></div>
                </div>
                <label className="flex items-center gap-2 text-xs">
                  <input type="checkbox" checked={obPriv} onChange={(e) => setObPriv(e.target.checked)} />
                  Request Privileged IAM Admin Scope (triggers HITL)
                </label>
                <Button type="submit" className="w-full">Provision Onboarding</Button>
              </form>
            </CardContent>
          </Card>

          <Card className="lg:col-span-2">
            <CardHeader className="pb-2"><CardTitle className="text-sm font-semibold">Active Onboarding Cohorts</CardTitle></CardHeader>
            <CardContent className="space-y-2 text-xs">
              {onboardings.map((ob) => (
                <div key={ob.id} className="rounded-lg border border-slate-200 dark:border-slate-800 p-3 flex items-center justify-between">
                  <div>
                    <div className="font-semibold">{ob.employee_name} — {ob.role_title}</div>
                    <div className="text-slate-500">{ob.email} · {ob.department} · Start: {ob.start_date}</div>
                  </div>
                  <Badge variant={ob.status === "awaiting_approval" ? "destructive" : "default"}>{ob.status}</Badge>
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
      )}

      {tab === "refunds" && (
        <Card className="max-w-xl">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold flex items-center gap-1.5">
              <Briefcase className="h-4 w-4" /> W5 Support Refund &amp; Dispute Escalation
            </CardTitle>
            <CardDescription className="text-xs">
              All customer refunds pass through PolicyGuardrailBus and queue an explicit HITL approval item in Approval Center.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={submitRefund} className="space-y-3 text-xs">
              <div className="grid grid-cols-2 gap-2">
                <div><Label className="text-xs">Customer Email</Label><Input value={refEmail} onChange={(e) => setRefEmail(e.target.value)} placeholder="client@example.com" /></div>
                <div><Label className="text-xs">Refund Amount (USD)</Label><Input type="number" value={refAmount} onChange={(e) => setRefAmount(e.target.value)} required /></div>
              </div>
              <div><Label className="text-xs">Dispute Justification</Label><Input value={refReason} onChange={(e) => setRefReason(e.target.value)} placeholder="Late SLA breach or damaged pallet" required /></div>
              <Button type="submit">Submit to Refund Guardrail Gate</Button>
            </form>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
