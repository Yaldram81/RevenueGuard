"use client";

import React, { useState } from "react";
import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";
import { formatInt, formatPkr } from "@/lib/format";
import type { DailyPoint } from "@/lib/types";

export function PageHeader({
  title,
  subtitle,
  badge,
  actions,
}: {
  title: string;
  subtitle: string;
  badge?: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="mb-5 flex flex-wrap items-start justify-between gap-3 border-b border-slate-200 pb-4">
      <div>
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">{title}</h1>
          {badge && (
            <span className="rounded border border-slate-200 bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
              {badge}
            </span>
          )}
        </div>
        <p className="mt-1 text-xs leading-relaxed text-slate-600">{subtitle}</p>
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  );
}

type Tone = "neutral" | "teal" | "amber" | "red" | "navy";

const TONE_STYLES: Record<Tone, string> = {
  neutral: "border-t-slate-300",
  teal: "border-t-teal-600",
  amber: "border-t-amber-500",
  red: "border-t-rose-600",
  navy: "border-t-navy-800",
};

export function KpiCard({
  label,
  value,
  hint,
  tone = "neutral",
}: {
  label: string;
  value: string;
  hint?: string;
  tone?: Tone;
}) {
  return (
    <div
      className={`rounded-md border border-slate-200 border-t-2 ${TONE_STYLES[tone]} bg-white p-4 shadow-[0_1px_2px_rgba(15,23,42,0.04)] transition-colors hover:border-slate-300`}
    >
      <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">{label}</div>
      <div className="mt-1.5 text-2xl font-bold tracking-tight tabular-nums text-slate-900">
        {value}
      </div>
      {hint && <div className="mt-1.5 text-[11px] text-slate-500">{hint}</div>}
    </div>
  );
}

const BADGE_MAP: Record<string, string> = {
  Open: "border-amber-200 bg-amber-50 text-amber-900",
  open: "border-amber-200 bg-amber-50 text-amber-900",
  Investigating: "border-sky-200 bg-sky-50 text-sky-900",
  assigned_investigating: "border-sky-200 bg-sky-50 text-sky-900",
  pending_review: "border-indigo-200 bg-indigo-50 text-indigo-900",
  reopened: "border-orange-200 bg-orange-50 text-orange-900",
  Resolved: "border-emerald-200 bg-emerald-50 text-emerald-900",
  resolved: "border-emerald-200 bg-emerald-50 text-emerald-900",
  "False positive": "border-slate-200 bg-slate-100 text-slate-700",
  false_positive: "border-slate-200 bg-slate-100 text-slate-700",
  Pending: "border-amber-200 bg-amber-50 text-amber-900",
  Approved: "border-emerald-200 bg-emerald-50 text-emerald-900",
  Blocked: "border-rose-200 bg-rose-50 text-rose-900",
  Rejected: "border-slate-200 bg-slate-100 text-slate-700",
  Critical: "border-rose-300 bg-rose-50 text-rose-900",
  High: "border-rose-200 bg-rose-50 text-rose-800",
  Medium: "border-amber-200 bg-amber-50 text-amber-800",
  Low: "border-slate-200 bg-slate-50 text-slate-700",
  Admin: "border-navy-700/30 bg-slate-100 text-navy-900",
  Manager: "border-teal-300 bg-teal-50 text-teal-900",
  Analyst: "border-sky-200 bg-sky-50 text-sky-900",
  Viewer: "border-slate-200 bg-slate-50 text-slate-700",
  applied: "border-emerald-200 bg-emerald-50 text-emerald-900",
  reconciled: "border-teal-200 bg-teal-50 text-teal-900",
  Detective: "border-sky-200 bg-sky-50 text-sky-900",
  Preventive: "border-teal-200 bg-teal-50 text-teal-900",
};

export function StatusBadge({ value }: { value: string }) {
  const cls = BADGE_MAP[value] ?? "border-slate-200 bg-slate-50 text-slate-700";
  return (
    <span className={`inline-flex items-center rounded border px-2 py-0.5 text-[11px] font-medium ${cls}`}>
      {value.replaceAll("_", " ")}
    </span>
  );
}

export function Banner({
  kind = "info",
  message,
  onDismiss,
}: {
  kind?: "error" | "success" | "warning" | "info";
  message: string;
  onDismiss?: () => void;
}) {
  const styles = {
    error: "border-rose-300 bg-rose-50 text-rose-900",
    success: "border-emerald-300 bg-emerald-50 text-emerald-900",
    warning: "border-amber-300 bg-amber-50 text-amber-950",
    info: "border-slate-200 bg-slate-100 text-slate-800",
  }[kind];
  const Icon = kind === "error" ? AlertCircle : kind === "success" ? CheckCircle2 : Info;
  return (
    <div
      role={kind === "error" ? "alert" : "status"}
      className={`flex items-start justify-between gap-2 rounded-md border px-3.5 py-2.5 text-xs ${styles}`}
    >
      <div className="flex items-start gap-2">
        <Icon className="mt-0.5 h-4 w-4 shrink-0" />
        <span>{message}</span>
      </div>
      {onDismiss && (
        <button type="button" aria-label="Dismiss message" onClick={onDismiss} className="opacity-70 hover:opacity-100">
          <X className="h-3.5 w-3.5" />
        </button>
      )}
    </div>
  );
}

export function SkeletonGrid({ count = 4 }: { count?: number }) {
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
      {Array.from({ length: count }).map((_, i) => (
        <div key={i} className="animate-pulse rounded-md border border-slate-200 bg-white p-4">
          <div className="h-3 w-24 rounded bg-slate-200" />
          <div className="mt-3 h-7 w-36 rounded bg-slate-200" />
          <div className="mt-2 h-3 w-28 rounded bg-slate-100" />
        </div>
      ))}
    </div>
  );
}

export function EmptyState({ title, detail }: { title: string; detail: string }) {
  return (
    <div className="rounded-md border border-dashed border-slate-300 bg-white px-6 py-10 text-center">
      <div className="text-sm font-semibold text-slate-800">{title}</div>
      <p className="mt-1 text-xs text-slate-500">{detail}</p>
    </div>
  );
}

export function HorizontalBarList({
  items,
  colorClass = "bg-teal-600",
  onItemClick,
}: {
  items: Array<{ label: string; sublabel?: string; valuePaisa: number }>;
  colorClass?: string;
  onItemClick?: (label: string) => void;
}) {
  const maxVal = Math.max(1, ...items.map((x) => x.valuePaisa));
  if (items.length === 0) {
    return <p className="py-4 text-xs text-slate-500">No records in selected filter scope.</p>;
  }
  return (
    <div className="space-y-3">
      {items.map((item) => {
        const pct = Math.max(2, Math.round((item.valuePaisa / maxVal) * 100));
        const inner = (
          <>
            <div className="flex items-baseline justify-between gap-2 text-xs">
              <div className="min-w-0 truncate">
                <span className="font-medium text-slate-800">{item.label}</span>
                {item.sublabel && <span className="ml-1.5 text-[11px] text-slate-500">{item.sublabel}</span>}
              </div>
              <span className="shrink-0 font-semibold tabular-nums text-slate-900">
                {formatPkr(item.valuePaisa)}
              </span>
            </div>
            <div className="mt-1.5 h-2 w-full overflow-hidden rounded-sm bg-slate-100">
              <div className={`h-full ${colorClass}`} style={{ width: `${pct}%` }} />
            </div>
          </>
        );
        return onItemClick ? (
          <button
            key={item.label}
            type="button"
            onClick={() => onItemClick(item.label)}
            className="block w-full rounded p-1 text-left transition-colors hover:bg-slate-50"
          >
            {inner}
          </button>
        ) : (
          <div key={item.label}>{inner}</div>
        );
      })}
    </div>
  );
}

export function InteractiveTrendChart({ data }: { data: DailyPoint[] }) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  if (data.length === 0) {
    return <EmptyState title="No trend data" detail="Adjust date, region, product, or channel filters." />;
  }

  const W = 680;
  const H = 220;
  const padL = 62;
  const padR = 16;
  const padT = 14;
  const padB = 30;
  const innerW = W - padL - padR;
  const innerH = H - padT - padB;
  const maxVal = Math.max(100, ...data.map((d) => Math.max(d.expected_paisa, d.primary_billed_paisa)));
  const xOf = (i: number) => padL + (i / Math.max(1, data.length - 1)) * innerW;
  const yOf = (v: number) => padT + innerH - (v / maxVal) * innerH;

  const expPath = data.map((d, i) => `${i === 0 ? "M" : "L"}${xOf(i).toFixed(1)},${yOf(d.expected_paisa).toFixed(1)}`).join(" ");
  const billPath = data.map((d, i) => `${i === 0 ? "M" : "L"}${xOf(i).toFixed(1)},${yOf(d.primary_billed_paisa).toFixed(1)}`).join(" ");

  const active = hoverIdx !== null ? data[hoverIdx] : null;

  return (
    <div>
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-[11px]">
        <div className="flex items-center gap-4 text-slate-600">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-0.5 w-4 bg-teal-700" />
            Expected charges
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-0.5 w-4 border-t-2 border-dashed border-navy-700" />
            Primary billed
          </span>
        </div>
        <div className="min-h-[18px] tabular-nums text-slate-700">
          {active ? (
            <span>
              <strong>{active.date}</strong> · {formatInt(active.events)} events · Expected{" "}
              <strong>{formatPkr(active.expected_paisa)}</strong> · Billed{" "}
              <strong>{formatPkr(active.primary_billed_paisa)}</strong>
            </span>
          ) : (
            <span className="text-slate-400">Hover chart to inspect exact daily PKR values</span>
          )}
        </div>
      </div>

      <svg
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        aria-label="Daily expected and primary billed charges in PKR"
        className="h-56 w-full select-none"
        onMouseLeave={() => setHoverIdx(null)}
      >
        {[0, 0.25, 0.5, 0.75, 1].map((frac) => {
          const y = padT + innerH * (1 - frac);
          const pkrK = Math.round((maxVal * frac) / 100000);
          return (
            <g key={frac}>
              <line x1={padL} y1={y} x2={W - padR} y2={y} stroke="#e2e8f0" strokeWidth="1" />
              <text x={padL - 8} y={y + 3} textAnchor="end" fontSize="10" fill="#64748b">
                {pkrK}k
              </text>
            </g>
          );
        })}

        <path d={expPath} fill="none" stroke="#0f766e" strokeWidth="2.2" strokeLinejoin="round" />
        <path d={billPath} fill="none" stroke="#1e3a4f" strokeWidth="1.6" strokeDasharray="4 3" strokeLinejoin="round" />

        {hoverIdx !== null && active && (
          <g>
            <line
              x1={xOf(hoverIdx)}
              y1={padT}
              x2={xOf(hoverIdx)}
              y2={padT + innerH}
              stroke="#94a3b8"
              strokeDasharray="2 2"
            />
            <circle cx={xOf(hoverIdx)} cy={yOf(active.expected_paisa)} r="4" fill="#0f766e" />
            <circle cx={xOf(hoverIdx)} cy={yOf(active.primary_billed_paisa)} r="3.5" fill="#1e3a4f" />
          </g>
        )}

        {/* Invisible hover columns for precise date scrubbing */}
        {data.map((d, i) => {
          const sliceW = innerW / Math.max(1, data.length);
          return (
            <rect
              key={d.date}
              x={xOf(i) - sliceW / 2}
              y={padT}
              width={Math.max(4, sliceW)}
              height={innerH}
              fill="transparent"
              onMouseEnter={() => setHoverIdx(i)}
            />
          );
        })}

        <text x={padL} y={H - 8} fontSize="10" fill="#64748b">
          {data[0]?.date}
        </text>
        <text x={padL + innerW / 2} y={H - 8} textAnchor="middle" fontSize="10" fill="#64748b">
          {data[Math.floor(data.length / 2)]?.date}
        </text>
        <text x={W - padR} y={H - 8} textAnchor="end" fontSize="10" fill="#64748b">
          {data[data.length - 1]?.date}
        </text>
      </svg>
    </div>
  );
}
