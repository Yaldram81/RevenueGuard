"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { RefreshCw, Search, ShieldCheck } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api";
import { formatInt } from "@/lib/format";
import {
  Banner,
  EmptyState,
  KpiCard,
  PageHeader,
  SkeletonGrid,
  StatusBadge,
} from "@/components/ui";

interface GovAuditRow {
  audit_id: number;
  request_id: string;
  entity_type: string;
  entity_id: string;
  action: string;
  actor_user_id?: string;
  actor_username: string;
  before_json?: string;
  after_json?: string;
  created_at: string;
}

interface AuthAuditRow {
  audit_id: number;
  action: string;
  target_id: string;
  detail: string;
  created_at: string;
}

interface AuditResp {
  governance_audit: GovAuditRow[];
  auth_audit: AuthAuditRow[];
}

function compactJsonPreview(raw?: string): string {
  if (!raw) return "—";
  try {
    const parsed = JSON.parse(raw) as Record<string, unknown>;
    const entries = Object.entries(parsed).slice(0, 4);
    if (entries.length === 0) return "{}";
    return entries
      .map(([k, v]) => `${k}: ${typeof v === "string" ? v : JSON.stringify(v)}`)
      .join(" · ");
  } catch {
    return raw.slice(0, 120);
  }
}

export default function AuditPage() {
  const [data, setData] = useState<AuditResp | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<"governance" | "auth">("governance");
  const [query, setQuery] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const resp = await apiFetch<AuditResp>("/api/v3/audit/recent");
      setData(resp);
    } catch (ex) {
      setError(ex instanceof ApiError ? ex.message : "Failed to load audit trail");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const q = query.trim().toLowerCase();

  const filteredGov = useMemo(() => {
    const rows = data?.governance_audit ?? [];
    if (!q) return rows;
    return rows.filter((r) =>
      [r.action, r.entity_type, r.entity_id, r.actor_username, r.request_id, r.after_json ?? ""]
        .join(" ")
        .toLowerCase()
        .includes(q)
    );
  }, [data, q]);

  const filteredAuth = useMemo(() => {
    const rows = data?.auth_audit ?? [];
    if (!q) return rows;
    return rows.filter((r) =>
      [r.action, r.target_id, r.detail, r.created_at].join(" ").toLowerCase().includes(q)
    );
  }, [data, q]);

  return (
    <div className="space-y-4">
      <PageHeader
        title="Append-Only Audit History"
        subtitle="Immutable governance state transitions and authentication events protected by database BEFORE UPDATE / BEFORE DELETE triggers."
        badge="Append-Only"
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
      {loading && <SkeletonGrid count={3} />}

      {!loading && data && (
        <>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <KpiCard
              label="Governance Transitions (Recent)"
              value={formatInt(data.governance_audit.length)}
              hint="Case workflow, maker-checker decisions, and ledger postings"
              tone="teal"
            />
            <KpiCard
              label="Authentication Events (Recent)"
              value={formatInt(data.auth_audit.length)}
              hint="Logins, session revocations, and account provisioning"
              tone="navy"
            />
            <KpiCard
              label="Integrity Safeguard"
              value="DB Triggers"
              hint="Local triggers block UPDATE/DELETE (not tamper-proof vs privileged DBA)"
              tone="neutral"
            />
          </div>

          <section className="rounded-md border border-slate-200 bg-white">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-4 py-3">
              <div className="inline-flex rounded border border-slate-200 bg-slate-50 p-0.5 text-xs">
                <button
                  type="button"
                  onClick={() => setTab("governance")}
                  className={`rounded px-3 py-1 font-medium transition-colors ${
                    tab === "governance"
                      ? "bg-white text-slate-900 shadow-sm"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  Governance Audit ({formatInt(filteredGov.length)})
                </button>
                <button
                  type="button"
                  onClick={() => setTab("auth")}
                  className={`rounded px-3 py-1 font-medium transition-colors ${
                    tab === "auth"
                      ? "bg-white text-slate-900 shadow-sm"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  Authentication Audit ({formatInt(filteredAuth.length)})
                </button>
              </div>

              <div className="relative w-full sm:w-72">
                <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
                <input
                  type="search"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Filter by action, actor, entity, request ID..."
                  className="w-full rounded border border-slate-300 bg-white py-1.5 pl-8 pr-2.5 text-xs text-slate-800 placeholder:text-slate-400"
                />
              </div>
            </div>

            {tab === "governance" ? (
              filteredGov.length === 0 ? (
                <div className="p-4">
                  <EmptyState
                    title="No governance audit rows match"
                    detail={
                      q
                        ? "Clear or broaden your search filter."
                        : "Perform a case transition or approve/reject a posting proposal to record an immutable audit entry."
                    }
                  />
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                      <tr>
                        <th className="px-4 py-2.5">Action</th>
                        <th className="px-4 py-2.5">Entity</th>
                        <th className="px-4 py-2.5">Actor</th>
                        <th className="px-4 py-2.5">Request ID</th>
                        <th className="px-4 py-2.5">State Snapshot</th>
                        <th className="px-4 py-2.5">Timestamp (UTC)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {filteredGov.map((a) => (
                        <tr key={a.audit_id} className="hover:bg-slate-50">
                          <td className="px-4 py-2.5">
                            <StatusBadge value={a.action} />
                          </td>
                          <td className="px-4 py-2.5">
                            <div className="font-mono font-medium text-slate-900">{a.entity_id}</div>
                            <div className="text-[11px] text-slate-500">{a.entity_type}</div>
                          </td>
                          <td className="px-4 py-2.5 font-medium text-slate-800">
                            {a.actor_username}
                          </td>
                          <td className="px-4 py-2.5 font-mono text-[11px] text-slate-500">
                            {a.request_id.slice(0, 12)}
                          </td>
                          <td className="max-w-xs truncate px-4 py-2.5 font-mono text-[11px] text-slate-600">
                            {compactJsonPreview(a.after_json)}
                          </td>
                          <td className="whitespace-nowrap px-4 py-2.5 font-mono text-[11px] text-slate-500">
                            {a.created_at}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )
            ) : filteredAuth.length === 0 ? (
              <div className="p-4">
                <EmptyState
                  title="No authentication audit rows match"
                  detail="Clear your search filter to see recent login and provisioning logs."
                />
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                    <tr>
                      <th className="px-4 py-2.5">Action</th>
                      <th className="px-4 py-2.5">Target</th>
                      <th className="px-4 py-2.5">Detail</th>
                      <th className="px-4 py-2.5">Timestamp (UTC)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {filteredAuth.map((a) => (
                      <tr key={a.audit_id} className="hover:bg-slate-50">
                        <td className="px-4 py-2.5">
                          <StatusBadge value={a.action} />
                        </td>
                        <td className="px-4 py-2.5 font-mono text-[11px] text-slate-700">
                          {a.target_id || "—"}
                        </td>
                        <td className="px-4 py-2.5 text-slate-700">{a.detail}</td>
                        <td className="whitespace-nowrap px-4 py-2.5 font-mono text-[11px] text-slate-500">
                          {a.created_at}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            <div className="flex items-center gap-2 border-t border-slate-100 bg-slate-50/60 px-4 py-2 text-[11px] text-slate-500">
              <ShieldCheck className="h-3.5 w-3.5 text-teal-700" />
              Showing the latest 50 records per stream in reverse chronological order.
            </div>
          </section>
        </>
      )}
    </div>
  );
}
