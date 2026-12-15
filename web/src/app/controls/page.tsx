"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import type { ControlCatalogEntry } from "@/lib/types";

export default function ControlsPage() {
  const [controls, setControls] = useState<ControlCatalogEntry[]>([]);

  useEffect(() => {
    void apiFetch<{ controls: ControlCatalogEntry[] }>("/api/v3/controls/catalog").then((r) =>
      setControls(r.controls)
    );
  }, []);

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-semibold text-slate-900">Versioned Control Catalog (RA01–RA16)</h1>
        <p className="text-xs text-slate-600">
          Allow-listed deterministic controls with explicit owners, assumptions, and false-positive conditions.
        </p>
      </div>
      <section className="overflow-x-auto border border-slate-200 bg-white">
        <table className="w-full text-left text-xs">
          <thead className="border-b bg-slate-50 text-slate-600">
            <tr>
              <th className="px-3 py-2">ID / Version</th>
              <th className="px-3 py-2">Control</th>
              <th className="px-3 py-2">Family</th>
              <th className="px-3 py-2">Owner</th>
              <th className="px-3 py-2">Type</th>
              <th className="px-3 py-2">False-Positive Conditions</th>
            </tr>
          </thead>
          <tbody>
            {controls.map((c) => (
              <tr key={c.control_id} className="border-b border-slate-100">
                <td className="px-3 py-2 font-mono font-semibold text-teal-800">
                  {c.control_id} <span className="text-slate-400">v{c.version}</span>
                </td>
                <td className="px-3 py-2">
                  <div className="font-medium text-slate-900">{c.name}</div>
                  <div className="text-[11px] text-slate-500">{c.description}</div>
                </td>
                <td className="px-3 py-2">{c.financial_family}</td>
                <td className="px-3 py-2">{c.owner}</td>
                <td className="px-3 py-2">{c.control_type}</td>
                <td className="px-3 py-2 text-slate-600">{c.false_positive_conditions}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
