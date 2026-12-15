"use client";

import React, { useCallback, useEffect, useState } from "react";
import { apiFetch, ApiError } from "@/lib/api";
import { formatInt, formatPkr } from "@/lib/format";
import type { PostingProposal } from "@/lib/types";
import { useAuth } from "@/components/AuthProvider";
import { Banner, EmptyState, KpiCard, PageHeader, StatusBadge } from "@/components/ui";

interface GovSummary {
  preventive_proposals: Record<string, number>;
  corrective_simulated: { approved_corrections_count: number; simulated_approved_paisa: number };
  sla: { breached_open_cases: number };
}

export default function ApprovalsPage() {
  const { user } = useAuth();
  const [proposals, setProposals] = useState<PostingProposal[]>([]);
  const [summary, setSummary] = useState<GovSummary | null>(null);
  const [statusFilter, setStatusFilter] = useState("All");
  const [eventId, setEventId] = useState("24");
  const [kind, setKind] = useState<"invoice" | "commission">("invoice");
  const [amount, setAmount] = useState("35000");
  const [note, setNote] = useState("Verified against effective tariff and source ledger");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    try {
      const [list, sum] = await Promise.all([
        apiFetch<PostingProposal[]>("/api/v3/posting-proposals"),
        apiFetch<GovSummary>("/api/v3/governance/reporting/summary"),
      ]);
      setProposals(list);
      setSummary(sum);
    } catch (ex) {
      setError(ex instanceof ApiError ? ex.message : "Failed to load proposals");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const submitProposal = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!user) return;
    setError("");
    setMessage("");
    try {
      const created = await apiFetch<PostingProposal>("/api/v3/posting-proposals", {
        method: "POST",
        csrfToken: user.csrf_token,
        body: { event_id: Number(eventId), kind, amount_paisa: Number(amount) },
      });
      setMessage(`Proposal ${created.id.slice(0, 8)}… recorded with status: ${created.status}`);
      void load();
    } catch (ex) {
      setError(ex instanceof ApiError ? ex.message : "Submission failed");
    }
  };

  const decideProposal = async (pid: string, approve: boolean) => {
    if (!user) return;
    setError("");
    setMessage("");
    try {
      const updated = await apiFetch<PostingProposal>(
        `/api/v3/posting-proposals/${encodeURIComponent(pid)}/decision`,
        {
          method: "POST",
          csrfToken: user.csrf_token,
          body: { approve, note },
        }
      );
      setMessage(`Proposal ${updated.id.slice(0, 8)}… updated to: ${updated.status}`);
      void load();
    } catch (ex) {
      setError(ex instanceof ApiError ? ex.message : "Decision failed");
    }
  };

  const filtered =
    statusFilter === "All" ? proposals : proposals.filter((p) => p.status === statusFilter);

  return (
    <div className="space-y-5">
      <PageHeader
        title="Preventive Posting Gate & Approvals"
        subtitle="Maker-checker identity derives strictly from authenticated server sessions. Concurrent double-approvals are blocked by database uniqueness."
        badge="PG01–PG06 · No Live Ledger Writes"
      />

      {summary && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <KpiCard
            label="Pending Review"
            value={formatInt(summary.preventive_proposals.Pending ?? 0)}
            hint="Passed PG01–PG06 pre-checks"
            tone="amber"
          />
          <KpiCard
            label="Blocked by Gate"
            value={formatInt(summary.preventive_proposals.Blocked ?? 0)}
            hint="Prevented duplicate or wrong amount"
            tone="red"
          />
          <KpiCard
            label="Simulated Approved Corrections"
            value={formatPkr(summary.corrective_simulated.simulated_approved_paisa)}
            hint={`${formatInt(summary.corrective_simulated.approved_corrections_count)} entries · not real cash recovery`}
            tone="teal"
          />
          <KpiCard
            label="Open SLA Breaches"
            value={formatInt(summary.sla.breached_open_cases)}
            hint="Tracked across governed cases"
            tone="navy"
          />
        </div>
      )}

      {error && <Banner kind="error" message={error} onDismiss={() => setError("")} />}
      {message && <Banner kind="success" message={message} onDismiss={() => setMessage("")} />}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <section className="rounded-md border border-slate-200 bg-white p-4 lg:col-span-4">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Submit Posting Proposal</h2>
            <button
              type="button"
              onClick={() => {
                setEventId("24");
                setKind("invoice");
                setAmount("35000");
              }}
              className="text-[11px] font-medium text-teal-700 hover:underline"
            >
              Fill RA01-24 sample
            </button>
          </div>
          <form onSubmit={submitProposal} className="space-y-3 text-xs">
            <label className="block">
              <span className="font-medium text-slate-700">Event ID</span>
              <input
                type="number"
                min={1}
                value={eventId}
                onChange={(e) => setEventId(e.target.value)}
                className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5"
              />
            </label>
            <label className="block">
              <span className="font-medium text-slate-700">Posting Type</span>
              <select
                value={kind}
                onChange={(e) => setKind(e.target.value as "invoice" | "commission")}
                className="mt-1 w-full rounded border border-slate-300 bg-white px-2.5 py-1.5"
              >
                <option value="invoice">invoice</option>
                <option value="commission">commission</option>
              </select>
            </label>
            <label className="block">
              <span className="font-medium text-slate-700">
                Amount (paisa) · <span className="text-slate-500">{formatPkr(Number(amount) || 0)}</span>
              </span>
              <input
                type="number"
                min={1}
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5"
              />
            </label>
            <button
              type="submit"
              className="w-full rounded bg-teal-700 px-4 py-2 font-semibold text-white hover:bg-teal-600"
            >
              Validate & Submit Proposal
            </button>
          </form>
        </section>

        <section className="overflow-x-auto rounded-md border border-slate-200 bg-white p-4 lg:col-span-8">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex flex-wrap items-center gap-1">
              {["All", "Pending", "Approved", "Blocked", "Rejected"].map((st) => (
                <button
                  key={st}
                  type="button"
                  onClick={() => setStatusFilter(st)}
                  className={`rounded px-2.5 py-1 text-[11px] font-semibold ${
                    statusFilter === st
                      ? "bg-navy-900 text-white"
                      : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                  }`}
                >
                  {st}
                </button>
              ))}
            </div>
            <input
              type="text"
              aria-label="Checker decision note"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              className="min-w-[260px] rounded border border-slate-300 px-2.5 py-1"
              placeholder="Independent checker decision note"
            />
          </div>

          {filtered.length === 0 ? (
            <EmptyState title="No proposals in this view" detail="Submit a posting proposal on the left to test PG01–PG06." />
          ) : (
            <table className="w-full text-left text-xs tabular-nums">
              <thead className="border-b bg-slate-50 text-[11px] text-slate-600">
                <tr>
                  <th className="px-2.5 py-2 font-semibold">Event / Kind</th>
                  <th className="px-2.5 py-2 text-right font-semibold">Amount</th>
                  <th className="px-2.5 py-2 font-semibold">Maker / Checker</th>
                  <th className="px-2.5 py-2 font-semibold">Status</th>
                  <th className="px-2.5 py-2 font-semibold">Reason</th>
                  <th className="px-2.5 py-2 font-semibold">Action</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((p) => (
                  <tr key={p.id} className="border-b border-slate-100 hover:bg-slate-50">
                    <td className="px-2.5 py-2.5">
                      <span className="font-mono font-semibold text-slate-900">#{p.event_id}</span>{" "}
                      <span className="text-slate-500">{p.kind}</span>
                    </td>
                    <td className="px-2.5 py-2.5 text-right font-semibold">{formatPkr(p.amount_paisa)}</td>
                    <td className="px-2.5 py-2.5 text-[11px]">
                      <div>M: <strong>{p.maker}</strong></div>
                      <div className="text-slate-500">C: {p.checker ?? "—"}</div>
                    </td>
                    <td className="px-2.5 py-2.5"><StatusBadge value={p.status} /></td>
                    <td className="px-2.5 py-2.5 text-[11px] text-slate-600">{p.reason}</td>
                    <td className="px-2.5 py-2.5">
                      {p.status === "Pending" && user?.role === "Manager" ? (
                        <div className="flex gap-1">
                          <button
                            type="button"
                            onClick={() => void decideProposal(p.id, true)}
                            className="rounded bg-teal-700 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-teal-600"
                          >
                            Approve
                          </button>
                          <button
                            type="button"
                            onClick={() => void decideProposal(p.id, false)}
                            className="rounded border border-slate-300 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-100"
                          >
                            Reject
                          </button>
                        </div>
                      ) : (
                        <span className="text-[11px] text-slate-400">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      </div>
    </div>
  );
}
