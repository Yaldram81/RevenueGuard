"use client";

import React from "react";

const EXPORT_FILES = [
  { name: "control_summary.csv", desc: "Per-control counts and exposure totals (CSV formula-sanitized)" },
  { name: "control_exceptions.csv", desc: "All 8,304 exception records with event metadata" },
  { name: "daily_kpis.csv", desc: "Daily expected charges, primary billed, and potential leakage" },
  { name: "transaction_cube.csv", desc: "Dimensional transaction aggregates for Power BI / Excel" },
  { name: "exception_cube.csv", desc: "Dimensional exception aggregates for Power BI / Excel" },
  { name: "fraud_metrics.csv", desc: "Chronological holdout fraud evaluation metrics" },
  { name: "summary.json", desc: "Complete JSON snapshot summary and verification metadata" },
];

export default function ExportsPage() {
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-semibold text-slate-900">BI & Analyst Exports</h1>
        <p className="text-xs text-slate-600">
          Downloads are RBAC-authorized and CSV cells are formula-injection sanitized by the backend.
        </p>
      </div>
      <section className="border border-slate-200 bg-white p-4">
        <ul className="divide-y divide-slate-100 text-xs">
          {EXPORT_FILES.map((f) => (
            <li key={f.name} className="flex items-center justify-between py-2.5">
              <div>
                <div className="font-mono font-semibold text-slate-900">{f.name}</div>
                <div className="text-slate-500">{f.desc}</div>
              </div>
              <a
                href={`/api/v3/export/${encodeURIComponent(f.name)}`}
                className="border border-teal-700 px-3 py-1 font-semibold text-teal-700 hover:bg-teal-50"
              >
                Download
              </a>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
