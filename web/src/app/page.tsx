"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { apiFetch, ApiError } from "@/lib/api";
import { formatInt, formatPct, formatPkr } from "@/lib/format";
import type { FraudSummaryResponse, OverviewResponse } from "@/lib/types";
import { FilterBar } from "@/components/FilterBar";

function OverviewContent() {
  const params = useSearchParams();
  const [data, setData] = useState<OverviewResponse | null>(null);
  const [fraud, setFraud] = useState<FraudSummaryResponse | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const qs = params.toString();

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    Promise.all([
      apiFetch<OverviewResponse>(qs ? `/api/v3/overview?${qs}` : "/api/v3/overview"),
      apiFetch<FraudSummaryResponse>("/api/v3/fraud/summary"),
    ])
      .then(([ov, fr]) => {
        if (!active) return;
        setData(ov);
        setFraud(fr);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof ApiError ? err.message : "Failed to load overview");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [qs]);

  const maxDaily = data?.daily.length
    ? Math.max(1, ...data.daily.map((d) => Math.max(d.expected_paisa, d.primary_billed_paisa)))
    : 1;

  return (
    <div>
      <div className="mb-3">
        <h1 className="text-lg font-semibold text-slate-900">Executive Assurance Overview</h1>
        <p className="text-xs text-slate-600">
          Exposure families represent distinct financial concepts and are never summed into a single total.
        </p>
      </div>

      <FilterBar snapshotCutoff={data?.snapshot_cutoff} />

      {error && (
        <div role="alert" className="mb-4 border border-red-300 bg-red-50 p-3 text-xs text-red-800">
          {error}
        </div>
      )}

      {loading && <div className="p-6 text-xs text-slate-500">Loading snapshot metrics...</div>}

      {!loading && data && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="border border-slate-200 bg-white p-4">
              <div className="text-[11px] font-medium uppercase text-slate-500">Expected Charges</div>
              <div className="mt-1 text-xl font-bold tabular-nums text-slate-900">
                {formatPkr(data.expected_paisa)}
              </div>
              <div className="mt-1 text-xs text-slate-500">{formatInt(data.rated_events)} rated events</div>
            </div>
            <div className="border border-amber-300 bg-white p-4">
              <div className="text-[11px] font-medium uppercase text-amber-800">Potential Leakage (RA01+RA02)</div>
              <div className="mt-1 text-xl font-bold tabular-nums text-amber-900">
                {formatPkr(data.leakage_paisa)}
              </div>
              <div className="mt-1 text-xs text-slate-500">
                {formatPct(data.leakage_rate)} of expected charges (not recovered)
              </div>
            </div>
            <div className="border border-slate-200 bg-white p-4">
              <div className="text-[11px] font-medium uppercase text-slate-500">Primary Billed</div>
              <div className="mt-1 text-xl font-bold tabular-nums text-slate-900">
                {formatPkr(data.primary_billed_paisa)}
              </div>
              <div className="mt-1 text-xs text-slate-500">Excludes duplicate invoice amounts</div>
            </div>
            <div className="border border-slate-200 bg-white p-4">
              <div className="text-[11px] font-medium uppercase text-slate-500">Control Exceptions</div>
              <div className="mt-1 text-xl font-bold tabular-nums text-slate-900">
                {formatInt(data.exception_count)}
              </div>
              <div className="mt-1 text-xs text-slate-500">
                Fraud holdout alerts: {fraud?.fixed_threshold.Hybrid ? formatInt(fraud.fixed_threshold.Hybrid.alerts) : "—"} (fixed holdout)
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <section className="border border-slate-200 bg-white p-4 lg:col-span-2">
              <h2 className="text-sm font-semibold text-slate-900">Daily Expected vs Primary Billed (PKR)</h2>
              <p className="mb-3 text-xs text-slate-500">Denominator: {formatInt(data.rated_events)} rated events</p>
              {data.daily.length === 0 ? (
                <p className="text-xs text-slate-500">No events match the selected filter scope.</p>
              ) : (
                <svg
                  viewBox="0 0 640 200"
                  role="img"
                  aria-label="Daily expected and primary billed charges"
                  className="h-48 w-full"
                >
                  <line x1="40" y1="170" x2="625" y2="170" stroke="#cbd5e1" />
                  <polyline
                    fill="none"
                    stroke="#0f766e"
                    strokeWidth="2"
                    points={data.daily
                      .map((d, i) => {
                        const x = 40 + (i / Math.max(1, data.daily.length - 1)) * 580;
                        const y = 170 - (d.expected_paisa / maxDaily) * 150;
                        return `${x.toFixed(1)},${y.toFixed(1)}`;
                      })
                      .join(" ")}
                  />
                  <polyline
                    fill="none"
                    stroke="#1e3a8a"
                    strokeWidth="1.5"
                    strokeDasharray="4 2"
                    points={data.daily
                      .map((d, i) => {
                        const x = 40 + (i / Math.max(1, data.daily.length - 1)) * 580;
                        const y = 170 - (d.primary_billed_paisa / maxDaily) * 150;
                        return `${x.toFixed(1)},${y.toFixed(1)}`;
                      })
                      .join(" ")}
                  />
                  <text x="40" y="190" fontSize="10" fill="#64748b">
                    {data.daily[0]?.date}
                  </text>
                  <text x="560" y="190" fontSize="10" fill="#64748b">
                    {data.daily[data.daily.length - 1]?.date}
                  </text>
                </svg>
              )}
            </section>

            <section className="border border-slate-200 bg-white p-4">
              <h2 className="text-sm font-semibold text-slate-900">Separate Exposure Families</h2>
              <p className="mb-3 text-xs text-slate-500">Do not add across overlapping risk categories.</p>
              <div className="space-y-2.5">
                {data.families.map((f) => (
                  <div key={f.family} className="flex items-center justify-between border-b border-slate-100 pb-2 text-xs">
                    <div>
                      <div className="font-medium text-slate-800">{f.family}</div>
                      <div className="text-[11px] text-slate-500">{formatInt(f.count)} flags</div>
                    </div>
                    <div className="font-semibold tabular-nums text-slate-900">{formatPkr(f.exposure_paisa)}</div>
                  </div>
                ))}
              </div>
            </section>
          </div>

          <section className="border border-slate-200 bg-white p-4">
            <h2 className="mb-2 text-sm font-semibold text-slate-900">Control Exceptions Summary</h2>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs tabular-nums">
                <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
                  <tr>
                    <th className="px-3 py-2">Control</th>
                    <th className="px-3 py-2">Family</th>
                    <th className="px-3 py-2 text-right">Flags</th>
                    <th className="px-3 py-2 text-right">Potential Exposure</th>
                  </tr>
                </thead>
                <tbody>
                  {data.controls.map((c) => (
                    <tr key={c.control_id} className="border-b border-slate-100">
                      <td className="px-3 py-2 font-medium text-slate-900">
                        {c.control_id} · {c.control_name}
                      </td>
                      <td className="px-3 py-2 text-slate-600">{c.family}</td>
                      <td className="px-3 py-2 text-right">{formatInt(c.count)}</td>
                      <td className="px-3 py-2 text-right font-medium">{formatPkr(c.exposure_paisa)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}

export default function OverviewPage() {
  return (
    <Suspense fallback={<div className="p-6 text-xs text-slate-500">Loading workspace...</div>}>
      <OverviewContent />
    </Suspense>
  );
}
