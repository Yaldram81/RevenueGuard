"use client";

import React from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

const REGIONS = ["Islamabad", "Karachi", "Lahore", "Multan", "Peshawar", "Quetta", "Rawalpindi"];
const PRODUCTS = ["Bundle", "Data", "SMS", "Voice"];
const CHANNELS = ["App", "Retail", "USSD", "Web"];

export function FilterBar({ snapshotCutoff }: { snapshotCutoff?: string }) {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();

  const update = (key: string, value: string) => {
    const next = new URLSearchParams(params.toString());
    if (value) next.set(key, value);
    else next.delete(key);
    const qs = next.toString();
    router.replace(qs ? `${pathname}?${qs}` : pathname);
  };

  const reset = () => router.replace(pathname);

  return (
    <div className="mb-4 flex flex-wrap items-end gap-3 border border-slate-200 bg-white p-3 text-xs">
      <label className="flex flex-col gap-1">
        <span className="font-medium text-slate-600">From</span>
        <input
          type="date"
          value={params.get("start") ?? "2026-09-01"}
          min="2026-09-01"
          max="2026-12-14"
          onChange={(e) => update("start", e.target.value)}
          className="border border-slate-300 px-2 py-1 text-slate-900"
        />
      </label>
      <label className="flex flex-col gap-1">
        <span className="font-medium text-slate-600">Through</span>
        <input
          type="date"
          value={params.get("end") ?? "2026-12-14"}
          min="2026-09-01"
          max="2026-12-14"
          onChange={(e) => update("end", e.target.value)}
          className="border border-slate-300 px-2 py-1 text-slate-900"
        />
      </label>
      <label className="flex flex-col gap-1">
        <span className="font-medium text-slate-600">Region</span>
        <select
          aria-label="Region filter"
          value={params.get("region") ?? ""}
          onChange={(e) => update("region", e.target.value)}
          className="border border-slate-300 bg-white px-2 py-1 text-slate-900"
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
        <span className="font-medium text-slate-600">Product</span>
        <select
          aria-label="Product filter"
          value={params.get("product") ?? ""}
          onChange={(e) => update("product", e.target.value)}
          className="border border-slate-300 bg-white px-2 py-1 text-slate-900"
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
        <span className="font-medium text-slate-600">Channel</span>
        <select
          aria-label="Channel filter"
          value={params.get("channel") ?? ""}
          onChange={(e) => update("channel", e.target.value)}
          className="border border-slate-300 bg-white px-2 py-1 text-slate-900"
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
        className="border border-slate-300 bg-slate-100 px-3 py-1 font-medium text-slate-700 hover:bg-slate-200"
      >
        Reset
      </button>
      {snapshotCutoff && (
        <span className="ml-auto text-[11px] text-slate-500">
          Snapshot cutoff (excl.): <strong className="text-slate-700">{snapshotCutoff}</strong>
        </span>
      )}
    </div>
  );
}
