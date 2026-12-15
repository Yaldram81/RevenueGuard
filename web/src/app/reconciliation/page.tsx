"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowUpRight } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api";
import { formatInt, formatPkr } from "@/lib/format";
import type { OverviewResponse } from "@/lib/types";
import { FilterBar } from "@/components/FilterBar";
import { Banner, HorizontalBarList, KpiCard, PageHeader, SkeletonGrid } from "@/components/ui";

function ReconciliationContent() {
  const params = useSearchParams();
  const [data, setData] = useState<OverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const qs = params.toString();

  useEffect(() => {
    setLoading(true);
    setError("");
    void apiFetch<OverviewResponse>(qs ? `/api/v3/overview?${qs}` : "/api/v3/overview")
      .then(setData)
      .catch((e) => setError(e instanceof ApiError ? e.message : "Failed to load data"))
      .finally(() => setLoading(false));
  }, [qs]);

  const byId = Object.fromEntries((data?.controls ?? []).map((c) => [c.control_id, c]));
  const downstream = data?.controls.filter((c) => ["RA05", "RA06", "RA07", "RA08"].includes(c.control_id)) ?? [];

  return (
    <div className="space-y-4">
      <PageHeader
        title="Collections, Commissions & Partner Settlements"
        subtitle="Downstream ledger reconciliation controls (RA05–RA08) pre-aggregated by parent key to guarantee zero fan-out."
        badge="RA05–RA08"
      />
      <FilterBar snapshotCutoff={data?.snapshot_cutoff} />
      {error && <Banner kind="error" message={error} />}
      {loading && <SkeletonGrid count={4} />}
      {!loading && data && (
        <>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              label="RA05 · Overdue Receivables"
              value={formatPkr(byId.RA05?.exposure_paisa ?? 0)}
              hint={`${formatInt(byId.RA05?.count ?? 0)} unpaid past 7-day due date`}
              tone="navy"
            />
            <KpiCard
              label="RA06 · Commission Overpay"
              value={formatPkr(byId.RA06?.exposure_paisa ?? 0)}
              hint={`${formatInt(byId.RA06?.count ?? 0)} retail excess payouts`}
              tone="teal"
            />
            <KpiCard
              label="RA07 · Duplicate Commission"
              value={formatPkr(byId.RA07?.exposure_paisa ?? 0)}
              hint={`${formatInt(byId.RA07?.count ?? 0)} repeated commission postings`}
              tone="teal"
            />
            <KpiCard
              label="RA08 · Settlement Shortfall"
              value={formatPkr(byId.RA08?.exposure_paisa ?? 0)}
              hint={`${formatInt(byId.RA08?.count ?? 0)} partner remittance gaps`}
              tone="amber"
            />
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            <section className="rounded-md border border-slate-200 bg-white p-4 lg:col-span-7">
              <h2 className="mb-3 text-sm font-semibold text-slate-900">Downstream Reconciliation Register</h2>
              <table className="w-full text-left text-xs tabular-nums">
                <thead className="border-b bg-slate-50 text-[11px] text-slate-600">
                  <tr>
                    <th className="px-3 py-2 font-semibold">Control</th>
                    <th className="px-3 py-2 font-semibold">Financial Family</th>
                    <th className="px-3 py-2 text-right font-semibold">Exceptions</th>
                    <th className="px-3 py-2 text-right font-semibold">Exposure</th>
                    <th className="px-3 py-2 text-right font-semibold">Queue</th>
                  </tr>
                </thead>
                <tbody>
                  {downstream.map((c) => (
                    <tr key={c.control_id} className="border-b border-slate-100 hover:bg-slate-50">
                      <td className="px-3 py-2.5 font-medium">
                        <span className="mr-1.5 font-mono text-teal-800">{c.control_id}</span>
                        {c.control_name}
                      </td>
                      <td className="px-3 py-2.5 text-slate-600">{c.family}</td>
                      <td className="px-3 py-2.5 text-right">{formatInt(c.count)}</td>
                      <td className="px-3 py-2.5 text-right font-semibold">{formatPkr(c.exposure_paisa)}</td>
                      <td className="px-3 py-2.5 text-right">
                        <Link
                          href={`/investigations?q=${encodeURIComponent(c.control_id)}`}
                          className="inline-flex items-center gap-0.5 font-medium text-teal-700 hover:underline"
                        >
                          Inspect <ArrowUpRight className="h-3 w-3" />
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>

            <section className="rounded-md border border-slate-200 bg-white p-4 lg:col-span-5">
              <h2 className="text-sm font-semibold text-slate-900">Downstream Exposure Comparison</h2>
              <p className="mb-3 text-[11px] text-slate-500">Separate non-additive financial concepts</p>
              <HorizontalBarList
                items={downstream.map((c) => ({
                  label: `${c.control_id} · ${c.control_name}`,
                  sublabel: `(${formatInt(c.count)})`,
                  valuePaisa: c.exposure_paisa,
                }))}
                colorClass="bg-navy-800"
              />
            </section>
          </div>
        </>
      )}
    </div>
  );
}

export default function ReconciliationPage() {
  return (
    <Suspense fallback={<SkeletonGrid count={4} />}>
      <ReconciliationContent />
    </Suspense>
  );
}
