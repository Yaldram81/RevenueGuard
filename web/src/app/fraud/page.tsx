"use client";

import React, { useEffect, useState } from "react";
import { apiFetch, ApiError } from "@/lib/api";
import { formatInt, formatPct } from "@/lib/format";
import type { FraudMetricRow, FraudSummaryResponse } from "@/lib/types";
import { useAuth } from "@/components/AuthProvider";
import { Banner, KpiCard, PageHeader, SkeletonGrid, StatusBadge } from "@/components/ui";

export default function FraudPage() {
  const { user } = useAuth();
  const [data, setData] = useState<FraudSummaryResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState<"fixed" | "equal">("fixed");

  // Interactive read-only behavioral triage simulator
  const [failedAttempts, setFailedAttempts] = useState(3);
  const [deviceChanged, setDeviceChanged] = useState<0 | 1>(1);
  const [awayFromHome, setAwayFromHome] = useState<0 | 1>(0);
  const [night, setNight] = useState<0 | 1>(1);
  const [preview, setPreview] = useState<{
    model_version: string;
    triage_score: number;
    human_review_priority: string;
    not_confirmed_fraud: boolean;
    auto_block_permitted: boolean;
  } | null>(null);
  const [simErr, setSimErr] = useState("");

  useEffect(() => {
    void apiFetch<FraudSummaryResponse>("/api/v3/fraud/summary")
      .then(setData)
      .finally(() => setLoading(false));
  }, []);

  const runPreview = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!user) return;
    setSimErr("");
    try {
      const res = await apiFetch<typeof preview>("/api/v3/ml/score-preview", {
        method: "POST",
        csrfToken: user.csrf_token,
        body: {
          failed_attempts: failedAttempts,
          device_changed: deviceChanged,
          away_from_home: awayFromHome,
          night,
        },
      });
      setPreview(res);
    } catch (ex) {
      setSimErr(ex instanceof ApiError ? ex.message : "Preview failed");
    }
  };

  const rows: Record<string, FraudMetricRow> =
    tab === "fixed" ? (data?.fixed_threshold ?? {}) : (data?.equal_budget ?? {});

  return (
    <div className="space-y-5">
      <PageHeader
        title="Fraud Intelligence & Model Lab"
        subtitle="Chronological holdout evaluation (Nov 16–Dec 14). Strictly isolated from overview slicers; never auto-blocks customers."
        badge="Unlabeled Train · Causal Features"
      />

      <Banner
        kind="info"
        message={
          data?.note ??
          "Chronological holdout metrics are unaffected by overview filters. Scores are triage signals, not probabilities or confirmed fraud."
        }
      />

      {loading && <SkeletonGrid count={4} />}

      {!loading && data && (
        <>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              label="Holdout Events"
              value={formatInt(data.split.test)}
              hint={`Train: ${formatInt(data.split.train)} · Cal: ${formatInt(data.split.validation)}`}
              tone="navy"
            />
            <KpiCard
              label="Operational Queue (Hybrid)"
              value={data.fixed_threshold.Hybrid ? formatInt(data.fixed_threshold.Hybrid.alerts) : "—"}
              hint={`Prevalence: ${formatPct(data.split.test_prevalence)} (${data.fixed_threshold.Hybrid?.positives ?? 495} planted)`}
              tone="teal"
            />
            <KpiCard
              label="Hybrid Precision"
              value={data.fixed_threshold.Hybrid ? formatPct(data.fixed_threshold.Hybrid.precision) : "—"}
              hint={`${data.fixed_threshold.Hybrid?.tp ?? 0} TP / ${data.fixed_threshold.Hybrid?.fp ?? 0} FP`}
              tone="amber"
            />
            <KpiCard
              label="Hybrid Recall"
              value={data.fixed_threshold.Hybrid ? formatPct(data.fixed_threshold.Hybrid.recall) : "—"}
              hint={`${data.fixed_threshold.Hybrid?.fn ?? 0} positives missed · Equal budget: ${formatInt(data.split.equal_budget_alerts)}`}
              tone="neutral"
            />
          </div>

          <section className="rounded-md border border-slate-200 bg-white p-4">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-slate-900">Model Comparison</h2>
              <div className="inline-flex rounded bg-slate-100 p-0.5 text-xs">
                <button
                  type="button"
                  onClick={() => setTab("fixed")}
                  className={`rounded px-3 py-1 font-semibold ${
                    tab === "fixed" ? "bg-white text-slate-900 shadow-sm" : "text-slate-600"
                  }`}
                >
                  Frozen Validation Threshold
                </button>
                <button
                  type="button"
                  onClick={() => setTab("equal")}
                  className={`rounded px-3 py-1 font-semibold ${
                    tab === "equal" ? "bg-white text-slate-900 shadow-sm" : "text-slate-600"
                  }`}
                >
                  Equal Review Budget ({formatInt(data.split.equal_budget_alerts)})
                </button>
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs tabular-nums">
                <thead className="border-b bg-slate-50 text-[11px] text-slate-600">
                  <tr>
                    <th className="px-3 py-2 font-semibold">Model</th>
                    <th className="px-3 py-2 text-right font-semibold">Alerts</th>
                    <th className="px-3 py-2 text-right font-semibold">Precision</th>
                    <th className="px-3 py-2 text-right font-semibold">Recall</th>
                    <th className="px-3 py-2 text-right font-semibold">F1</th>
                    <th className="px-3 py-2 text-right font-semibold">Avg Precision</th>
                    <th className="px-3 py-2 text-right font-semibold">ROC-AUC</th>
                    <th className="px-3 py-2 text-right font-semibold">TP / FP / FN</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(rows).map(([name, m]) => (
                    <tr key={name} className="border-b border-slate-100 hover:bg-slate-50">
                      <td className="px-3 py-2.5 font-semibold text-slate-900">{name}</td>
                      <td className="px-3 py-2.5 text-right">{formatInt(m.alerts)}</td>
                      <td className="px-3 py-2.5 text-right">{formatPct(m.precision)}</td>
                      <td className="px-3 py-2.5 text-right">{formatPct(m.recall)}</td>
                      <td className="px-3 py-2.5 text-right">{m.f1.toFixed(3)}</td>
                      <td className="px-3 py-2.5 text-right font-semibold text-teal-800">{m.average_precision.toFixed(3)}</td>
                      <td className="px-3 py-2.5 text-right">{m.roc_auc.toFixed(3)}</td>
                      <td className="px-3 py-2.5 text-right text-slate-600">
                        {m.tp} / {m.fp} / {m.fn}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="rounded-md border border-slate-200 bg-white p-4">
            <h2 className="text-sm font-semibold text-slate-900">Read-Only Behavioral Triage Preview</h2>
            <p className="mb-3 text-[11px] text-slate-500">
              Test deterministic behavioral triage rules via <code>POST /api/v3/ml/score-preview</code>. Read-only; never mutates accounts.
            </p>
            <form onSubmit={runPreview} className="flex flex-wrap items-end gap-3 text-xs">
              <label className="flex flex-col gap-1">
                <span className="text-[11px] text-slate-500">Failed Attempts</span>
                <input
                  type="number"
                  min={0}
                  max={100}
                  value={failedAttempts}
                  onChange={(e) => setFailedAttempts(Number(e.target.value))}
                  className="w-28 rounded border border-slate-300 px-2.5 py-1.5"
                />
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-[11px] text-slate-500">Device Changed</span>
                <select
                  value={deviceChanged}
                  onChange={(e) => setDeviceChanged(Number(e.target.value) as 0 | 1)}
                  className="rounded border border-slate-300 bg-white px-2.5 py-1.5"
                >
                  <option value={0}>No (0)</option>
                  <option value={1}>Yes (1)</option>
                </select>
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-[11px] text-slate-500">Away From Home</span>
                <select
                  value={awayFromHome}
                  onChange={(e) => setAwayFromHome(Number(e.target.value) as 0 | 1)}
                  className="rounded border border-slate-300 bg-white px-2.5 py-1.5"
                >
                  <option value={0}>No (0)</option>
                  <option value={1}>Yes (1)</option>
                </select>
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-[11px] text-slate-500">Night Activity</span>
                <select
                  value={night}
                  onChange={(e) => setNight(Number(e.target.value) as 0 | 1)}
                  className="rounded border border-slate-300 bg-white px-2.5 py-1.5"
                >
                  <option value={0}>No (0)</option>
                  <option value={1}>Yes (1)</option>
                </select>
              </label>
              <button
                type="submit"
                className="rounded bg-teal-700 px-4 py-1.5 font-semibold text-white hover:bg-teal-600"
              >
                Compute Preview
              </button>
            </form>
            {simErr && <div className="mt-3"><Banner kind="error" message={simErr} /></div>}
            {preview && (
              <div className="mt-3 flex flex-wrap items-center gap-4 rounded border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs">
                <span>
                  Score: <strong className="tabular-nums">{preview.triage_score}</strong>
                </span>
                <span>
                  Review Priority: <StatusBadge value={preview.human_review_priority} />
                </span>
                <span className="text-slate-500">
                  Model: <code className="font-mono">{preview.model_version}</code> · Auto-block:{" "}
                  <strong>{preview.auto_block_permitted ? "Yes" : "Never"}</strong>
                </span>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
