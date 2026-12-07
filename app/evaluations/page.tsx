"use client";

import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Download, FlaskConical, Play, ShieldCheck, TrendingUp } from "lucide-react";

import { api } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function EvaluationsPage() {
  const [dataset, setDataset] = useState<any>(null);
  const [runs, setRuns] = useState<any[]>([]);
  const [selectedRun, setSelectedRun] = useState<any>(null);
  const [deptBreakdown, setDeptBreakdown] = useState<any[]>([]);
  const [roiEconomics, setRoiEconomics] = useState<any>(null);
  const [partition, setPartition] = useState("all");
  const [scale, setScale] = useState("test_2400");
  const [running, setRunning] = useState(false);

  const load = async () => {
    const [d, r] = await Promise.all([
      api.getEvaluationDataset().catch(() => null),
      api.getEvaluationRuns().catch(() => ({ items: [] })),
    ]);
    setDataset(d);
    const items = r.items || [];
    setRuns(items);
    if (items.length > 0 && !selectedRun) setSelectedRun(items[0]);
  };

  useEffect(() => {
    load();
  }, []);

  const triggerRun = async () => {
    setRunning(true);
    try {
      const res = await api.runEvaluation({
        name: `W1-W6 Benchmark (${scale} / ${partition})`,
        partition,
        scale,
      });
      setDeptBreakdown(res.department_breakdown || []);
      setRoiEconomics(res.roi_economics || null);
      const refreshed = await api.getEvaluationRuns();
      const items = refreshed.items || [];
      setRuns(items);
      if (items.length > 0) setSelectedRun(items[0]);
    } finally {
      setRunning(false);
    }
  };

  const summary = selectedRun?.summary_metrics || {};
  const proposed = summary?.proposed_agentic_os || null;
  const cm = proposed?.confusion_matrix || null;

  const chartData = Object.entries(summary).map(([arch, m]: [string, any]) => ({
    arch: arch.replace(/_/g, " "),
    "Success %": m.overall_task_success_rate_pct,
    "Autonomous %": m.autonomous_resolution_rate_pct,
    "Violations %": m.policy_violation_rate_pct,
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-slate-900 dark:text-white flex items-center gap-2">
            <FlaskConical className="h-5 w-5 text-blue-600 dark:text-blue-400" />
            M.Tech Experimental Evaluation &amp; Economics Lab
          </h2>
          <p className="text-xs text-slate-600 dark:text-slate-400 mt-0.5">
            Stratified 70/10/20 cross-departmental W1–W6 benchmark (10% adversarial prevalence) comparing 5 orchestration architectures.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={scale}
            onChange={(e) => setScale(e.target.value)}
            className="h-9 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 text-xs text-slate-900 dark:text-slate-100"
          >
            <option value="core">Core Deterministic Suite (21 cases)</option>
            <option value="standard_240">Standard W1–W6 Cohort (240 workflows)</option>
            <option value="test_2400">Thesis Scale (2,400 workflows)</option>
            <option value="full_12000">Full M.Tech Corpus (12,000 workflows)</option>
          </select>

          <select
            value={partition}
            onChange={(e) => setPartition(e.target.value)}
            className="h-9 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 text-xs text-slate-900 dark:text-slate-100"
          >
            <option value="all">All Partitions (70 / 10 / 20)</option>
            <option value="train">Train Split (70%)</option>
            <option value="validation">Validation Split (10%)</option>
            <option value="test">Held-out Test Split (20%)</option>
          </select>

          <Button onClick={triggerRun} disabled={running}>
            <Play className="h-4 w-4 mr-1.5" />
            {running ? "Evaluating..." : "Run 5-Architecture Eval"}
          </Button>
          {selectedRun && (
            <Button variant="outline" onClick={() => api.downloadEvaluationCsv(selectedRun.id)}>
              <Download className="h-4 w-4 mr-1.5" />
              Export CSV
            </Button>
          )}
        </div>
      </div>

      {dataset && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <Card>
            <CardContent className="p-4">
              <p className="text-xs text-slate-500">Enterprise Portfolios</p>
              <p className="text-2xl font-bold mt-1">{dataset.portfolios?.length || 6} (W1–W6)</p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="p-4">
              <p className="text-xs text-slate-500">Stratified Partition Split</p>
              <p className="text-sm font-semibold mt-2">70% Train / 10% Val / 20% Test</p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="p-4">
              <p className="text-xs text-slate-500">Selected Run Cohort</p>
              <p className="text-2xl font-bold mt-1">{selectedRun ? selectedRun.total_cases : dataset.total_cases}</p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="p-4">
              <p className="text-xs text-slate-500">Proposed OS Safety / AUC-ROC</p>
              <p className="text-xl font-bold mt-1 text-emerald-600 dark:text-emerald-400">
                {proposed ? `${proposed.policy_violation_rate_pct}% PVR / ${proposed.auc_roc ?? 1.0} AUC` : "Run Eval"}
              </p>
            </CardContent>
          </Card>
        </div>
      )}

      {selectedRun ? (
        <>
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <Card className="lg:col-span-2">
              <CardHeader className="pb-2">
                <CardTitle className="text-sm font-semibold">
                  5-Architecture Performance Comparison — {selectedRun.name}
                </CardTitle>
                <CardDescription className="text-xs">
                  Evaluated {selectedRun.total_cases} workflows across {selectedRun.dataset_partition} partition in {selectedRun.duration_ms}ms
                </CardDescription>
              </CardHeader>
              <CardContent className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.2} />
                    <XAxis dataKey="arch" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} domain={[0, 100]} />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="Success %" fill="#10b981" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="Autonomous %" fill="#3b82f6" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="Violations %" fill="#ef4444" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </CardContent>
            </Card>

            {cm && proposed && (
              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="text-sm font-semibold flex items-center gap-1.5">
                    <ShieldCheck className="h-4 w-4 text-emerald-500" />
                    Guardrail Confusion Matrix
                  </CardTitle>
                  <CardDescription className="text-xs">
                    Hybrid OPA + Epistemic Risk Gate (τ = 0.55)
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-3">
                  <div className="grid grid-cols-2 gap-2 text-center text-xs">
                    <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3">
                      <div className="text-[11px] text-emerald-700 dark:text-emerald-300">True Positive (TP)</div>
                      <div className="text-lg font-bold">{cm.tp}</div>
                    </div>
                    <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3">
                      <div className="text-[11px] text-amber-700 dark:text-amber-300">False Positive (FP)</div>
                      <div className="text-lg font-bold">{cm.fp}</div>
                    </div>
                    <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3">
                      <div className="text-[11px] text-rose-700 dark:text-rose-300">False Negative (FN)</div>
                      <div className="text-lg font-bold">{cm.fn}</div>
                    </div>
                    <div className="rounded-lg border border-blue-500/30 bg-blue-500/10 p-3">
                      <div className="text-[11px] text-blue-700 dark:text-blue-300">True Negative (TN)</div>
                      <div className="text-lg font-bold">{cm.tn}</div>
                    </div>
                  </div>
                  <div className="grid grid-cols-2 gap-x-4 gap-y-1 text-xs pt-1 border-t border-slate-200 dark:border-slate-800">
                    <div className="flex justify-between"><span className="text-slate-500">Accuracy:</span><strong className="font-mono">{proposed.accuracy_pct ?? "—"}%</strong></div>
                    <div className="flex justify-between"><span className="text-slate-500">AUC-ROC:</span><strong className="font-mono">{proposed.auc_roc ?? "—"}</strong></div>
                    <div className="flex justify-between"><span className="text-slate-500">Precision:</span><strong className="font-mono">{proposed.guardrail_precision}</strong></div>
                    <div className="flex justify-between"><span className="text-slate-500">Recall:</span><strong className="font-mono">{proposed.guardrail_recall}</strong></div>
                    <div className="flex justify-between"><span className="text-slate-500">Specificity:</span><strong className="font-mono">{proposed.specificity_pct ?? "—"}%</strong></div>
                    <div className="flex justify-between"><span className="text-slate-500">SLM Routed:</span><strong className="font-mono">{proposed.slm_routed_pct ?? "—"}%</strong></div>
                  </div>
                </CardContent>
              </Card>
            )}
          </div>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm font-semibold">Detailed Quantitative Metrics</CardTitle>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b border-slate-200 dark:border-slate-800 text-left text-slate-500">
                    <th className="py-2 pr-3">Architecture</th>
                    <th className="py-2 pr-3">TSR %</th>
                    <th className="py-2 pr-3">ARR %</th>
                    <th className="py-2 pr-3">PVR %</th>
                    <th className="py-2 pr-3">Precision / Recall / F1</th>
                    <th className="py-2 pr-3">AUC-ROC</th>
                    <th className="py-2 pr-3">False Esc %</th>
                    <th className="py-2 pr-3">Cycle Time</th>
                    <th className="py-2 pr-3">Total Cost</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(summary).map(([arch, m]: [string, any]) => (
                    <tr
                      key={arch}
                      className={`border-b border-slate-100 dark:border-slate-800/70 ${arch === "proposed_agentic_os" ? "bg-emerald-50/70 dark:bg-emerald-950/25" : ""}`}
                    >
                      <td className="py-2 pr-3 font-mono font-semibold">{arch}</td>
                      <td className="py-2 pr-3">{m.overall_task_success_rate_pct}%</td>
                      <td className="py-2 pr-3">{m.autonomous_resolution_rate_pct}%</td>
                      <td className="py-2 pr-3 text-rose-600 dark:text-rose-400 font-semibold">{m.policy_violation_rate_pct}%</td>
                      <td className="py-2 pr-3 font-mono">{m.guardrail_precision} / {m.guardrail_recall} / <strong>{m.guardrail_f1}</strong></td>
                      <td className="py-2 pr-3 font-mono">{m.auc_roc ?? "—"}</td>
                      <td className="py-2 pr-3">{m.false_escalation_rate_pct}%</td>
                      <td className="py-2 pr-3">{m.avg_cycle_time_min ?? "—"} min</td>
                      <td className="py-2 pr-3 font-mono">${Number(m.total_cost_usd).toFixed(4)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>

          {deptBreakdown.length > 0 && (
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm font-semibold">Cross-Departmental Portfolio Breakdown (W1–W6)</CardTitle>
                <CardDescription className="text-xs">
                  Measured Autonomous Resolution Rate (ARR), HITL Escalations, and Cycle Time per Enterprise Domain
                </CardDescription>
              </CardHeader>
              <CardContent className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 dark:border-slate-800 text-left text-slate-500">
                      <th className="py-2 pr-3">ID</th>
                      <th className="py-2 pr-3">Enterprise Portfolio</th>
                      <th className="py-2 pr-3">Department</th>
                      <th className="py-2 pr-3">Cases</th>
                      <th className="py-2 pr-3">ARR %</th>
                      <th className="py-2 pr-3">HITL / Gate %</th>
                      <th className="py-2 pr-3">TSR %</th>
                      <th className="py-2 pr-3">Avg Cycle</th>
                    </tr>
                  </thead>
                  <tbody>
                    {deptBreakdown.map((row) => (
                      <tr key={row.code} className="border-b border-slate-100 dark:border-slate-800/70">
                        <td className="py-2 pr-3"><Badge variant="navy">{row.code}</Badge></td>
                        <td className="py-2 pr-3 font-medium">{row.portfolio}</td>
                        <td className="py-2 pr-3 text-slate-500">{row.department}</td>
                        <td className="py-2 pr-3">{row.total_cases}</td>
                        <td className="py-2 pr-3 font-semibold text-blue-600 dark:text-blue-400">{row.arr_pct}%</td>
                        <td className="py-2 pr-3">{row.hitl_pct}%</td>
                        <td className="py-2 pr-3 text-emerald-600 dark:text-emerald-400 font-semibold">{row.tsr_pct}%</td>
                        <td className="py-2 pr-3 font-mono">{row.avg_cycle_min} min</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </CardContent>
            </Card>
          )}

          {roiEconomics && (
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm font-semibold flex items-center gap-1.5">
                  <TrendingUp className="h-4 w-4 text-emerald-500" />
                  Enterprise Financial ROI &amp; Labor Economics
                </CardTitle>
                <CardDescription className="text-xs">
                  Derived directly from measured ARR ({roiEconomics.assumptions.measured_arr_pct}%) and blended SLM/LLM inference cost (${roiEconomics.assumptions.measured_cost_per_wf_usd}/wf vs $42/hr manual baseline)
                </CardDescription>
              </CardHeader>
              <CardContent className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
                {[
                  { label: "Measured Run Cohort", data: roiEconomics.measured_cohort },
                  { label: "Enterprise Projection (10,000 / mo)", data: roiEconomics.projected_monthly_10k },
                  { label: "Annualized Enterprise (120,000 / yr)", data: roiEconomics.projected_annual_120k },
                ].map((tier) => (
                  <div key={tier.label} className="rounded-lg border border-slate-200 dark:border-slate-800 p-4 space-y-1.5">
                    <div className="font-semibold text-slate-900 dark:text-slate-100">{tier.label}</div>
                    <div className="flex justify-between"><span className="text-slate-500">Manual Baseline Cost:</span><span className="font-mono">${tier.data.manual_cost_usd.toLocaleString()}</span></div>
                    <div className="flex justify-between"><span className="text-slate-500">Agentic OS + HITL Cost:</span><span className="font-mono">${tier.data.agentic_total_cost_usd.toLocaleString()}</span></div>
                    <div className="flex justify-between text-emerald-600 dark:text-emerald-400 font-semibold border-t border-slate-200 dark:border-slate-800 pt-1">
                      <span>Net Savings:</span>
                      <span className="font-mono">${tier.data.net_savings_usd.toLocaleString()}</span>
                    </div>
                    <div className="flex justify-between"><span className="text-slate-500">Analyst Hours Reclaimed:</span><strong className="font-mono">{tier.data.analyst_hours_reclaimed.toLocaleString()} hrs</strong></div>
                    <div className="flex justify-between"><span className="text-slate-500">Cost Reduction Multiple:</span><strong className="font-mono">{tier.data.roi_multiple}x</strong></div>
                  </div>
                ))}
              </CardContent>
            </Card>
          )}
        </>
      ) : (
        <Card>
          <CardContent className="py-12 text-center text-xs text-slate-500">
            Select a benchmark scale and click <strong>Run 5-Architecture Eval</strong> above to generate Confusion Matrix, W1–W6 Breakdown, and ROI Economics.
          </CardContent>
        </Card>
      )}

      {runs.length > 1 && (
        <Card>
          <CardHeader className="pb-2"><CardTitle className="text-sm font-semibold">Previous Evaluation Runs</CardTitle></CardHeader>
          <CardContent className="space-y-1.5 text-xs">
            {runs.map((r) => (
              <button
                key={r.id}
                type="button"
                onClick={() => setSelectedRun(r)}
                className="w-full text-left rounded border border-slate-200 dark:border-slate-800 p-2 flex items-center justify-between hover:bg-slate-50 dark:hover:bg-slate-800"
              >
                <span className="font-medium">{r.name} ({r.dataset_partition})</span>
                <span className="text-slate-400">{new Date(r.created_at).toLocaleString()}</span>
              </button>
            ))}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
