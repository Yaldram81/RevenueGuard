"use client";

import React, { useCallback, useEffect, useState } from "react";
import { RefreshCw, ShieldAlert } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api";
import { formatInt, formatPkr } from "@/lib/format";
import type { EtlStatusResponse } from "@/lib/types";
import {
  Banner,
  EmptyState,
  KpiCard,
  PageHeader,
  SkeletonGrid,
  StatusBadge,
} from "@/components/ui";

export default function DataOpsPage() {
  const [data, setData] = useState<EtlStatusResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const resp = await apiFetch<EtlStatusResponse>("/api/v3/etl/runs");
      setData(resp);
    } catch (ex) {
      setError(ex instanceof ApiError ? ex.message : "Failed to load ETL operations status");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const totalQuarantined =
    data?.runs.reduce((acc, r) => acc + r.rows_quarantined, 0) ?? 0;
  const totalLoaded =
    data?.runs.reduce((acc, r) => acc + r.rows_loaded, 0) ?? 0;
  const latestRun = data?.runs[0] ?? null;

  return (
    <div className="space-y-4">
      <PageHeader
        title="Data Operations & ETL Runs"
        subtitle="Point-in-time batch ingestion watermarks, idempotent replay history, reconciliation status, and quarantine alerts."
        badge={data ? `Status: ${data.status}` : undefined}
        actions={
          <button
            type="button"
            onClick={() => void load()}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
        }
      />

      {error && <Banner kind="error" message={error} onDismiss={() => setError("")} />}
      {loading && <SkeletonGrid count={4} />}

      {!loading && data && !data.initialized && (
        <div className="space-y-3">
          <Banner
            kind="info"
            message={`Current database is a static v2 snapshot (status: ${data.status}). Incremental ETL tables are created on demand when running the point-in-time batch CLI.`}
          />
          <EmptyState
            title="No Incremental ETL Batches Recorded"
            detail="Run `python -m revenueguard.etl_cli replay-sqlite` against a test database copy to populate point-in-time batch runs, watermarks, and quarantine logs without mutating the golden snapshot."
          />
        </div>
      )}

      {!loading && data?.initialized && (
        <>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              label="Watermark Cutoff"
              value={data.watermark?.watermark_cutoff ?? latestRun?.cutoff ?? "N/A"}
              hint={
                data.watermark
                  ? `Pipeline: ${data.watermark.pipeline_name}`
                  : "No watermark recorded"
              }
              tone="navy"
            />
            <KpiCard
              label="Batch Runs"
              value={formatInt(data.runs.length)}
              hint={
                latestRun
                  ? `Latest: ${latestRun.batch_id}`
                  : "No batches executed"
              }
              tone="teal"
            />
            <KpiCard
              label="Rows Loaded"
              value={formatInt(totalLoaded)}
              hint={
                latestRun
                  ? `Latest duration: ${formatInt(latestRun.processing_duration_ms)} ms`
                  : undefined
              }
              tone="neutral"
            />
            <KpiCard
              label="Rows Quarantined"
              value={formatInt(totalQuarantined)}
              hint={
                totalQuarantined > 0
                  ? "Inspect quarantine breakdown below"
                  : "Zero malformed or late-schema rejects"
              }
              tone={totalQuarantined > 0 ? "amber" : "teal"}
            />
          </div>

          <section className="overflow-x-auto rounded-md border border-slate-200 bg-white">
            <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">Incremental Batch History</h2>
                <p className="text-[11px] text-slate-500">
                  Each batch enforces single-cutoff point-in-time reconciliation and idempotent replay keys.
                </p>
              </div>
              <span className="text-[11px] tabular-nums text-slate-500">
                {formatInt(data.runs.length)} batches
              </span>
            </div>
            {data.runs.length === 0 ? (
              <div className="p-4">
                <EmptyState
                  title="No batch runs logged"
                  detail="ETL metadata tables are initialized, but no batch executions have been recorded yet."
                />
              </div>
            ) : (
              <table className="w-full text-left text-xs tabular-nums">
                <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-4 py-2.5">Batch ID</th>
                    <th className="px-4 py-2.5">Cutoff</th>
                    <th className="px-4 py-2.5">ETL Status</th>
                    <th className="px-4 py-2.5">Reconciliation</th>
                    <th className="px-4 py-2.5 text-right">Loaded</th>
                    <th className="px-4 py-2.5 text-right">Quarantined</th>
                    <th className="px-4 py-2.5 text-right">Events</th>
                    <th className="px-4 py-2.5 text-right">Leakage</th>
                    <th className="px-4 py-2.5 text-right">Duration</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.runs.map((r) => (
                    <tr key={r.batch_id} className="hover:bg-slate-50">
                      <td className="px-4 py-2.5 font-mono text-[11px] font-medium text-slate-900">
                        {r.batch_id}
                      </td>
                      <td className="px-4 py-2.5 text-slate-700">{r.cutoff}</td>
                      <td className="px-4 py-2.5">
                        <StatusBadge value={r.status} />
                      </td>
                      <td className="px-4 py-2.5">
                        <StatusBadge value={r.reconciliation_status} />
                      </td>
                      <td className="px-4 py-2.5 text-right text-slate-800">
                        {formatInt(r.rows_loaded)}
                      </td>
                      <td
                        className={`px-4 py-2.5 text-right font-medium ${
                          r.rows_quarantined > 0 ? "text-amber-700" : "text-slate-600"
                        }`}
                      >
                        {formatInt(r.rows_quarantined)}
                      </td>
                      <td className="px-4 py-2.5 text-right text-slate-800">
                        {formatInt(r.events_total)}
                      </td>
                      <td className="px-4 py-2.5 text-right font-semibold text-slate-900">
                        {formatPkr(r.leakage_paisa)}
                      </td>
                      <td className="px-4 py-2.5 text-right text-slate-500">
                        {formatInt(r.processing_duration_ms)} ms
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>

          {data.quarantine_summary && data.quarantine_summary.length > 0 && (
            <section className="rounded-md border border-slate-200 bg-white p-4">
              <div className="mb-3 flex items-center gap-2">
                <ShieldAlert className="h-4 w-4 text-amber-600" />
                <h2 className="text-sm font-semibold text-slate-900">
                  Quarantine Summary by Table & Reason
                </h2>
              </div>
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
                {data.quarantine_summary.map((q) => (
                  <div
                    key={`${q.table_name}-${q.reason_code}`}
                    className="flex items-center justify-between rounded border border-amber-200 bg-amber-50/50 px-3 py-2.5 text-xs"
                  >
                    <div>
                      <div className="font-mono font-semibold text-slate-900">{q.table_name}</div>
                      <div className="text-[11px] text-amber-900">{q.reason_code}</div>
                    </div>
                    <span className="text-sm font-bold tabular-nums text-amber-900">
                      {formatInt(q.count)}
                    </span>
                  </div>
                ))}
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}
