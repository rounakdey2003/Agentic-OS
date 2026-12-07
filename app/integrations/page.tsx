"use client";

import React, { useCallback, useEffect, useState } from "react";
import { MapPin, Plug, RefreshCw, Terminal } from "lucide-react";
import { api } from "@/lib/api";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export default function IntegrationsPage() {
  const [data, setData] = useState<any | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [routeForm, setRouteForm] = useState({ origin: "Central Distribution Hub, Austin", destination: "North Zone Enterprise Dock", units: 45 });
  const [routeResult, setRouteResult] = useState<any | null>(null);

  const load = useCallback(() => {
    api.getIntegrations().then(setData).catch((err) => setError(err?.message || "Failed to load integrations."));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleTest = async (key: string) => {
    setError(null);
    try {
      await api.testIntegration(key);
      load();
    } catch (err: any) {
      setError(err?.message || "Failed to test connector.");
    }
  };

  const handleSimulateRoute = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const res = await api.simulateRoute(routeForm);
      setRouteResult(res);
    } catch (err: any) {
      setError(err?.message || "Failed to simulate route.");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold">Enterprise Integration Framework &amp; MCP Bridge</h2>
          <p className="text-xs text-slate-500">
            Explicitly separates live configured connectors from local development simulators. No mock adapter ever masquerades as a live external service.
          </p>
        </div>
        <Button size="sm" variant="outline" className="h-8 text-xs" onClick={load}>
          <RefreshCw className="mr-1.5 h-3.5 w-3.5" />Refresh Status
        </Button>
      </div>

      {error && (
        <div className="rounded-md border border-rose-200 bg-rose-50 dark:bg-rose-950/40 px-3 py-2 text-xs text-rose-700 dark:text-rose-300">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {(data?.connectors || []).map((c: any) => (
          <Card key={c.id} className="border-slate-200 dark:border-slate-800">
            <CardHeader className="pb-2">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Plug className="h-4 w-4 text-blue-600 shrink-0" />
                  <div>
                    <CardTitle className="text-sm font-semibold">{c.name}</CardTitle>
                    <p className="text-[11px] font-mono text-slate-500">{c.category} · {c.mode}</p>
                  </div>
                </div>
                <StatusBadge status={c.status} />
              </div>
            </CardHeader>
            <CardContent className="space-y-2.5 text-xs">
              <p className="text-slate-600 dark:text-slate-400">{c.last_test_message}</p>
              <div className="flex items-center justify-between pt-1">
                <span className="text-[11px] text-slate-400">Invocations: {c.invocation_count}</span>
                <Button size="sm" variant="outline" className="h-7 text-[11px]" onClick={() => handleTest(c.connector_key)}>
                  Test Adapter
                </Button>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center gap-2 text-sm font-semibold"><MapPin className="h-4 w-4 text-emerald-600" />Deterministic Logistics Route Simulator</CardTitle>
            <CardDescription className="text-xs">Local route distance, ETA, and waypoint estimator when external map APIs are unconfigured.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <form onSubmit={handleSimulateRoute} className="space-y-2">
              <div><Label>Origin</Label><Input value={routeForm.origin} onChange={(e) => setRouteForm({ ...routeForm, origin: e.target.value })} className="mt-1" /></div>
              <div><Label>Destination</Label><Input value={routeForm.destination} onChange={(e) => setRouteForm({ ...routeForm, destination: e.target.value })} className="mt-1" /></div>
              <div><Label>Cargo Units</Label><Input type="number" min={1} value={routeForm.units} onChange={(e) => setRouteForm({ ...routeForm, units: Number(e.target.value) })} className="mt-1" /></div>
              <Button type="submit" className="bg-blue-600 hover:bg-blue-700 text-white">Simulate Route</Button>
            </form>
            {routeResult && (
              <div className="rounded border bg-slate-50 dark:bg-slate-900 p-3 space-y-1">
                <p className="font-semibold">Mode: <span className="font-mono text-amber-600">{routeResult.mode}</span></p>
                <p>Distance: <strong>{routeResult.distance_km} km</strong> · ETA: <strong>{routeResult.estimated_duration_minutes} min</strong> · Traffic factor: {routeResult.traffic_factor}x</p>
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center gap-2 text-sm font-semibold"><Terminal className="h-4 w-4 text-indigo-600" />MCP Server Tool Manifest ({data?.mcp_manifest?.tools?.length || 0} Tools)</CardTitle>
            <CardDescription className="text-xs">Standardized Model Context Protocol ({data?.mcp_manifest?.protocol_version}) tool bridge.</CardDescription>
          </CardHeader>
          <CardContent className="max-h-72 overflow-y-auto space-y-1.5 text-xs">
            {(data?.mcp_manifest?.tools || []).map((t: any) => (
              <div key={t.name} className="rounded border p-2 flex items-center justify-between gap-2">
                <div>
                  <p className="font-mono font-semibold">{t.name}</p>
                  <p className="text-[11px] text-slate-500">{t.description}</p>
                </div>
                <span className="rounded bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 font-mono text-[10px]">
                  {t.annotations?.permission_required}
                </span>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
