"use client";

import React, { useCallback, useEffect, useState } from "react";
import { apiFetch, ApiError } from "@/lib/api";
import { formatPkr } from "@/lib/format";
import type { PostingProposal } from "@/lib/types";
import { useAuth } from "@/components/AuthProvider";

export default function ApprovalsPage() {
  const { user } = useAuth();
  const [proposals, setProposals] = useState<PostingProposal[]>([]);
  const [eventId, setEventId] = useState("24");
  const [kind, setKind] = useState<"invoice" | "commission">("invoice");
  const [amount, setAmount] = useState("35000");
  const [note, setNote] = useState("Verified against effective tariff and source ledger");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    try {
      const list = await apiFetch<PostingProposal[]>("/api/v3/posting-proposals");
      setProposals(list);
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
      setMessage(`Proposal ${created.id} recorded with status: ${created.status}`);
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
      setMessage(`Proposal ${updated.id} updated to: ${updated.status}`);
      void load();
    } catch (ex) {
      setError(ex instanceof ApiError ? ex.message : "Decision failed");
    }
  };

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-semibold text-slate-900">Preventive Posting Gate & Approvals</h1>
        <p className="text-xs text-slate-600">
          Maker-checker identity is derived strictly from your authenticated server session. Source ledgers are never mutated.
        </p>
      </div>

      <section className="border border-slate-200 bg-white p-4">
        <h2 className="mb-2 text-sm font-semibold">Submit Corrective Posting Proposal</h2>
        <form onSubmit={submitProposal} className="flex flex-wrap items-end gap-3 text-xs">
          <label className="flex flex-col gap-1">
            Event ID
            <input type="number" min={1} value={eventId} onChange={(e) => setEventId(e.target.value)} className="border border-slate-300 px-2 py-1.5" />
          </label>
          <label className="flex flex-col gap-1">
            Type
            <select value={kind} onChange={(e) => setKind(e.target.value as "invoice" | "commission")} className="border border-slate-300 bg-white px-2 py-1.5">
              <option value="invoice">invoice</option>
              <option value="commission">commission</option>
            </select>
          </label>
          <label className="flex flex-col gap-1">
            Amount (paisa)
            <input type="number" min={1} value={amount} onChange={(e) => setAmount(e.target.value)} className="border border-slate-300 px-2 py-1.5" />
          </label>
          <button type="submit" className="bg-teal-700 px-3 py-1.5 font-semibold text-white hover:bg-teal-600">
            Validate & Submit
          </button>
        </form>
        {error && <div role="alert" className="mt-2 text-xs text-red-700">{error}</div>}
        {message && <div className="mt-2 text-xs text-teal-700">{message}</div>}
      </section>

      <section className="overflow-x-auto border border-slate-200 bg-white p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-xs">
          <h2 className="text-sm font-semibold">Proposals Queue</h2>
          <input
            type="text"
            aria-label="Checker decision note"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            className="min-w-[280px] border border-slate-300 px-2 py-1"
            placeholder="Independent checker decision note"
          />
        </div>
        <table className="w-full text-left text-xs tabular-nums">
          <thead className="border-b bg-slate-50">
            <tr>
              <th className="px-2 py-2">Event</th>
              <th className="px-2 py-2">Kind</th>
              <th className="px-2 py-2 text-right">Amount</th>
              <th className="px-2 py-2">Maker</th>
              <th className="px-2 py-2">Checker</th>
              <th className="px-2 py-2">Status</th>
              <th className="px-2 py-2">Reason</th>
              <th className="px-2 py-2">Action</th>
            </tr>
          </thead>
          <tbody>
            {proposals.map((p) => (
              <tr key={p.id} className="border-b border-slate-100">
                <td className="px-2 py-2">{p.event_id}</td>
                <td className="px-2 py-2">{p.kind}</td>
                <td className="px-2 py-2 text-right">{formatPkr(p.amount_paisa)}</td>
                <td className="px-2 py-2">{p.maker}</td>
                <td className="px-2 py-2">{p.checker ?? "—"}</td>
                <td className="px-2 py-2 font-semibold">{p.status}</td>
                <td className="px-2 py-2 text-slate-600">{p.reason}</td>
                <td className="px-2 py-2">
                  {p.status === "Pending" && user?.role === "Manager" && (
                    <div className="flex gap-1">
                      <button
                        type="button"
                        onClick={() => void decideProposal(p.id, true)}
                        className="bg-teal-700 px-2 py-1 text-white"
                      >
                        Approve
                      </button>
                      <button
                        type="button"
                        onClick={() => void decideProposal(p.id, false)}
                        className="border border-slate-300 px-2 py-1 text-slate-700"
                      >
                        Reject
                      </button>
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
