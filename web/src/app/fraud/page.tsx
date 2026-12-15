"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { formatInt, formatPct } from "@/lib/format";
import type { FraudSummaryResponse } from "@/lib/types";

export default function FraudPage() {
  const [data, setData] = useState<FraudSummaryResponse | null>(null);

  useEffect(() => {
    void apiFetch<FraudSummaryResponse>("/api/v3/fraud/summary").then(setData);
  }, []);

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-semibold text-slate-900">Fraud Intelligence & Model Lab</h1>
        <p className="text-xs text-slate-600">
          {data?.note ?? "Chronological holdout evaluation; unaffected by overview filters. Scores are triage signals, not guilt."}
        </p>
      </div>
      {data && (
        <>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="border border-slate-200 bg-white p-4">
              <div className="text-[11px] uppercase text-slate-500">Holdout Events</div>
              <div className="mt-1 text-xl font-bold tabular-nums">{formatInt(data.split.test)}</div>
              <div className="text-xs text-slate-500">Prevalence: {formatPct(data.split.test_prevalence)}</div>
            </div>
            <div className="border border-slate-200 bg-white p-4">
              <div className="text-[11px] uppercase text-slate-500">Operational Queue (Hybrid)</div>
              <div className="mt-1 text-xl font-bold tabular-nums">
                {data.fixed_threshold.Hybrid ? formatInt(data.fixed_threshold.Hybrid.alerts) : "—"}
              </div>
              <div className="text-xs text-slate-500">No financial loss attributed to scores</div>
            </div>
            <div className="border border-slate-200 bg-white p-4">
              <div className="text-[11px] uppercase text-slate-500">Equal-Budget Comparison</div>
              <div className="mt-1 text-xl font-bold tabular-nums">{formatInt(data.split.equal_budget_alerts)}</div>
              <div className="text-xs text-slate-500">Matched review capacity per model</div>
            </div>
          </div>

          <section className="border border-slate-200 bg-white p-4">
            <h2 className="mb-2 text-sm font-semibold">Frozen Validation Thresholds</h2>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs tabular-nums">
                <thead className="border-b bg-slate-50">
                  <tr>
                    <th className="px-3 py-2">Model</th>
                    <th className="px-3 py-2 text-right">Alerts</th>
                    <th className="px-3 py-2 text-right">Precision</th>
                    <th className="px-3 py-2 text-right">Recall</th>
                    <th className="px-3 py-2 text-right">AP</th>
                    <th className="px-3 py-2 text-right">ROC-AUC</th>
                    <th className="px-3 py-2 text-right">TP / FP / FN</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(data.fixed_threshold).map(([name, m]) => (
                    <tr key={name} className="border-b border-slate-100">
                      <td className="px-3 py-2 font-medium">{name}</td>
                      <td className="px-3 py-2 text-right">{formatInt(m.alerts)}</td>
                      <td className="px-3 py-2 text-right">{formatPct(m.precision)}</td>
                      <td className="px-3 py-2 text-right">{formatPct(m.recall)}</td>
                      <td className="px-3 py-2 text-right">{m.average_precision.toFixed(3)}</td>
                      <td className="px-3 py-2 text-right">{m.roc_auc.toFixed(3)}</td>
                      <td className="px-3 py-2 text-right">
                        {m.tp} / {m.fp} / {m.fn}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
