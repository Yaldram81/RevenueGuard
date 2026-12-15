"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { apiFetch } from "@/lib/api";
import { formatInt, formatPct, formatPkr } from "@/lib/format";
import type { OverviewResponse } from "@/lib/types";
import { FilterBar } from "@/components/FilterBar";

function RevenueAssuranceContent() {
  const params = useSearchParams();
  const [data, setData] = useState<OverviewResponse | null>(null);
  const qs = params.toString();

  useEffect(() => {
    void apiFetch<OverviewResponse>(qs ? `/api/v3/overview?${qs}` : "/api/v3/overview").then(setData);
  }, [qs]);

  const billingControls = data?.controls.filter((c) => ["RA01", "RA02", "RA03", "RA04"].includes(c.control_id)) ?? [];

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-semibold text-slate-900">Revenue Assurance & Source-to-Bill</h1>
        <p className="text-xs text-slate-600">
          Separates revenue leakage (RA01 + RA02) from customer overcharge exposure (RA03 + RA04).
        </p>
      </div>
      <FilterBar snapshotCutoff={data?.snapshot_cutoff} />
      {data && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <section className="border border-slate-200 bg-white p-4">
            <h2 className="mb-2 text-sm font-semibold">Billing Controls (RA01–RA04)</h2>
            <p className="mb-3 text-xs text-slate-500">
              Leakage rate: {formatPct(data.leakage_rate)} over {formatInt(data.rated_events)} rated events.
            </p>
            <table className="w-full text-left text-xs tabular-nums">
              <thead className="border-b bg-slate-50">
                <tr>
                  <th className="px-2 py-2">Control</th>
                  <th className="px-2 py-2">Family</th>
                  <th className="px-2 py-2 text-right">Count</th>
                  <th className="px-2 py-2 text-right">Exposure</th>
                </tr>
              </thead>
              <tbody>
                {billingControls.map((c) => (
                  <tr key={c.control_id} className="border-b border-slate-100">
                    <td className="px-2 py-2 font-medium">{c.control_id} · {c.control_name}</td>
                    <td className="px-2 py-2">{c.family}</td>
                    <td className="px-2 py-2 text-right">{formatInt(c.count)}</td>
                    <td className="px-2 py-2 text-right">{formatPkr(c.exposure_paisa)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
          <section className="border border-slate-200 bg-white p-4">
            <h2 className="mb-2 text-sm font-semibold">Revenue Leakage by Region</h2>
            <table className="w-full text-left text-xs tabular-nums">
              <thead className="border-b bg-slate-50">
                <tr>
                  <th className="px-2 py-2">Region</th>
                  <th className="px-2 py-2 text-right">Flags</th>
                  <th className="px-2 py-2 text-right">Potential Leakage</th>
                </tr>
              </thead>
              <tbody>
                {data.leakage_by_region.map((r) => (
                  <tr key={r.region} className="border-b border-slate-100">
                    <td className="px-2 py-2 font-medium">{r.region}</td>
                    <td className="px-2 py-2 text-right">{formatInt(r.count)}</td>
                    <td className="px-2 py-2 text-right">{formatPkr(r.exposure_paisa)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </div>
      )}
    </div>
  );
}

export default function RevenueAssurancePage() {
  return (
    <Suspense fallback={<div className="p-6 text-xs text-slate-500">Loading...</div>}>
      <RevenueAssuranceContent />
    </Suspense>
  );
}
