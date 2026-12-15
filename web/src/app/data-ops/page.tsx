"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { formatInt, formatPkr } from "@/lib/format";
import type { EtlStatusResponse } from "@/lib/types";

export default function DataOpsPage() {
  const [data, setData] = useState<EtlStatusResponse | null>(null);

  useEffect(() => {
    void apiFetch<EtlStatusResponse>("/api/v3/etl/runs").then(setData);
  }, []);

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-semibold text-slate-900">Data Operations & ETL Runs</h1>
        <p className="text-xs text-slate-600">Point-in-time batch ingestion watermarks, status, and quarantine alerts.</p>
      </div>
      {data && !data.initialized && (
        <div className="border border-slate-200 bg-white p-4 text-xs text-slate-600">
          Current database is a static v2 snapshot (status: <strong>{data.status}</strong>). Run{" "}
          <code>python -m revenueguard.etl_cli replay-sqlite</code> to populate incremental ETL history.
        </div>
      )}
      {data?.initialized && (
        <section className="overflow-x-auto border border-slate-200 bg-white p-4">
          <table className="w-full text-left text-xs tabular-nums">
            <thead className="border-b bg-slate-50">
              <tr>
                <th className="px-2 py-2">Batch ID</th>
                <th className="px-2 py-2">Cutoff</th>
                <th className="px-2 py-2">Status</th>
                <th className="px-2 py-2 text-right">Loaded</th>
                <th className="px-2 py-2 text-right">Quarantined</th>
                <th className="px-2 py-2 text-right">Events</th>
                <th className="px-2 py-2 text-right">Leakage</th>
              </tr>
            </thead>
            <tbody>
              {data.runs.map((r) => (
                <tr key={r.batch_id} className="border-b border-slate-100">
                  <td className="px-2 py-2 font-mono">{r.batch_id}</td>
                  <td className="px-2 py-2">{r.cutoff}</td>
                  <td className="px-2 py-2">{r.status}</td>
                  <td className="px-2 py-2 text-right">{formatInt(r.rows_loaded)}</td>
                  <td className="px-2 py-2 text-right">{formatInt(r.rows_quarantined)}</td>
                  <td className="px-2 py-2 text-right">{formatInt(r.events_total)}</td>
                  <td className="px-2 py-2 text-right">{formatPkr(r.leakage_paisa)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </div>
  );
}
