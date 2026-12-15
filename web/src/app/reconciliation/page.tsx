"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { apiFetch } from "@/lib/api";
import { formatInt, formatPkr } from "@/lib/format";
import type { OverviewResponse } from "@/lib/types";
import { FilterBar } from "@/components/FilterBar";

function ReconciliationContent() {
  const params = useSearchParams();
  const [data, setData] = useState<OverviewResponse | null>(null);
  const qs = params.toString();

  useEffect(() => {
    void apiFetch<OverviewResponse>(qs ? `/api/v3/overview?${qs}` : "/api/v3/overview").then(setData);
  }, [qs]);

  const downstream = data?.controls.filter((c) => ["RA05", "RA06", "RA07", "RA08"].includes(c.control_id)) ?? [];

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-semibold text-slate-900">Collections, Commissions & Partner Settlements</h1>
        <p className="text-xs text-slate-600">
          Downstream ledger reconciliation controls (RA05–RA08) aggregated before joining to prevent fan-out.
        </p>
      </div>
      <FilterBar snapshotCutoff={data?.snapshot_cutoff} />
      {data && (
        <section className="border border-slate-200 bg-white p-4">
          <table className="w-full text-left text-xs tabular-nums">
            <thead className="border-b bg-slate-50">
              <tr>
                <th className="px-3 py-2">Control</th>
                <th className="px-3 py-2">Financial Family</th>
                <th className="px-3 py-2 text-right">Exceptions</th>
                <th className="px-3 py-2 text-right">Exposure (PKR)</th>
              </tr>
            </thead>
            <tbody>
              {downstream.map((c) => (
                <tr key={c.control_id} className="border-b border-slate-100">
                  <td className="px-3 py-2 font-medium">{c.control_id} · {c.control_name}</td>
                  <td className="px-3 py-2">{c.family}</td>
                  <td className="px-3 py-2 text-right">{formatInt(c.count)}</td>
                  <td className="px-3 py-2 text-right font-medium">{formatPkr(c.exposure_paisa)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </div>
  );
}

export default function ReconciliationPage() {
  return (
    <Suspense fallback={<div className="p-6 text-xs text-slate-500">Loading...</div>}>
      <ReconciliationContent />
    </Suspense>
  );
}
