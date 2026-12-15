"use client";

import React, { useCallback, useEffect, useState } from "react";
import { apiFetch, ApiError } from "@/lib/api";
import { formatInt, formatPkr } from "@/lib/format";
import type { CaseItem, CasesResponse } from "@/lib/types";
import { useAuth } from "@/components/AuthProvider";

interface GovCaseDetail {
  snapshot_cutoff: string;
  case: CaseItem;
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

export default function InvestigationsPage() {
  const { user } = useAuth();
  const [items, setItems] = useState<CaseItem[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [statusFilter, setStatusFilter] = useState("");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<GovCaseDetail | null>(null);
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

  const openCase = async (caseId: string) => {
    setMsg("");
    setErr("");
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
          Server-side paged queue ({formatInt(total)} cases). Optimistic locking and append-only audit enforced by backend.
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
            {items.map((c) => (
              <tr key={c.case_id} className="border-b border-slate-100 hover:bg-slate-50">
                <td className="px-3 py-2">
                  <button
                    type="button"
                    onClick={() => void openCase(c.case_id)}
                    className="font-mono font-semibold text-teal-700 underline"
                  >
                    {c.case_id}
                  </button>
                </td>
                <td className="px-3 py-2">{c.title}</td>
                <td className="px-3 py-2">{c.region} / {c.product}</td>
                <td className="px-3 py-2">{c.severity}</td>
                <td className="px-3 py-2">{c.status}</td>
                <td className="px-3 py-2 text-right">{formatPkr(c.exposure_paisa)}</td>
              </tr>
            ))}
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

      {selected && (
        <section className="grid grid-cols-1 gap-4 border border-slate-300 bg-white p-4 lg:grid-cols-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">
              {selected.case.case_id} · {selected.case.title}
            </h2>
            <p className="mt-1 text-xs text-slate-600">
              State: <strong>{selected.governance.workflow_state}</strong> · Version: {selected.governance.version} ·
              SLA due: {selected.governance.sla_due_at}
            </p>
            <pre className="mt-3 max-h-80 overflow-auto whitespace-pre-wrap border border-slate-200 bg-slate-50 p-3 text-[11px] text-slate-800">
              {brief}
            </pre>
            <div className="mt-3 border border-slate-200 bg-slate-50 p-3 text-xs">
              <div className="flex items-center justify-between">
                <strong className="text-slate-900">Evidence-Grounded Copilot (Read-Only)</strong>
                <button
                  type="button"
                  onClick={() => void runCopilot()}
                  className="border border-teal-700 bg-white px-2.5 py-1 text-[11px] font-semibold text-teal-700 hover:bg-teal-50"
                >
                  Generate Cited Analysis
                </button>
              </div>
              {copilot && (
                <div className="mt-2 space-y-2 text-[11px]">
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
          </div>
          <div>
            <h3 className="text-sm font-semibold text-slate-900">Record Governance Transition</h3>
            <form onSubmit={saveTransition} className="mt-2 space-y-2.5 text-xs">
              <label className="block">
                Next State
                <select
                  value={wfState}
                  onChange={(e) => setWfState(e.target.value)}
                  className="mt-1 w-full border border-slate-300 bg-white px-2 py-1.5"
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
                Owner Username
                <input
                  type="text"
                  value={owner}
                  onChange={(e) => setOwner(e.target.value)}
                  className="mt-1 w-full border border-slate-300 px-2 py-1.5"
                />
              </label>
              <label className="block">
                Verified Finding (required for resolved)
                <input
                  type="text"
                  value={finding}
                  onChange={(e) => setFinding(e.target.value)}
                  className="mt-1 w-full border border-slate-300 px-2 py-1.5"
                />
              </label>
              <label className="block">
                Evidence Note (min 5 chars)
                <textarea
                  required
                  minLength={5}
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  className="mt-1 w-full border border-slate-300 px-2 py-1.5"
                  rows={2}
                />
              </label>
              {err && <div role="alert" className="text-red-700">{err}</div>}
              {msg && <div className="text-teal-700">{msg}</div>}
              <button type="submit" className="bg-teal-700 px-3 py-1.5 font-semibold text-white hover:bg-teal-600">
                Save Transition
              </button>
            </form>
          </div>
        </section>
      )}
    </div>
  );
}
