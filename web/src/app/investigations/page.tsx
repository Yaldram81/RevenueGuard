"use client";

import React, { useCallback, useEffect, useState } from "react";
import { X } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api";
import { formatInt, formatPkr } from "@/lib/format";
import type { CaseItem, CasesResponse } from "@/lib/types";
import { useAuth } from "@/components/AuthProvider";

interface GovCaseDetail {
  snapshot_cutoff: string;
  case: CaseItem;
  evidence: Record<string, string | number | null>;
  ledgers: Record<string, Array<Record<string, string | number | null>>>;
  related_cases: Array<{ related_case_id: string; relation_type: string; created_at: string }>;
  simulated_corrections: Array<{
    correction_id: string;
    kind: string;
    amount_paisa: number;
    created_at: string;
  }>;
  governance: {
    workflow_state: string;
    owner_username: string;
    priority: string;
    sla_due_at: string;
    sla_breached: boolean;
    reason_code: string;
    disposition: string;
    root_cause_hypothesis: string;
    verified_finding: string;
    version: number;
  };
  audit: Array<{
    audit_id: number;
    action: string;
    actor_username: string;
    created_at: string;
    after_json: string;
  }>;
}

type TrayTab = "evidence" | "copilot" | "governance" | "audit";

export default function InvestigationsPage() {
  const { user } = useAuth();
  const [items, setItems] = useState<CaseItem[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [statusFilter, setStatusFilter] = useState("");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<GovCaseDetail | null>(null);
  const [trayTab, setTrayTab] = useState<TrayTab>("evidence");
  const [brief, setBrief] = useState("");
  const [copilot, setCopilot] = useState<{
    mode: string;
    discrepancy_paisa: number | null;
    uncertainty: string;
    observations: Array<{ text: string; evidence_id: string }>;
    hypotheses: string[];
    recommended_checks: string[];
    missing_evidence: string[];
    citations: string[];
    warnings: string[];
    fallback_reason: string | null;
  } | null>(null);
  const [wfState, setWfState] = useState("assigned_investigating");
  const [owner, setOwner] = useState("");
  const [note, setNote] = useState("");
  const [finding, setFinding] = useState("");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const loadQueue = useCallback(async () => {
    const qs = new URLSearchParams({ limit: "20", offset: String(offset) });
    if (statusFilter) qs.set("status", statusFilter);
    if (search.trim()) qs.set("q", search.trim());
    const res = await apiFetch<CasesResponse>(`/api/v3/cases?${qs.toString()}`);
    setItems(res.items);
    setTotal(res.total);
  }, [offset, statusFilter, search]);

  useEffect(() => {
    void loadQueue();
  }, [loadQueue]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setSelected(null);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const openCase = async (caseId: string) => {
    setMsg("");
    setErr("");
    setTrayTab("evidence");
    try {
      const detail = await apiFetch<GovCaseDetail>(
        `/api/v3/governance/cases/${encodeURIComponent(caseId)}`
      );
      let briefTxt = "";
      try {
        briefTxt = await apiFetch<string>(
          `/api/v3/governance/cases/${encodeURIComponent(caseId)}/brief`
        );
      } catch (briefErr) {
        briefTxt =
          briefErr instanceof ApiError
            ? `${briefErr.message} (Sign in as Viewer, Analyst, or Manager to view briefs.)`
            : "Brief unavailable.";
      }
      setSelected(detail);
      setBrief(briefTxt);
      setCopilot(null);
      setWfState(detail.governance.workflow_state);
      setOwner(detail.governance.owner_username || user?.username || "");
      setFinding(detail.governance.verified_finding || "");
      setNote("");
    } catch (ex) {
      setErr(ex instanceof ApiError ? ex.message : "Failed to load case detail");
    }
  };

  const runCopilot = async () => {
    if (!selected || !user) return;
    setErr("");
    try {
      const res = await apiFetch<typeof copilot>("/api/v3/copilot/investigate", {
        method: "POST",
        csrfToken: user.csrf_token,
        body: {
          case_id: selected.case.case_id,
          expected_snapshot_cutoff: selected.snapshot_cutoff,
        },
      });
      setCopilot(res);
    } catch (ex) {
      setErr(ex instanceof ApiError ? ex.message : "Copilot request failed");
    }
  };

  const saveTransition = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selected || !user) return;
    setMsg("");
    setErr("");
    try {
      const updated = await apiFetch<GovCaseDetail>(
        `/api/v3/governance/cases/${encodeURIComponent(selected.case.case_id)}`,
        {
          method: "PATCH",
          csrfToken: user.csrf_token,
          body: {
            workflow_state: wfState,
            owner_username: owner,
            priority: selected.governance.priority,
            reason_code: selected.governance.reason_code || "BILLING_DROP",
            disposition: selected.governance.disposition || "OPEN",
            root_cause_hypothesis: selected.governance.root_cause_hypothesis || "",
            verified_finding: finding,
            note,
            version: selected.governance.version,
          },
        }
      );
      setSelected(updated);
      setMsg("Governance transition recorded.");
      void loadQueue();
    } catch (ex) {
      setErr(ex instanceof ApiError ? ex.message : "Update failed");
    }
  };

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-semibold text-slate-900">Investigation Queue & Case Governance</h1>
        <p className="text-xs text-slate-600">
          Server-side paged queue ({formatInt(total)} cases). Click any Case ID to open the side inspection tray.
        </p>
      </div>

      <div className="flex flex-wrap gap-2 border border-slate-200 bg-white p-3 text-xs">
        <select
          aria-label="Case status filter"
          value={statusFilter}
          onChange={(e) => {
            setOffset(0);
            setStatusFilter(e.target.value);
          }}
          className="border border-slate-300 bg-white px-2 py-1.5"
        >
          <option value="">All statuses</option>
          <option value="Open">Open</option>
          <option value="Investigating">Investigating</option>
          <option value="Resolved">Resolved</option>
          <option value="False positive">False positive</option>
        </select>
        <input
          type="text"
          placeholder="Search case ID, title, owner..."
          value={search}
          onChange={(e) => {
            setOffset(0);
            setSearch(e.target.value);
          }}
          className="min-w-[220px] border border-slate-300 px-2.5 py-1.5"
        />
      </div>

      {err && !selected && (
        <div role="alert" className="border border-red-300 bg-red-50 px-3 py-2 text-xs text-red-800">
          {err}
        </div>
      )}

      <section className="overflow-x-auto border border-slate-200 bg-white">
        <table className="w-full text-left text-xs tabular-nums">
          <thead className="border-b bg-slate-50 text-slate-600">
            <tr>
              <th className="px-3 py-2">Case ID</th>
              <th className="px-3 py-2">Title</th>
              <th className="px-3 py-2">Region / Product</th>
              <th className="px-3 py-2">Severity</th>
              <th className="px-3 py-2">Status</th>
              <th className="px-3 py-2 text-right">Exposure</th>
            </tr>
          </thead>
          <tbody>
            {items.map((c) => {
              const isSelected = selected?.case.case_id === c.case_id;
              return (
                <tr
                  key={c.case_id}
                  className={`border-b border-slate-100 hover:bg-slate-50 ${
                    isSelected ? "bg-teal-50/60" : ""
                  }`}
                >
                  <td className="px-3 py-2">
                    <button
                      type="button"
                      onClick={() => void openCase(c.case_id)}
                      className="font-mono font-semibold text-teal-700 underline hover:text-teal-900"
                    >
                      {c.case_id}
                    </button>
                  </td>
                  <td className="px-3 py-2">{c.title}</td>
                  <td className="px-3 py-2">
                    {c.region} / {c.product}
                  </td>
                  <td className="px-3 py-2">{c.severity}</td>
                  <td className="px-3 py-2">{c.status}</td>
                  <td className="px-3 py-2 text-right">{formatPkr(c.exposure_paisa)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
        <div className="flex items-center justify-between border-t border-slate-200 px-3 py-2 text-xs">
          <button
            type="button"
            disabled={offset === 0}
            onClick={() => setOffset(Math.max(0, offset - 20))}
            className="border border-slate-300 px-2.5 py-1 disabled:opacity-40"
          >
            Previous
          </button>
          <span>
            Showing {total ? offset + 1 : 0}–{Math.min(offset + 20, total)} of {formatInt(total)}
          </span>
          <button
            type="button"
            disabled={offset + 20 >= total}
            onClick={() => setOffset(offset + 20)}
            className="border border-slate-300 px-2.5 py-1 disabled:opacity-40"
          >
            Next
          </button>
        </div>
      </section>

      {/* Slide-Over Case View Tray */}
      {selected && (
        <div className="fixed inset-0 z-40 flex justify-end" role="dialog" aria-modal="true" aria-label={`Case ${selected.case.case_id}`}>
          <button
            type="button"
            aria-label="Close case tray"
            onClick={() => setSelected(null)}
            className="flex-1 bg-slate-900/35"
          />
          <aside className="flex h-full w-full max-w-2xl flex-col border-l border-slate-300 bg-white shadow-2xl">
            {/* Sticky Tray Header */}
            <div className="flex items-start justify-between border-b border-slate-200 bg-slate-50 px-5 py-4">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-sm font-bold text-slate-900">
                    {selected.case.case_id}
                  </span>
                  <span className="border border-slate-300 bg-white px-2 py-0.5 text-[11px] font-semibold text-slate-700">
                    {selected.governance.workflow_state}
                  </span>
                  <span className="border border-teal-300 bg-teal-50 px-2 py-0.5 text-[11px] font-semibold text-teal-800">
                    {selected.governance.priority}
                  </span>
                  {selected.governance.sla_breached && (
                    <span className="border border-red-300 bg-red-50 px-2 py-0.5 text-[11px] font-semibold text-red-800">
                      SLA Breached
                    </span>
                  )}
                </div>
                <p className="mt-1 text-xs font-medium text-slate-700">{selected.case.title}</p>
                <p className="mt-0.5 text-[11px] text-slate-500">
                  Exposure: <strong>{formatPkr(selected.case.exposure_paisa)}</strong> · Owner:{" "}
                  <strong>{selected.governance.owner_username || "Unassigned"}</strong> · v
                  {selected.governance.version}
                </p>
              </div>
              <button
                type="button"
                aria-label="Close tray"
                onClick={() => setSelected(null)}
                className="border border-slate-300 bg-white p-1.5 text-slate-600 hover:bg-slate-100 hover:text-slate-900"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {/* Tray Tabs */}
            <div className="flex border-b border-slate-200 bg-white px-4 text-xs">
              {(
                [
                  ["evidence", "Evidence & Ledgers"],
                  ["copilot", "Brief & Copilot"],
                  ["governance", "Governance Action"],
                  ["audit", `Audit (${selected.audit.length})`],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setTrayTab(key)}
                  className={`border-b-2 px-3 py-2.5 font-semibold ${
                    trayTab === key
                      ? "border-teal-700 text-teal-700"
                      : "border-transparent text-slate-500 hover:text-slate-800"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>

            {/* Scrollable Tray Body */}
            <div className="flex-1 overflow-y-auto p-5 text-xs">
              {err && (
                <div role="alert" className="mb-3 border border-red-300 bg-red-50 px-3 py-2 text-red-800">
                  {err}
                </div>
              )}
              {msg && (
                <div className="mb-3 border border-teal-300 bg-teal-50 px-3 py-2 text-teal-800">
                  {msg}
                </div>
              )}

              {trayTab === "evidence" && (
                <div className="space-y-4">
                  <div className="grid grid-cols-3 gap-2 tabular-nums">
                    <div className="border border-slate-200 bg-slate-50 p-2.5">
                      <div className="text-[10px] uppercase text-slate-500">Expected Charge</div>
                      <div className="mt-0.5 font-semibold text-slate-900">
                        {formatPkr(Number(selected.evidence.expected_paisa ?? 0))}
                      </div>
                    </div>
                    <div className="border border-slate-200 bg-slate-50 p-2.5">
                      <div className="text-[10px] uppercase text-slate-500">Primary Billed</div>
                      <div className="mt-0.5 font-semibold text-slate-900">
                        {formatPkr(Number(selected.evidence.primary_billed_paisa ?? 0))}
                      </div>
                    </div>
                    <div className="border border-slate-200 bg-slate-50 p-2.5">
                      <div className="text-[10px] uppercase text-slate-500">Primary Paid</div>
                      <div className="mt-0.5 font-semibold text-slate-900">
                        {formatPkr(Number(selected.evidence.paid_paisa ?? 0))}
                      </div>
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-2 border border-slate-200 p-3 text-[11px]">
                    <div><span className="text-slate-500">Event ID:</span> <strong>{selected.case.event_id}</strong></div>
                    <div><span className="text-slate-500">Timestamp:</span> <strong>{String(selected.evidence.event_ts ?? "—")}</strong></div>
                    <div><span className="text-slate-500">Tariff:</span> <strong>{String(selected.evidence.tariff_id ?? "—")}</strong></div>
                    <div><span className="text-slate-500">Units:</span> <strong>{String(selected.evidence.units ?? "—")}</strong></div>
                    <div><span className="text-slate-500">Region / Channel:</span> <strong>{String(selected.evidence.region ?? "—")} / {String(selected.evidence.channel ?? "—")}</strong></div>
                    <div><span className="text-slate-500">SLA Due:</span> <strong>{selected.governance.sla_due_at}</strong></div>
                  </div>

                  {Object.entries(selected.ledgers).map(([name, rows]) => (
                    <div key={name} className="border border-slate-200">
                      <div className="border-b border-slate-200 bg-slate-50 px-3 py-1.5 font-semibold capitalize text-slate-700">
                        {name} ({rows.length})
                      </div>
                      {rows.length === 0 ? (
                        <p className="px-3 py-2 text-[11px] text-slate-500">No postings in snapshot.</p>
                      ) : (
                        <div className="overflow-x-auto">
                          <table className="w-full text-left text-[11px] tabular-nums">
                            <thead className="border-b bg-slate-50/50 text-slate-500">
                              <tr>
                                {Object.keys(rows[0] ?? {}).map((col) => (
                                  <th key={col} className="px-2 py-1">{col}</th>
                                ))}
                              </tr>
                            </thead>
                            <tbody>
                              {rows.map((r, i) => (
                                <tr key={i} className="border-b border-slate-100">
                                  {Object.entries(r).map(([k, v]) => (
                                    <td key={k} className="px-2 py-1">
                                      {k.endsWith("paisa") && typeof v === "number" ? formatPkr(v) : String(v ?? "—")}
                                    </td>
                                  ))}
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}

              {trayTab === "copilot" && (
                <div className="space-y-4">
                  <div className="border border-slate-200 bg-slate-50 p-3">
                    <div className="flex items-center justify-between">
                      <strong className="text-slate-900">Evidence-Grounded Copilot (Read-Only)</strong>
                      <button
                        type="button"
                        onClick={() => void runCopilot()}
                        className="bg-teal-700 px-3 py-1 text-[11px] font-semibold text-white hover:bg-teal-600"
                      >
                        Generate Cited Analysis
                      </button>
                    </div>
                    {copilot && (
                      <div className="mt-3 space-y-2 text-[11px]">
                        <div className="text-slate-600">
                          Mode: <strong className="font-mono">{copilot.mode}</strong> · Discrepancy:{" "}
                          <strong>{formatPkr(copilot.discrepancy_paisa)}</strong>
                        </div>
                        {copilot.warnings.map((w, i) => (
                          <div key={i} className="border border-amber-300 bg-amber-50 px-2 py-1 text-amber-900">
                            {w}
                          </div>
                        ))}
                        <ul className="list-disc space-y-1 pl-4 text-slate-800">
                          {copilot.observations.map((o, i) => (
                            <li key={i}>
                              {o.text} <span className="font-mono text-teal-800">[{o.evidence_id}]</span>
                            </li>
                          ))}
                        </ul>
                        <div className="text-slate-600">
                          <strong>Citations:</strong> <span className="font-mono">{copilot.citations.join(", ")}</span>
                        </div>
                      </div>
                    )}
                  </div>
                  <div>
                    <h3 className="mb-1.5 font-semibold text-slate-800">Deterministic Investigation Brief</h3>
                    <pre className="whitespace-pre-wrap border border-slate-200 bg-slate-50 p-3 text-[11px] text-slate-800">
                      {brief}
                    </pre>
                  </div>
                </div>
              )}

              {trayTab === "governance" && (
                <form onSubmit={saveTransition} className="space-y-3">
                  <label className="block">
                    <span className="font-medium text-slate-700">Next Workflow State</span>
                    <select
                      value={wfState}
                      onChange={(e) => setWfState(e.target.value)}
                      className="mt-1 w-full border border-slate-300 bg-white px-2.5 py-1.5"
                    >
                      <option value="open">open</option>
                      <option value="assigned_investigating">assigned_investigating</option>
                      <option value="pending_review">pending_review</option>
                      <option value="resolved">resolved</option>
                      <option value="false_positive">false_positive</option>
                      <option value="reopened">reopened</option>
                    </select>
                  </label>
                  <label className="block">
                    <span className="font-medium text-slate-700">Owner Username</span>
                    <input
                      type="text"
                      value={owner}
                      onChange={(e) => setOwner(e.target.value)}
                      className="mt-1 w-full border border-slate-300 px-2.5 py-1.5"
                    />
                  </label>
                  <label className="block">
                    <span className="font-medium text-slate-700">Verified Finding (required for resolved)</span>
                    <input
                      type="text"
                      value={finding}
                      onChange={(e) => setFinding(e.target.value)}
                      className="mt-1 w-full border border-slate-300 px-2.5 py-1.5"
                    />
                  </label>
                  <label className="block">
                    <span className="font-medium text-slate-700">Evidence Note (min 5 chars)</span>
                    <textarea
                      required
                      minLength={5}
                      value={note}
                      onChange={(e) => setNote(e.target.value)}
                      className="mt-1 w-full border border-slate-300 px-2.5 py-1.5"
                      rows={3}
                    />
                  </label>
                  <button
                    type="submit"
                    className="bg-teal-700 px-4 py-2 font-semibold text-white hover:bg-teal-600"
                  >
                    Save Transition
                  </button>
                </form>
              )}

              {trayTab === "audit" && (
                <div className="space-y-2">
                  {selected.audit.length === 0 ? (
                    <p className="text-slate-500">No governance transitions recorded yet for this case.</p>
                  ) : (
                    selected.audit.map((a) => (
                      <div key={a.audit_id} className="border border-slate-200 bg-slate-50 p-2.5 text-[11px]">
                        <div className="flex justify-between font-semibold text-slate-800">
                          <span className="font-mono">{a.action}</span>
                          <span className="text-slate-500">{a.created_at}</span>
                        </div>
                        <div className="mt-0.5 text-slate-600">Actor: {a.actor_username}</div>
                        <pre className="mt-1 overflow-x-auto text-[10px] text-slate-700">{a.after_json}</pre>
                      </div>
                    ))
                  )}
                </div>
              )}
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}
