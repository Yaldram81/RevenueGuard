"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowUpRight } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api";
import { formatInt, formatPct, formatPkr } from "@/lib/format";
import type { OverviewResponse } from "@/lib/types";
import { FilterBar } from "@/components/FilterBar";
import {
  Banner,
  HorizontalBarList,
  KpiCard,
  PageHeader,
  SkeletonGrid,
} from "@/components/ui";

function RevenueAssuranceContent() {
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
  const billingControls = data?.controls.filter((c) => ["RA01", "RA02", "RA03", "RA04"].includes(c.control_id)) ?? [];

  return (
    <div className="space-y-4">
      <PageHeader
        title="Revenue Assurance & Source-to-Bill"
        subtitle="Separates gross potential revenue leakage (RA01 + RA02) from customer overcharge liability (RA03 + RA04)."
        badge="RA01–RA04"
      />
      <FilterBar snapshotCutoff={data?.snapshot_cutoff} />
      {error && <Banner kind="error" message={error} />}
      {loading && <SkeletonGrid count={4} />}
      {!loading && data && (
        <>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              label="RA01 · Missing Mature Invoice"
              value={formatPkr(byId.RA01?.exposure_paisa ?? 0)}
              hint={`${formatInt(byId.RA01?.count ?? 0)} unbilled events past 24h SLA`}
              tone="amber"
            />
            <KpiCard
              label="RA02 · Primary Underbilling"
              value={formatPkr(byId.RA02?.exposure_paisa ?? 0)}
              hint={`${formatInt(byId.RA02?.count ?? 0)} invoices below effective tariff`}
              tone="amber"
            />
            <KpiCard
              label="RA03 · Customer Overbilling"
              value={formatPkr(byId.RA03?.exposure_paisa ?? 0)}
              hint={`${formatInt(byId.RA03?.count ?? 0)} invoices above rate card`}
              tone="red"
            />
            <KpiCard
              label="RA04 · Duplicate Invoices"
              value={formatPkr(byId.RA04?.exposure_paisa ?? 0)}
              hint={`${formatInt(byId.RA04?.count ?? 0)} events with additional bills`}
              tone="red"
            />
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            <section className="rounded-md border border-slate-200 bg-white p-4 lg:col-span-7">
              <div className="mb-3 flex items-baseline justify-between">
                <h2 className="text-sm font-semibold text-slate-900">Source-to-Bill Controls Breakdown</h2>
                <span className="text-xs text-slate-500">
                  Leakage Rate: <strong className="text-amber-800">{formatPct(data.leakage_rate)}</strong>
                </span>
              </div>
              <table className="w-full text-left text-xs tabular-nums">
                <thead className="border-b bg-slate-50 text-[11px] text-slate-600">
                  <tr>
                    <th className="px-3 py-2 font-semibold">Control</th>
                    <th className="px-3 py-2 font-semibold">Family</th>
                    <th className="px-3 py-2 text-right font-semibold">Count</th>
                    <th className="px-3 py-2 text-right font-semibold">Exposure</th>
                    <th className="px-3 py-2 text-right font-semibold">Queue</th>
                  </tr>
                </thead>
                <tbody>
                  {billingControls.map((c) => (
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
              <h2 className="text-sm font-semibold text-slate-900">Revenue Leakage by Region</h2>
              <p className="mb-3 text-[11px] text-slate-500">RA01 + RA02 combined gross potential leakage</p>
              <HorizontalBarList
                items={data.leakage_by_region.map((r) => ({
                  label: r.region,
                  sublabel: `(${formatInt(r.count)} flags)`,
                  valuePaisa: r.exposure_paisa,
                }))}
                colorClass="bg-amber-600"
              />
            </section>
          </div>
        </>
      )}
    </div>
  );
}

export default function RevenueAssurancePage() {
  return (
    <Suspense fallback={<SkeletonGrid count={4} />}>
      <RevenueAssuranceContent />
    </Suspense>
  );
}
