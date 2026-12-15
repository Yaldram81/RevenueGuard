"use client";

import React from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { RotateCcw, SlidersHorizontal } from "lucide-react";

const REGIONS = ["Islamabad", "Karachi", "Lahore", "Multan", "Peshawar", "Quetta", "Rawalpindi"];
const PRODUCTS = ["Bundle", "Data", "SMS", "Voice"];
const CHANNELS = ["App", "Retail", "USSD", "Web"];

const PRESETS = [
  { label: "Full Window", start: "2026-09-01", end: "2026-12-14" },
  { label: "Post-Tariff (Oct 20+)", start: "2026-10-20", end: "2026-12-14" },
  { label: "Last 30d", start: "2026-11-15", end: "2026-12-14" },
  { label: "Last 14d", start: "2026-12-01", end: "2026-12-14" },
];

export function FilterBar({ snapshotCutoff }: { snapshotCutoff?: string }) {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();

  const curStart = params.get("start") ?? "2026-09-01";
  const curEnd = params.get("end") ?? "2026-12-14";
  const curRegion = params.get("region") ?? "";
  const curProduct = params.get("product") ?? "";
  const curChannel = params.get("channel") ?? "";

  const activeCount =
    (curStart !== "2026-09-01" ? 1 : 0) +
    (curEnd !== "2026-12-14" ? 1 : 0) +
    (curRegion ? 1 : 0) +
    (curProduct ? 1 : 0) +
    (curChannel ? 1 : 0);

  const update = (updates: Record<string, string>) => {
    const next = new URLSearchParams(params.toString());
    Object.entries(updates).forEach(([key, value]) => {
      if (value) next.set(key, value);
      else next.delete(key);
    });
    const qs = next.toString();
    router.replace(qs ? `${pathname}?${qs}` : pathname);
  };

  const reset = () => router.replace(pathname);

  return (
    <div className="mb-5 rounded-md border border-slate-200 bg-white p-3.5 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
      <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-2 text-[11px]">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="inline-flex items-center gap-1 font-semibold text-slate-700">
            <SlidersHorizontal className="h-3.5 w-3.5 text-teal-700" />
            Scope Filters
          </span>
          {activeCount > 0 && (
            <span className="rounded bg-teal-50 px-1.5 py-0.5 text-[10px] font-semibold text-teal-800">
              {activeCount} active
            </span>
          )}
          <span className="mx-1 text-slate-300">|</span>
          {PRESETS.map((p) => {
            const selected = curStart === p.start && curEnd === p.end;
            return (
              <button
                key={p.label}
                type="button"
                onClick={() => update({ start: p.start, end: p.end })}
                className={`rounded px-2 py-0.5 text-[11px] font-medium transition-colors ${
                  selected
                    ? "bg-navy-900 text-white"
                    : "bg-slate-100 text-slate-600 hover:bg-slate-200 hover:text-slate-900"
                }`}
              >
                {p.label}
              </button>
            );
          })}
        </div>
        {snapshotCutoff && (
          <span className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[10px] text-slate-600">
            Cutoff (excl.): <strong className="font-mono text-slate-800">{snapshotCutoff}</strong>
          </span>
        )}
      </div>

      <div className="flex flex-wrap items-end gap-3 text-xs">
        <label className="flex flex-col gap-1">
          <span className="text-[11px] font-medium text-slate-500">From</span>
          <input
            type="date"
            value={curStart}
            min="2026-09-01"
            max="2026-12-14"
            onChange={(e) => update({ start: e.target.value })}
            className="rounded border border-slate-300 px-2.5 py-1.5 text-slate-900"
          />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-[11px] font-medium text-slate-500">Through</span>
          <input
            type="date"
            value={curEnd}
            min="2026-09-01"
            max="2026-12-14"
            onChange={(e) => update({ end: e.target.value })}
            className="rounded border border-slate-300 px-2.5 py-1.5 text-slate-900"
          />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-[11px] font-medium text-slate-500">Region</span>
          <select
            aria-label="Region filter"
            value={curRegion}
            onChange={(e) => update({ region: e.target.value })}
            className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-slate-900"
          >
            <option value="">All regions</option>
            {REGIONS.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-[11px] font-medium text-slate-500">Product</span>
          <select
            aria-label="Product filter"
            value={curProduct}
            onChange={(e) => update({ product: e.target.value })}
            className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-slate-900"
          >
            <option value="">All products</option>
            {PRODUCTS.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-[11px] font-medium text-slate-500">Channel</span>
          <select
            aria-label="Channel filter"
            value={curChannel}
            onChange={(e) => update({ channel: e.target.value })}
            className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-slate-900"
          >
            <option value="">All channels</option>
            {CHANNELS.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </label>
        <button
          type="button"
          onClick={reset}
          disabled={activeCount === 0}
          className="inline-flex items-center gap-1 rounded border border-slate-300 bg-slate-50 px-3 py-1.5 font-medium text-slate-700 transition-colors hover:bg-slate-100 disabled:opacity-40"
        >
          <RotateCcw className="h-3.5 w-3.5" />
          Reset
        </button>
      </div>
    </div>
  );
}
