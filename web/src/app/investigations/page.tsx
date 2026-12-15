"use client";

import React, { Suspense, useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Check, Copy, Download, Sparkles, X } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api";
import { formatInt, formatPkr } from "@/lib/format";
import type { CaseItem, CasesResponse } from "@/lib/types";
import { useAuth } from "@/components/AuthProvider";
import { Banner, EmptyState, PageHeader, SkeletonGrid, StatusBadge } from "@/components/ui";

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

const CATEGORIES = [
  "Revenue leakage",
  "Overdue receivable",
  "Customer overcharge",
  "Commission cost",
  "Partner settlement",
  "Fraud review",
];

const REASON_CODES = [
  "",
  "BILLING_DROP",
  "TARIFF_MISMATCH",
  "DUPLICATE_RETRY",
  "TIMING_LAG",
  "PARTNER_DISPUTE",
  "FRAUD_ESCALATED",
  "LEGITIMATE_EXCEPTION",
  "PENDING_EVIDENCE",
];

const DISPOSITIONS = [
  "OPEN",
  "CORRECTION_APPROVED",
  "CUSTOMER_CREDIT",
  "PARTNER_RECOVERY",
  "NO_ACTION_REQUIRED",
  "ESCALATED_FRAUD",
];

function InvestigationsContent() {
  const { user } = useAuth();
  const urlParams = useSearchParams();
  const [items, setItems] = useState<CaseItem[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [queueLoading, setQueueLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState(urlParams.get("status") ?? "");
  const [categoryFilter, setCategoryFilter] = useState(urlParams.get("category") ?? "");
  const [search, setSearch] = useState(urlParams.get("q") ?? "");

  const [selected, setSelected] = useState<GovCaseDetail | null>(null);
  const [trayLoading, setTrayLoading] = useState(false);
  const [trayTab, setTrayTab] = useState<TrayTab>("evidence");
  const [copied, setCopied] = useState(false);
  const [brief, setBrief] = useState("");
  const [copilotBusy, setCopilotBusy] = useState(false);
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
  const [priority, setPriority] = useState("Medium");
  const [reasonCode, setReasonCode] = useState("");
  const [disposition, setDisposition] = useState("OPEN");
  const [hypothesis, setHypothesis] = useState("");
  const [finding, setFinding] = useState("");
  const [note, setNote] = useState("");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const loadQueue = useCallback(async () => {
    setQueueLoading(true);
    try {
      const qs = new URLSearchParams({ limit: "20", offset: String(offset) });
      if (statusFilter) qs.set("status", statusFilter);
      if (categoryFilter) qs.set("category", categoryFilter);
      if (search.trim()) qs.set("q", search.trim());
      const res = await apiFetch<CasesResponse>(`/api/v3/cases?${qs.toString()}`);
      setItems(res.items);
      setTotal(res.total);
    } finally {
      setQueueLoading(false);
    }
  }, [offset, statusFilter, categoryFilter, search]);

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
    setTrayLoading(true);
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
      setPriority(detail.governance.priority);
      setReasonCode(detail.governance.reason_code || "");
      setDisposition(detail.governance.disposition || "OPEN");
      setHypothesis(detail.governance.root_cause_hypothesis || "");
      setFinding(detail.governance.verified_finding || "");
      setNote("");
    } catch (ex) {
      setErr(ex instanceof ApiError ? ex.message : "Failed to load case detail");
    } finally {
      setTrayLoading(false);
    }
  };

  const copyId = async () => {
    if (!selected) return;
    try {
      await navigator.clipboard.writeText(selected.case.case_id);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // Clipboard unavailable
    }
  };

  const runCopilot = async () => {
    if (!selected || !user) return;
    setErr("");
    setCopilotBusy(true);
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
    } finally {
      setCopilotBusy(false);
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
            priority,
            reason_code: reasonCode,
            disposition,
            root_cause_hypothesis: hypothesis,
            verified_finding: finding,
            note,
            version: selected.governance.version,
          },
        }
      );
      setSelected(updated);
      setNote("");
      setMsg("Governance transition recorded and appended to audit history.");
      void loadQueue();
    } catch (ex) {
      setErr(ex instanceof ApiError ? ex.message : "Update failed");
    }
  };

  return (
    <div className="space-y-4">
      <PageHeader
        title="Investigation Queue & Case Governance"
        subtitle="Server-paged case queue with optimistic locking, SLA tracking, deterministic briefs, and read-only evidence copilot."
        badge={`${formatInt(total)} Cases`}
      />

      <div className="flex flex-wrap items-center gap-2 rounded-md border border-slate-200 bg-white p-3 text-xs">
        <input
          type="text"
          placeholder="Search case ID (e.g. RA01-24), title, owner..."
          value={search}
          onChange={(e) => {
            setOffset(0);
            setSearch(e.target.value);
          }}
          className="min-w-[240px] flex-1 rounded border border-slate-300 px-2.5 py-1.5"
        />
        <select
          aria-label="Case status filter"
          value={statusFilter}
          onChange={(e) => {
            setOffset(0);
            setStatusFilter(e.target.value);
          }}
          className="rounded border border-slate-300 bg-white px-2.5 py-1.5"
        >
          <option value="">All statuses</option>
          <option value="Open">Open</option>
          <option value="Investigating">Investigating</option>
          <option value="Resolved">Resolved</option>
          <option value="False positive">False positive</option>
        </select>
        <select
          aria-label="Case category filter"
          value={categoryFilter}
          onChange={(e) => {
            setOffset(0);
            setCategoryFilter(e.target.value);
          }}
          className="rounded border border-slate-300 bg-white px-2.5 py-1.5"
        >
          <option value="">All categories</option>
          {CATEGORIES.map((cat) => (
            <option key={cat} value={cat}>{cat}</option>
          ))}
        </select>
      </div>

      {err && !selected && <Banner kind="error" message={err} onDismiss={() => setErr("")} />}

      {queueLoading ? (
        <SkeletonGrid count={4} />
      ) : items.length === 0 ? (
        <EmptyState title="No cases match your filters" detail="Try clearing the search query or status filter." />
      ) : (
        <section className="overflow-x-auto rounded-md border border-slate-200 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
          <table className="w-full text-left text-xs tabular-nums">
            <thead className="border-b bg-slate-50 text-[11px] text-slate-600">
              <tr>
                <th className="px-3 py-2.5 font-semibold">Case ID</th>
                <th className="px-3 py-2.5 font-semibold">Title & Category</th>
                <th className="px-3 py-2.5 font-semibold">Region / Product</th>
                <th className="px-3 py-2.5 font-semibold">Severity</th>
                <th className="px-3 py-2.5 font-semibold">Status</th>
                <th className="px-3 py-2.5 font-semibold">Owner</th>
                <th className="px-3 py-2.5 text-right font-semibold">Exposure</th>
              </tr>
            </thead>
            <tbody>
              {items.map((c) => {
                const isSelected = selected?.case.case_id === c.case_id;
                return (
                  <tr
                    key={c.case_id}
                    onClick={() => void openCase(c.case_id)}
                    className={`cursor-pointer border-b border-slate-100 transition-colors hover:bg-slate-50 ${
                      isSelected ? "bg-teal-50/70" : ""
                    }`}
                  >
                    <td className="px-3 py-2.5">
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          void openCase(c.case_id);
                        }}
                        className="font-mono font-semibold text-teal-700 underline hover:text-teal-900"
                      >
                        {c.case_id}
                      </button>
                    </td>
                    <td className="px-3 py-2.5">
                      <div className="font-medium text-slate-900">{c.title}</div>
                      <div className="text-[10px] text-slate-500">{c.category}</div>
                    </td>
                    <td className="px-3 py-2.5 text-slate-700">
                      {c.region} / {c.product}
                    </td>
                    <td className="px-3 py-2.5"><StatusBadge value={c.severity} /></td>
                    <td className="px-3 py-2.5"><StatusBadge value={c.status} /></td>
                    <td className="px-3 py-2.5 text-slate-600">{c.assignee || "—"}</td>
                    <td className="px-3 py-2.5 text-right font-semibold text-slate-900">
                      {formatPkr(c.exposure_paisa)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <div className="flex items-center justify-between border-t border-slate-200 bg-slate-50/50 px-3 py-2.5 text-xs">
            <button
              type="button"
              disabled={offset === 0}
              onClick={() => setOffset(Math.max(0, offset - 20))}
              className="rounded border border-slate-300 bg-white px-3 py-1 font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
            >
              Previous
            </button>
            <span className="text-slate-600">
              Showing <strong>{total ? offset + 1 : 0}</strong>–<strong>{Math.min(offset + 20, total)}</strong> of{" "}
              <strong>{formatInt(total)}</strong>
            </span>
            <button
              type="button"
              disabled={offset + 20 >= total}
              onClick={() => setOffset(offset + 20)}
              className="rounded border border-slate-300 bg-white px-3 py-1 font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </section>
      )}

      {/* Slide-Over Case View Tray */}
      {(selected || trayLoading) && (
        <div
          className="fixed inset-0 z-40 flex justify-end"
          role="dialog"
          aria-modal="true"
          aria-label={selected ? `Case ${selected.case.case_id}` : "Loading case"}
        >
          <button
            type="button"
            aria-label="Close case tray"
            onClick={() => setSelected(null)}
            className="flex-1 bg-slate-900/40 backdrop-blur-[1px]"
          />
          <aside className="flex h-full w-full max-w-2xl flex-col border-l border-slate-300 bg-white shadow-2xl">
            {trayLoading || !selected ? (
              <div className="flex flex-1 items-center justify-center p-8 text-xs text-slate-500">
                Loading authoritative case evidence...
              </div>
            ) : (
              <>
                <div className="flex items-start justify-between gap-3 border-b border-slate-200 bg-slate-50 px-5 py-4">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="font-mono text-sm font-bold text-slate-900">
                        {selected.case.case_id}
                      </span>
                      <button
                        type="button"
                        onClick={() => void copyId()}
                        title="Copy Case ID"
                        className="rounded p-1 text-slate-400 hover:bg-slate-200 hover:text-slate-700"
                      >
                        {copied ? <Check className="h-3.5 w-3.5 text-teal-700" /> : <Copy className="h-3.5 w-3.5" />}
                      </button>
                      <StatusBadge value={selected.governance.workflow_state} />
                      <StatusBadge value={selected.governance.priority} />
                      {selected.governance.sla_breached && (
                        <span className="rounded border border-rose-300 bg-rose-50 px-2 py-0.5 text-[10px] font-semibold text-rose-900">
                          SLA Breached
                        </span>
                      )}
                    </div>
                    <p className="mt-1 text-xs font-semibold text-slate-800">{selected.case.title}</p>
                    <p className="mt-0.5 text-[11px] text-slate-500">
                      Potential exposure: <strong className="text-slate-800">{formatPkr(selected.case.exposure_paisa)}</strong> ·
                      Owner: <strong className="text-slate-800">{selected.governance.owner_username || "Unassigned"}</strong> ·
                      Version <span className="font-mono">v{selected.governance.version}</span>
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-1.5">
                    <a
                      href={`/api/v3/governance/cases/${encodeURIComponent(selected.case.case_id)}/audit-export`}
                      target="_blank"
                      rel="noreferrer"
                      title="Export Audit JSON"
                      className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2 py-1.5 text-[11px] font-medium text-slate-700 hover:bg-slate-100"
                    >
                      <Download className="h-3.5 w-3.5" />
                      Audit
                    </a>
                    <button
                      type="button"
                      aria-label="Close tray"
                      onClick={() => setSelected(null)}
                      className="rounded border border-slate-300 bg-white p-1.5 text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  </div>
                </div>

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
                      className={`border-b-2 px-3 py-2.5 font-semibold transition-colors ${
                        trayTab === key
                          ? "border-teal-700 text-teal-700"
                          : "border-transparent text-slate-500 hover:text-slate-800"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>

                <div className="rg-scroll-tray flex-1 overflow-y-auto p-5 text-xs">
                  {err && <div className="mb-3"><Banner kind="error" message={err} onDismiss={() => setErr("")} /></div>}
                  {msg && <div className="mb-3"><Banner kind="success" message={msg} onDismiss={() => setMsg("")} /></div>}

                  {trayTab === "evidence" && (
                    <div className="space-y-4">
                      <div className="grid grid-cols-3 gap-2.5 tabular-nums">
                        <div className="rounded border border-slate-200 bg-slate-50 p-3">
                          <div className="text-[10px] font-semibold uppercase text-slate-500">Expected</div>
                          <div className="mt-0.5 text-sm font-bold text-slate-900">
                            {formatPkr(Number(selected.evidence.expected_paisa ?? 0))}
                          </div>
                        </div>
                        <div className="rounded border border-slate-200 bg-slate-50 p-3">
                          <div className="text-[10px] font-semibold uppercase text-slate-500">Primary Billed</div>
                          <div className="mt-0.5 text-sm font-bold text-slate-900">
                            {formatPkr(Number(selected.evidence.primary_billed_paisa ?? 0))}
                          </div>
                        </div>
                        <div className="rounded border border-slate-200 bg-slate-50 p-3">
                          <div className="text-[10px] font-semibold uppercase text-slate-500">Primary Paid</div>
                          <div className="mt-0.5 text-sm font-bold text-slate-900">
                            {formatPkr(Number(selected.evidence.paid_paisa ?? 0))}
                          </div>
                        </div>
                      </div>

                      <div className="grid grid-cols-2 gap-2 rounded border border-slate-200 p-3 text-[11px]">
                        <div><span className="text-slate-500">Event ID:</span> <strong className="font-mono">{selected.case.event_id}</strong></div>
                        <div><span className="text-slate-500">Timestamp:</span> <strong>{String(selected.evidence.event_ts ?? "—")}</strong></div>
                        <div><span className="text-slate-500">Tariff:</span> <strong className="font-mono">{String(selected.evidence.tariff_id ?? "—")}</strong></div>
                        <div><span className="text-slate-500">Units:</span> <strong>{String(selected.evidence.units ?? "—")}</strong></div>
                        <div><span className="text-slate-500">Region / Channel:</span> <strong>{String(selected.evidence.region ?? "—")} / {String(selected.evidence.channel ?? "—")}</strong></div>
                        <div><span className="text-slate-500">SLA Due:</span> <strong>{selected.governance.sla_due_at}</strong></div>
                      </div>

                      {selected.related_cases.length > 0 && (
                        <div className="rounded border border-slate-200 bg-slate-50 p-3 text-[11px]">
                          <strong className="text-slate-700">Related Cases on Event {selected.case.event_id}:</strong>
                          <div className="mt-1.5 flex flex-wrap gap-1.5">
                            {selected.related_cases.map((r) => (
                              <button
                                key={r.related_case_id}
                                type="button"
                                onClick={() => void openCase(r.related_case_id)}
                                className="rounded border border-teal-300 bg-white px-2 py-0.5 font-mono text-teal-800 hover:bg-teal-50"
                              >
                                {r.related_case_id}
                              </button>
                            ))}
                          </div>
                        </div>
                      )}

                      {Object.entries(selected.ledgers).map(([name, rows]) => (
                        <div key={name} className="overflow-hidden rounded border border-slate-200">
                          <div className="border-b border-slate-200 bg-slate-50 px-3 py-1.5 text-[11px] font-semibold capitalize text-slate-700">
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
                                      <th key={col} className="px-2.5 py-1.5 font-medium">{col}</th>
                                    ))}
                                  </tr>
                                </thead>
                                <tbody>
                                  {rows.map((r, i) => (
                                    <tr key={i} className="border-b border-slate-100">
                                      {Object.entries(r).map(([k, v]) => (
                                        <td key={k} className="px-2.5 py-1.5">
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
                      <div className="rounded-md border border-slate-200 bg-slate-50 p-3.5">
                        <div className="flex items-center justify-between gap-2">
                          <div className="flex items-center gap-1.5">
                            <Sparkles className="h-4 w-4 text-teal-700" />
                            <strong className="text-slate-900">Evidence-Grounded Copilot (Read-Only)</strong>
                          </div>
                          <button
                            type="button"
                            disabled={copilotBusy}
                            onClick={() => void runCopilot()}
                            className="rounded bg-teal-700 px-3 py-1.5 text-[11px] font-semibold text-white hover:bg-teal-600 disabled:opacity-50"
                          >
                            {copilotBusy ? "Analyzing..." : "Generate Cited Analysis"}
                          </button>
                        </div>
                        {copilot && (
                          <div className="mt-3 space-y-2.5 text-[11px]">
                            <div className="flex flex-wrap items-center gap-2 text-slate-600">
                              <span>Mode: <strong className="font-mono text-slate-900">{copilot.mode}</strong></span>
                              <span>·</span>
                              <span>Discrepancy: <strong className="text-slate-900">{formatPkr(copilot.discrepancy_paisa)}</strong></span>
                            </div>
                            {copilot.warnings.map((w, i) => (
                              <Banner key={i} kind="warning" message={w} />
                            ))}
                            <div className="rounded border border-slate-200 bg-white p-2.5">
                              <div className="font-semibold text-slate-800">Grounded Observations</div>
                              <ul className="mt-1 list-disc space-y-1 pl-4 text-slate-700">
                                {copilot.observations.map((o, i) => (
                                  <li key={i}>
                                    {o.text}{" "}
                                    <span className="rounded bg-teal-50 px-1 py-0.5 font-mono text-[10px] text-teal-800">
                                      {o.evidence_id}
                                    </span>
                                  </li>
                                ))}
                              </ul>
                            </div>
                            <div className="rounded border border-slate-200 bg-white p-2.5">
                              <div className="font-semibold text-slate-800">Hypotheses & Uncertainty</div>
                              <p className="mt-1 text-slate-600">{copilot.hypotheses.join(" ")}</p>
                              <p className="mt-1 text-slate-500"><em>Uncertainty:</em> {copilot.uncertainty}</p>
                            </div>
                            {copilot.missing_evidence.length > 0 && (
                              <div className="rounded border border-amber-200 bg-amber-50/60 p-2.5 text-amber-950">
                                <div className="font-semibold">Missing Evidence</div>
                                <ul className="mt-1 list-disc pl-4">
                                  {copilot.missing_evidence.map((m, i) => <li key={i}>{m}</li>)}
                                </ul>
                              </div>
                            )}
                            <div className="flex flex-wrap gap-1">
                              {copilot.citations.map((cid) => (
                                <span key={cid} className="rounded border border-slate-200 bg-white px-1.5 py-0.5 font-mono text-[10px] text-slate-700">
                                  {cid}
                                </span>
                              ))}
                            </div>
                          </div>
                        )}
                      </div>
                      <div>
                        <h3 className="mb-1.5 font-semibold text-slate-800">Deterministic Investigation Brief</h3>
                        <pre className="whitespace-pre-wrap rounded border border-slate-200 bg-slate-50 p-3 text-[11px] leading-relaxed text-slate-800">
                          {brief}
                        </pre>
                      </div>
                    </div>
                  )}

                  {trayTab === "governance" && (
                    <form onSubmit={saveTransition} className="space-y-3">
                      <div className="grid grid-cols-2 gap-3">
                        <label className="block">
                          <span className="font-medium text-slate-700">Workflow State</span>
                          <select
                            value={wfState}
                            onChange={(e) => setWfState(e.target.value)}
                            className="mt-1 w-full rounded border border-slate-300 bg-white px-2.5 py-1.5"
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
                          <span className="font-medium text-slate-700">Priority</span>
                          <select
                            value={priority}
                            onChange={(e) => setPriority(e.target.value)}
                            className="mt-1 w-full rounded border border-slate-300 bg-white px-2.5 py-1.5"
                          >
                            <option value="Critical">Critical (24h SLA)</option>
                            <option value="High">High (24h SLA)</option>
                            <option value="Medium">Medium (72h SLA)</option>
                            <option value="Low">Low (168h SLA)</option>
                          </select>
                        </label>
                      </div>
                      <div className="grid grid-cols-2 gap-3">
                        <label className="block">
                          <span className="font-medium text-slate-700">Owner Username</span>
                          <input
                            type="text"
                            value={owner}
                            onChange={(e) => setOwner(e.target.value)}
                            className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5"
                          />
                        </label>
                        <label className="block">
                          <span className="font-medium text-slate-700">Reason Code</span>
                          <select
                            value={reasonCode}
                            onChange={(e) => setReasonCode(e.target.value)}
                            className="mt-1 w-full rounded border border-slate-300 bg-white px-2.5 py-1.5"
                          >
                            {REASON_CODES.map((rc) => (
                              <option key={rc} value={rc}>{rc || "— Select reason —"}</option>
                            ))}
                          </select>
                        </label>
                      </div>
                      <label className="block">
                        <span className="font-medium text-slate-700">Disposition</span>
                        <select
                          value={disposition}
                          onChange={(e) => setDisposition(e.target.value)}
                          className="mt-1 w-full rounded border border-slate-300 bg-white px-2.5 py-1.5"
                        >
                          {DISPOSITIONS.map((d) => (
                            <option key={d} value={d}>{d}</option>
                          ))}
                        </select>
                      </label>
                      <label className="block">
                        <span className="font-medium text-slate-700">Root-Cause Hypothesis</span>
                        <input
                          type="text"
                          value={hypothesis}
                          onChange={(e) => setHypothesis(e.target.value)}
                          placeholder="Unverified working hypothesis..."
                          className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5"
                        />
                      </label>
                      <label className="block">
                        <span className="font-medium text-slate-700">Verified Finding (required to resolve)</span>
                        <input
                          type="text"
                          value={finding}
                          onChange={(e) => setFinding(e.target.value)}
                          placeholder="Confirmed source evidence finding..."
                          className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5"
                        />
                      </label>
                      <label className="block">
                        <span className="font-medium text-slate-700">Evidence Note (min 5 chars)</span>
                        <textarea
                          required
                          minLength={5}
                          value={note}
                          onChange={(e) => setNote(e.target.value)}
                          className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5"
                          rows={3}
                        />
                      </label>
                      <button
                        type="submit"
                        className="rounded bg-teal-700 px-4 py-2 font-semibold text-white hover:bg-teal-600"
                      >
                        Save Governance Transition
                      </button>
                    </form>
                  )}

                  {trayTab === "audit" && (
                    <div className="space-y-2.5">
                      {selected.audit.length === 0 ? (
                        <EmptyState title="No transitions yet" detail="Governance transitions appear here in append-only order." />
                      ) : (
                        selected.audit.map((a) => (
                          <div key={a.audit_id} className="rounded border border-slate-200 bg-slate-50 p-3 text-[11px]">
                            <div className="flex items-center justify-between">
                              <span className="font-mono font-semibold text-slate-900">{a.action}</span>
                              <span className="text-slate-500">{a.created_at}</span>
                            </div>
                            <div className="mt-0.5 text-slate-600">Actor: <strong>{a.actor_username}</strong></div>
                            <pre className="mt-1.5 overflow-x-auto rounded bg-white p-2 text-[10px] text-slate-700">
                              {a.after_json}
                            </pre>
                          </div>
                        ))
                      )}
                    </div>
                  )}
                </div>
              </>
            )}
          </aside>
        </div>
      )}
    </div>
  );
}

export default function InvestigationsPage() {
  return (
    <Suspense fallback={<SkeletonGrid count={4} />}>
      <InvestigationsContent />
    </Suspense>
  );
}
