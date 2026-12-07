"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { AlertTriangle, Download, Upload, Users } from "lucide-react";
import { api } from "@/lib/api";
import { useAuthUser } from "@/hooks/use-auth-user";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

const CSV_SCHEMAS: Record<string, string> = {
  warehouses: "code,name,city,address,capacity_units",
  products: "sku,name,category,unit_price,unit_weight_kg,reorder_threshold,warehouse_code,quantity",
  customers: "code,name,company,email,phone,address,city,zone,tier",
  vehicles: "registration_no,name,vehicle_type,capacity_units,capacity_kg,cost_per_km,fuel_type,home_city",
  drivers: "driver_code,full_name,phone,license_number,home_city",
  employees: "employee_code,full_name,email,department,role_title,skills,city",
  suppliers: "code,name,contact_email,phone,city,lead_time_days,rating",
};

export default function SettingsPage() {
  const { logout } = useAuthUser();
  const [data, setData] = useState<any | null>(null);
  const [llmTest, setLlmTest] = useState<any | null>(null);
  const [mongoTest, setMongoTest] = useState<any | null>(null);
  const [testing, setTesting] = useState(false);
  const [testingMongo, setTestingMongo] = useState(false);
  const [entityType, setEntityType] = useState("warehouses");
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [importRes, setImportRes] = useState<any | null>(null);
  const [importing, setImporting] = useState(false);
  const [injectingRef, setInjectingRef] = useState(false);
  const [resetPassword, setResetPassword] = useState("");
  const [includeAccounts, setIncludeAccounts] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [resetMessage, setResetMessage] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const loadSettings = () => {
    api.getSettingsOverview().then(setData).catch(() => {});
  };

  useEffect(() => {
    loadSettings();
  }, []);

  const handleTestLlm = async () => {
    setTesting(true);
    try {
      const res = await api.testLlm();
      setLlmTest(res);
    } catch (err) {
      setLlmTest({
        connected: false,
        mode: "unavailable",
        message: err instanceof Error ? err.message : "LLM connection test failed.",
      });
    } finally {
      setTesting(false);
    }
  };

  const handleImportCsv = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!csvFile) return;
    setImporting(true);
    try {
      const res = await api.importCsv(entityType, csvFile);
      setImportRes(res);
      loadSettings();
    } catch (err: any) {
      setImportRes({ error: err?.message || "Import failed" });
    } finally {
      setImporting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex justify-end">
        <Link href="/settings/users">
          <Button variant="outline" size="sm">
            <Users className="mr-1.5 h-3.5 w-3.5" />
            User &amp; RBAC Permission Management
          </Button>
        </Link>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm font-semibold">
            <Upload className="h-4 w-4 text-blue-600" />
            Bulk CSV Data Onboarding
          </CardTitle>
          <CardDescription className="text-xs">
            Import your organization&apos;s real warehouses, products, customers, vehicles, drivers, employees, or suppliers from CSV.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleImportCsv} className="grid grid-cols-1 md:grid-cols-3 gap-4 items-end text-xs">
            <div>
              <Label>Data Type</Label>
              <Select value={entityType} onValueChange={setEntityType}>
                <SelectTrigger className="mt-1"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="warehouses">Warehouses</SelectItem>
                  <SelectItem value="products">Products &amp; Inventory</SelectItem>
                  <SelectItem value="customers">Customers</SelectItem>
                  <SelectItem value="vehicles">Vehicles</SelectItem>
                  <SelectItem value="drivers">Drivers</SelectItem>
                  <SelectItem value="employees">Employees</SelectItem>
                  <SelectItem value="suppliers">Suppliers</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div>
              <Label>CSV File</Label>
              <input
                type="file"
                accept=".csv,text/csv"
                onChange={(e) => setCsvFile(e.target.files?.[0] || null)}
                className="mt-1 block w-full text-xs file:mr-3 file:rounded file:border-0 file:bg-blue-50 file:px-3 file:py-1.5 file:text-blue-700"
              />
            </div>
            <div className="flex flex-wrap gap-2">
              <Button type="submit" disabled={!csvFile || importing} className="bg-blue-600 hover:bg-blue-700 text-white">
                {importing ? "Importing..." : "Upload & Import CSV"}
              </Button>
              <Button
                type="button"
                variant="outline"
                onClick={() => api.downloadCsvTemplate(entityType)}
              >
                <Download className="mr-1.5 h-3.5 w-3.5" />
                Download Sample CSV
              </Button>
              <Button
                type="button"
                variant="outline"
                disabled={injectingRef}
                onClick={async () => {
                  setInjectingRef(true);
                  try {
                    const res = await api.loadReferenceData();
                    setImportRes({ entity_type: "reference dataset", inserted: Object.values(res.inserted || {}).reduce((a: number, b: any) => a + Number(b), 0), errors: [] });
                    loadSettings();
                  } catch (err: any) {
                    setImportRes({ error: err?.message || "Failed to inject reference data." });
                  } finally {
                    setInjectingRef(false);
                  }
                }}
              >
                {injectingRef ? "Injecting..." : "Inject Reference Example Data"}
              </Button>
            </div>
          </form>
          <p className="mt-2 text-[11px] text-slate-500">
            Expected CSV header for <strong>{entityType}</strong>: <code className="font-mono">{CSV_SCHEMAS[entityType]}</code>
          </p>
          <div className="mt-3 flex flex-wrap items-center gap-1.5 text-[11px]">
            <span className="text-slate-500 mr-1">Download reference templates:</span>
            {Object.keys(CSV_SCHEMAS).map((kind) => (
              <button
                key={kind}
                type="button"
                onClick={() => api.downloadCsvTemplate(kind)}
                className="inline-flex items-center gap-1 rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-1 capitalize hover:border-blue-500 hover:text-blue-600 transition-colors"
              >
                <Download className="h-3 w-3" />
                {kind}
              </button>
            ))}
          </div>
          {importRes && (
            <div className="mt-3 rounded border p-2.5 text-xs bg-slate-50 dark:bg-slate-900">
              {importRes.error ? (
                <p className="text-rose-600">{importRes.error}</p>
              ) : (
                <p>
                  Imported <strong>{importRes.inserted}</strong> {importRes.entity_type} record(s).
                  {(importRes.errors || []).length > 0 && ` Errors: ${importRes.errors.join("; ")}`}
                </p>
              )}
            </div>
          )}
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader><CardTitle className="text-sm font-semibold">Organization Profile</CardTitle></CardHeader>
          <CardContent className="space-y-2 text-xs">
            <p><strong>Name:</strong> {data?.organization?.name}</p>
            <p><strong>Headquarters:</strong> {data?.organization?.headquarters || "-"}</p>
            <p><strong>Currency:</strong> {data?.organization?.currency}</p>
            <p><strong>Auto-Approval Limit:</strong> {data?.organization?.currency || "USD"} {Number(data?.organization?.settings?.auto_approval_limit_inr || 15000).toLocaleString()}</p>
            <div className="pt-2 border-t border-slate-100 dark:border-slate-800 space-y-1.5">
              <p><strong>MongoDB Atlas:</strong> <span className="font-mono">{data?.mongodb?.database || "enterprise_agentic_os"}</span> ({data?.mongodb?.connected ? "connected" : data?.mongodb?.configured ? "configured, unavailable" : "not configured"})</p>
              <Button
                size="sm"
                variant="outline"
                disabled={testingMongo}
                onClick={async () => {
                  setTestingMongo(true);
                  try {
                    setMongoTest(await api.testMongo());
                  } catch (err) {
                    setMongoTest({
                      connected: false,
                      message: err instanceof Error ? err.message : "MongoDB connection test failed.",
                    });
                  } finally {
                    setTestingMongo(false);
                  }
                }}
              >
                {testingMongo ? "Testing MongoDB..." : "Test MongoDB Atlas Connection"}
              </Button>
              {mongoTest && (
                <p className="text-[11px] text-slate-600 dark:text-slate-400">
                  {mongoTest.connected ? "Connected" : "Unavailable"}: {mongoTest.message}
                </p>
              )}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-sm font-semibold">LLM Provider Abstraction</CardTitle>
            <CardDescription className="text-xs">Secrets remain server-side in backend/.env.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <p><strong>Active Provider:</strong> <span className="font-mono">{data?.llm?.provider}</span></p>
            <p><strong>Model:</strong> <span className="font-mono">{data?.llm?.model}</span></p>
            <p><strong>Execution Mode:</strong> <span className="font-mono">{data?.llm?.mode}</span></p>
            <Button size="sm" onClick={handleTestLlm} disabled={testing} className="bg-blue-600 hover:bg-blue-700 text-white">
              {testing ? "Testing..." : "Test Live LLM Connection"}
            </Button>
            {llmTest && (
              <div className="rounded border p-2.5 bg-slate-50 dark:bg-slate-900">
                <p className="font-medium">{llmTest.connected ? "Connected" : "Unavailable"} — {llmTest.mode}</p>
                <p className="text-slate-500 mt-0.5">{llmTest.message}</p>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader className="pb-2"><CardTitle className="text-sm font-semibold">Immutable Audit Trail</CardTitle></CardHeader>
        <CardContent className="space-y-1.5 max-h-80 overflow-y-auto text-xs">
          {(data?.audit_logs || []).map((a: any) => (
            <div key={a.id} className="rounded border p-2 flex flex-wrap justify-between gap-2">
              <span><strong className="font-mono">{a.action}</strong> · {a.actor_type}:{a.actor_id}</span>
              <span className="text-slate-400">{new Date(a.created_at).toLocaleString()}</span>
            </div>
          ))}
        </CardContent>
      </Card>

      <Card className="border-rose-300 dark:border-rose-900 bg-rose-50/40 dark:bg-rose-950/20">
        <CardHeader className="pb-2">
          <CardTitle className="flex items-center gap-2 text-sm font-semibold text-rose-800 dark:text-rose-300">
            <AlertTriangle className="h-4 w-4 text-rose-600" />
            Danger Zone — Reset Entire Workspace Data
          </CardTitle>
          <CardDescription className="text-xs text-rose-700 dark:text-rose-400">
            Permanently delete all warehouses, inventory, customers, vehicles, drivers, employees, suppliers, orders, deliveries, schedules, receipts, invoices, expenses, workflows, and knowledge documents to start fresh. Enter your account password to confirm.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              setResetMessage(null);
              setResetting(true);
              try {
                const res = await api.resetWorkspace(resetPassword, includeAccounts);
                setResetPassword("");
                if (res.include_accounts) {
                  logout();
                  return;
                }
                setResetMessage({ type: "ok", text: "All workspace data has been permanently deleted. You are starting fresh." });
                loadSettings();
              } catch (err: any) {
                setResetMessage({ type: "err", text: err?.message || "Reset failed." });
              } finally {
                setResetting(false);
              }
            }}
            className="space-y-3 text-xs max-w-md"
          >
            <div>
              <Label htmlFor="reset-password" className="text-rose-900 dark:text-rose-200">
                Confirm Admin Password
              </Label>
              <Input
                id="reset-password"
                type="password"
                required
                value={resetPassword}
                onChange={(e) => setResetPassword(e.target.value)}
                placeholder="Enter your password to confirm deletion"
                className="mt-1 bg-white dark:bg-slate-900 border-rose-200 dark:border-rose-800"
              />
            </div>

            <label className="flex items-center gap-2 text-rose-800 dark:text-rose-300 cursor-pointer">
              <input
                type="checkbox"
                checked={includeAccounts}
                onChange={(e) => setIncludeAccounts(e.target.checked)}
                className="rounded border-rose-300"
              />
              <span>Also delete my organization and all user accounts (full factory reset to registration)</span>
            </label>

            {resetMessage && (
              <div
                className={`rounded border px-3 py-2 ${
                  resetMessage.type === "ok"
                    ? "border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300"
                    : "border-rose-300 bg-rose-100 text-rose-800 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-300"
                }`}
              >
                {resetMessage.text}
              </div>
            )}

            <Button
              type="submit"
              variant="destructive"
              disabled={!resetPassword.trim() || resetting}
            >
              {resetting ? "Deleting All Data..." : "Delete Entire Data & Start Fresh"}
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
