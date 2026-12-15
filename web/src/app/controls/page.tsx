"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import type { ControlCatalogEntry } from "@/lib/types";
import { EmptyState, PageHeader, SkeletonGrid, StatusBadge } from "@/components/ui";

export default function ControlsPage() {
  const [controls, setControls] = useState<ControlCatalogEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [family, setFamily] = useState("");
  const [ctrlType, setCtrlType] = useState("");

  useEffect(() => {
    void apiFetch<{ controls: ControlCatalogEntry[] }>("/api/v3/controls/catalog")
      .then((r) => setControls(r.controls))
      .finally(() => setLoading(false));
  }, []);

  const families = Array.from(new Set(controls.map((c) => c.financial_family))).sort();
  const filtered = controls.filter((c) => {
    if (family && c.financial_family !== family) return false;
    if (ctrlType && c.control_type !== ctrlType) return false;
    if (search.trim()) {
      const q = search.trim().toLowerCase();
      return (
        c.control_id.toLowerCase().includes(q) ||
        c.name.toLowerCase().includes(q) ||
        c.owner.toLowerCase().includes(q) ||
        c.description.toLowerCase().includes(q)
      );
    }
    return true;
  });

  return (
    <div className="space-y-4">
      <PageHeader
        title="Versioned Control Catalog"
        subtitle="Allow-listed deterministic controls (RA01–RA08 v1 golden contract + RA09–RA16 v2 extended controls). No arbitrary user SQL."
        badge={`${controls.length} Controls`}
      />

      <div className="flex flex-wrap items-center gap-2 rounded-md border border-slate-200 bg-white p-3 text-xs">
        <input
          type="text"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search ID, name, owner, description..."
          className="min-w-[240px] flex-1 rounded border border-slate-300 px-2.5 py-1.5"
        />
        <select
          aria-label="Filter by financial family"
          value={family}
          onChange={(e) => setFamily(e.target.value)}
          className="rounded border border-slate-300 bg-white px-2.5 py-1.5"
        >
          <option value="">All families</option>
          {families.map((f) => (
            <option key={f} value={f}>{f}</option>
          ))}
        </select>
        <select
          aria-label="Filter by control type"
          value={ctrlType}
          onChange={(e) => setCtrlType(e.target.value)}
          className="rounded border border-slate-300 bg-white px-2.5 py-1.5"
        >
          <option value="">All types</option>
          <option value="Detective">Detective</option>
          <option value="Preventive">Preventive</option>
        </select>
        <span className="ml-auto text-[11px] text-slate-500">
          Showing <strong>{filtered.length}</strong> of {controls.length}
        </span>
      </div>

      {loading ? (
        <SkeletonGrid count={4} />
      ) : filtered.length === 0 ? (
        <EmptyState title="No matching controls" detail="Adjust search or family filters." />
      ) : (
        <section className="overflow-x-auto rounded-md border border-slate-200 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
          <table className="w-full text-left text-xs">
            <thead className="border-b bg-slate-50 text-[11px] text-slate-600">
              <tr>
                <th className="px-3 py-2.5 font-semibold">ID / Version</th>
                <th className="px-3 py-2.5 font-semibold">Control & Assumptions</th>
                <th className="px-3 py-2.5 font-semibold">Family</th>
                <th className="px-3 py-2.5 font-semibold">Owner</th>
                <th className="px-3 py-2.5 font-semibold">Type & Severity</th>
                <th className="px-3 py-2.5 font-semibold">False-Positive Conditions</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((c) => (
                <tr key={c.control_id} className="border-b border-slate-100 align-top hover:bg-slate-50">
                  <td className="whitespace-nowrap px-3 py-3">
                    <div className="font-mono text-xs font-bold text-teal-800">{c.control_id}</div>
                    <div className="mt-0.5 text-[10px] text-slate-400">v{c.version}</div>
                  </td>
                  <td className="px-3 py-3">
                    <div className="font-semibold text-slate-900">{c.name}</div>
                    <div className="mt-0.5 text-[11px] text-slate-600">{c.description}</div>
                    <div className="mt-1 text-[10px] text-slate-500">
                      <em>Assumptions:</em> {c.assumptions}
                    </div>
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 text-slate-700">{c.financial_family}</td>
                  <td className="whitespace-nowrap px-3 py-3 text-slate-700">{c.owner}</td>
                  <td className="whitespace-nowrap px-3 py-3">
                    <div className="flex flex-col gap-1">
                      <StatusBadge value={c.control_type} />
                      <StatusBadge value={c.severity} />
                    </div>
                  </td>
                  <td className="px-3 py-3 text-[11px] text-slate-600">{c.false_positive_conditions}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </div>
  );
}
