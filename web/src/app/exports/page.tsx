"use client";

import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Download, FileJson, FileSpreadsheet, RefreshCw } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api";
import { formatInt, formatPkr } from "@/lib/format";
import { useAuth } from "@/components/AuthProvider";
import { Banner, EmptyState, PageHeader, StatusBadge } from "@/components/ui";

const EXPORT_FILES = [
  {
    name: "control_summary.csv",
    format: "CSV",
    scope: "Executive",
    desc: "Per-control counts and exposure totals across all 8 financial controls (formula-sanitized).",
  },
  {
    name: "control_exceptions.csv",
    format: "CSV",
    scope: "Detail",
    desc: "All 8,304 exception records with event metadata, control IDs, and integer paisa exposure.",
  },
  {
    name: "daily_kpis.csv",
    format: "CSV",
    scope: "Time Series",
    desc: "Daily expected charges, primary billed totals, and potential revenue leakage series.",
  },
  {
    name: "transaction_cube.csv",
    format: "CSV",
    scope: "BI Star",
    desc: "Dimensional transaction aggregates grouped by date, region, product, and channel for Power BI.",
  },
  {
    name: "exception_cube.csv",
    format: "CSV",
    scope: "BI Star",
    desc: "Dimensional exception aggregates separated by non-additive exposure family for Power BI.",
  },
  {
    name: "fraud_metrics.csv",
    format: "CSV",
    scope: "ML Holdout",
    desc: "Chronological holdout fraud evaluation metrics under fixed validation threshold and equal budget.",
  },
  {
    name: "summary.json",
    format: "JSON",
    scope: "Snapshot",
    desc: "Complete JSON snapshot summary, cutoff metadata, and golden fixture verification checksums.",
  },
];

const REGIONS = ["", "North", "Central", "South", "East", "West"];
const CONTROLS = ["", "RA01", "RA02", "RA03", "RA04", "RA05", "RA06", "RA07", "RA08"];

interface ExposureReportResp {
  snapshot_cutoff: string;
  filters: Record<string, string>;
  reconciled_aggregate_vs_detail: boolean;
  detail_count: number;
  controls: Array<{
    control_id: string;
    control_name: string;
    family: string;
    exception_count: number;
    exposure_paisa: number;
  }>;
}

export default function ExportsPage() {
  const { user } = useAuth();
  const [region, setRegion] = useState("");
  const [controlId, setControlId] = useState("");
  const [report, setReport] = useState<ExposureReportResp | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const isAdmin = user?.role === "Admin";

  const loadReport = useCallback(async () => {
    setLoading(true);
    setError("");
    const sp = new URLSearchParams();
    if (region) sp.set("region", region);
    if (controlId) sp.set("control_id", controlId);
    const qs = sp.toString();
    try {
      const resp = await apiFetch<ExposureReportResp>(
        qs ? `/api/v3/reports/exposure?${qs}` : "/api/v3/reports/exposure"
      );
      setReport(resp);
    } catch (ex) {
      setReport(null);
      setError(ex instanceof ApiError ? ex.message : "Failed to run parameterized exposure report");
    } finally {
      setLoading(false);
    }
  }, [region, controlId]);

  useEffect(() => {
    void loadReport();
  }, [loadReport]);

  return (
    <div className="space-y-4">
      <PageHeader
        title="BI & Analyst Exports"
        subtitle="RBAC-authorized CSV/JSON dataset exports with server-side CSV formula-injection neutralization and live aggregate-to-detail cross-checks."
        badge="exports:read"
      />

      {isAdmin ? (
        <Banner
          kind="warning"
          message="Your active role (Admin) is intentionally denied financial export access (`exports:read`) under separation-of-duties policy. Sign in as Viewer, Analyst, or Manager to download CSV/JSON packs or run exposure reports."
        />
      ) : (
        <Banner
          kind="info"
          message="All CSV downloads neutralize leading =, +, -, and @ characters server-side before streaming. Integer paisa values remain exact for Power BI and Excel audit trails."
        />
      )}

      <section className="rounded-md border border-slate-200 bg-white p-4">
        <div className="mb-3 flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Governed Snapshot Exports</h2>
            <p className="text-[11px] text-slate-500">
              Allow-listed artifacts served directly from the validated snapshot output directory.
            </p>
          </div>
          <span className="text-[11px] text-slate-500">{EXPORT_FILES.length} files</span>
        </div>

        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {EXPORT_FILES.map((f) => {
            const Icon = f.format === "JSON" ? FileJson : FileSpreadsheet;
            return (
              <div
                key={f.name}
                className="flex items-start justify-between gap-3 rounded-md border border-slate-200 p-3.5 transition-colors hover:border-slate-300 hover:bg-slate-50/50"
              >
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <Icon className="h-4 w-4 shrink-0 text-teal-700" />
                    <span className="truncate font-mono text-xs font-semibold text-slate-900">
                      {f.name}
                    </span>
                    <span className="rounded border border-slate-200 bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-600">
                      {f.scope}
                    </span>
                  </div>
                  <p className="mt-1.5 text-[11px] leading-relaxed text-slate-600">{f.desc}</p>
                </div>
                {isAdmin ? (
                  <span className="shrink-0 rounded border border-slate-200 bg-slate-100 px-2.5 py-1.5 text-[11px] font-medium text-slate-400">
                    Restricted
                  </span>
                ) : (
                  <a
                    href={`/api/v3/export/${encodeURIComponent(f.name)}`}
                    className="inline-flex shrink-0 items-center gap-1.5 rounded border border-teal-700 bg-white px-2.5 py-1.5 text-xs font-semibold text-teal-700 transition-colors hover:bg-teal-50"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Download
                  </a>
                )}
              </div>
            );
          })}
        </div>
      </section>

      <section className="rounded-md border border-slate-200 bg-white p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">
              Parameterized Exposure Cross-Check
            </h2>
            <p className="text-[11px] text-slate-500">
              Live server query verifying exact integer paisa parity between aggregate control totals and row-level drillthrough records.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <select
              aria-label="Filter report by region"
              value={region}
              onChange={(e) => setRegion(e.target.value)}
              className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800"
            >
              {REGIONS.map((r) => (
                <option key={r || "all"} value={r}>
                  {r || "All Regions"}
                </option>
              ))}
            </select>
            <select
              aria-label="Filter report by control"
              value={controlId}
              onChange={(e) => setControlId(e.target.value)}
              className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800"
            >
              {CONTROLS.map((c) => (
                <option key={c || "all"} value={c}>
                  {c || "All Controls"}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={() => void loadReport()}
              disabled={loading}
              className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              Run
            </button>
          </div>
        </div>

        {error && <Banner kind="error" message={error} />}

        {!error && report && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-3 text-xs">
              <span className="inline-flex items-center gap-1.5 rounded border border-emerald-200 bg-emerald-50 px-2.5 py-1 font-medium text-emerald-900">
                <CheckCircle2 className="h-3.5 w-3.5" />
                Aggregate = Detail Verified:{" "}
                {report.reconciled_aggregate_vs_detail ? "PASS" : "MISMATCH"}
              </span>
              <span className="text-slate-600 tabular-nums">
                Matched drillthrough rows: <strong>{formatInt(report.detail_count)}</strong>
              </span>
              <span className="font-mono text-[11px] text-slate-500">
                Cutoff: {report.snapshot_cutoff}
              </span>
            </div>

            {report.controls.length === 0 ? (
              <EmptyState
                title="No matching exceptions"
                detail="Adjust the region or control filter above to preview non-empty exposure slices."
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs tabular-nums">
                  <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                    <tr>
                      <th className="px-3 py-2">Control</th>
                      <th className="px-3 py-2">Name</th>
                      <th className="px-3 py-2">Financial Family</th>
                      <th className="px-3 py-2 text-right">Exceptions</th>
                      <th className="px-3 py-2 text-right">Exposure (PKR)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {report.controls.map((c) => (
                      <tr key={c.control_id} className="hover:bg-slate-50">
                        <td className="px-3 py-2 font-mono font-semibold text-navy-900">
                          {c.control_id}
                        </td>
                        <td className="px-3 py-2 text-slate-800">{c.control_name}</td>
                        <td className="px-3 py-2">
                          <StatusBadge value={c.family} />
                        </td>
                        <td className="px-3 py-2 text-right text-slate-700">
                          {formatInt(c.exception_count)}
                        </td>
                        <td className="px-3 py-2 text-right font-semibold text-slate-900">
                          {formatPkr(c.exposure_paisa)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
