"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { ArrowUpRight } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api";
import { formatInt, formatPct, formatPkr } from "@/lib/format";
import type { FraudSummaryResponse, OverviewResponse } from "@/lib/types";
import { FilterBar } from "@/components/FilterBar";
import {
  Banner,
  HorizontalBarList,
  InteractiveTrendChart,
  KpiCard,
  PageHeader,
  SkeletonGrid,
} from "@/components/ui";

function OverviewContent() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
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

  const filterByRegion = (region: string) => {
    const next = new URLSearchParams(params.toString());
    if (next.get("region") === region) next.delete("region");
    else next.set("region", region);
    const s = next.toString();
    router.replace(s ? `${pathname}?${s}` : pathname);
  };

  return (
    <div>
      <PageHeader
        title="Executive Assurance Overview"
        subtitle="Integer-paisa reconciliation across source usage, effective-dated tariffs, invoices, payments, commissions, and partner settlements."
        badge="Seed 42 · PKR"
        actions={
          <Link
            href="/investigations"
            className="inline-flex items-center gap-1 rounded bg-teal-700 px-3 py-1.5 text-xs font-semibold text-white transition-colors hover:bg-teal-600"
          >
            Open Queue <ArrowUpRight className="h-3.5 w-3.5" />
          </Link>
        }
      />

      <FilterBar snapshotCutoff={data?.snapshot_cutoff} />

      {error && <div className="mb-4"><Banner kind="error" message={error} onDismiss={() => setError("")} /></div>}

      {loading && <SkeletonGrid count={4} />}

      {!loading && data && (
        <div className="space-y-5">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              label="Expected Charges"
              value={formatPkr(data.expected_paisa)}
              hint={`${formatInt(data.rated_events)} rated events in scope`}
              tone="teal"
            />
            <KpiCard
              label="Potential Leakage (RA01+RA02)"
              value={formatPkr(data.leakage_paisa)}
              hint={`${formatPct(data.leakage_rate)} of expected · not confirmed recovery`}
              tone="amber"
            />
            <KpiCard
              label="Primary Billed"
              value={formatPkr(data.primary_billed_paisa)}
              hint="Original invoices only (excludes duplicates)"
              tone="navy"
            />
            <KpiCard
              label="Control Exceptions"
              value={formatInt(data.exception_count)}
              hint={`Hybrid holdout fraud alerts: ${
                fraud?.fixed_threshold.Hybrid ? formatInt(fraud.fixed_threshold.Hybrid.alerts) : "—"
              } (fixed)`}
              tone="neutral"
            />
          </div>

          <Banner
            kind="warning"
            message="Exposure families represent distinct financial concepts (leakage, overcharges, overdue receivables, commissions, settlements) and can overlap. Never sum them into a single loss figure."
          />

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            <section className="rounded-md border border-slate-200 bg-white p-4 shadow-[0_1px_2px_rgba(15,23,42,0.03)] lg:col-span-8">
              <div className="mb-3 flex items-baseline justify-between">
                <div>
                  <h2 className="text-sm font-semibold text-slate-900">Daily Expected vs Primary Billed</h2>
                  <p className="text-[11px] text-slate-500">
                    Denominator: {formatInt(data.rated_events)} rated events · Values in PKR thousands
                  </p>
                </div>
              </div>
              <InteractiveTrendChart data={data.daily} />
            </section>

            <section className="rounded-md border border-slate-200 bg-white p-4 shadow-[0_1px_2px_rgba(15,23,42,0.03)] lg:col-span-4">
              <h2 className="text-sm font-semibold text-slate-900">Separate Exposure Families</h2>
              <p className="mb-3 text-[11px] text-slate-500">Gross simulated exposure per risk category</p>
              <HorizontalBarList
                items={data.families.map((f) => ({
                  label: f.family,
                  sublabel: `(${formatInt(f.count)})`,
                  valuePaisa: f.exposure_paisa,
                }))}
                colorClass="bg-navy-800"
              />
            </section>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            <section className="rounded-md border border-slate-200 bg-white p-4 shadow-[0_1px_2px_rgba(15,23,42,0.03)] lg:col-span-8">
              <div className="mb-3 flex items-center justify-between">
                <div>
                  <h2 className="text-sm font-semibold text-slate-900">Control Exceptions Summary</h2>
                  <p className="text-[11px] text-slate-500">Click any control to drill into its investigation queue</p>
                </div>
                <Link href="/controls" className="text-xs font-medium text-teal-700 hover:underline">
                  Full Catalog →
                </Link>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs tabular-nums">
                  <thead className="border-b border-slate-200 bg-slate-50 text-[11px] text-slate-600">
                    <tr>
                      <th className="px-3 py-2 font-semibold">Control</th>
                      <th className="px-3 py-2 font-semibold">Risk Family</th>
                      <th className="px-3 py-2 text-right font-semibold">Flags</th>
                      <th className="px-3 py-2 text-right font-semibold">Potential Exposure</th>
                      <th className="px-3 py-2 text-right font-semibold">Drill-Down</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.controls.map((c) => (
                      <tr key={c.control_id} className="border-b border-slate-100 transition-colors hover:bg-slate-50">
                        <td className="px-3 py-2.5 font-medium text-slate-900">
                          <span className="mr-1.5 rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-teal-800">
                            {c.control_id}
                          </span>
                          {c.control_name}
                        </td>
                        <td className="px-3 py-2.5 text-slate-600">{c.family}</td>
                        <td className="px-3 py-2.5 text-right">{formatInt(c.count)}</td>
                        <td className="px-3 py-2.5 text-right font-semibold text-slate-900">
                          {formatPkr(c.exposure_paisa)}
                        </td>
                        <td className="px-3 py-2.5 text-right">
                          <Link
                            href={`/investigations?q=${encodeURIComponent(c.control_id)}`}
                            className="inline-flex items-center gap-0.5 font-medium text-teal-700 hover:underline"
                          >
                            Cases <ArrowUpRight className="h-3 w-3" />
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            <section className="rounded-md border border-slate-200 bg-white p-4 shadow-[0_1px_2px_rgba(15,23,42,0.03)] lg:col-span-4">
              <h2 className="text-sm font-semibold text-slate-900">Leakage by Region</h2>
              <p className="mb-3 text-[11px] text-slate-500">Click a region bar to toggle scope filter</p>
              <HorizontalBarList
                items={data.leakage_by_region.map((r) => ({
                  label: r.region,
                  sublabel: `(${formatInt(r.count)})`,
                  valuePaisa: r.exposure_paisa,
                }))}
                colorClass="bg-amber-600"
                onItemClick={filterByRegion}
              />
            </section>
          </div>
        </div>
      )}
    </div>
  );
}

export default function OverviewPage() {
  return (
    <Suspense fallback={<SkeletonGrid count={4} />}>
      <OverviewContent />
    </Suspense>
  );
}
