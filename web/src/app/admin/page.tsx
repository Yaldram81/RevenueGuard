"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Check, Eye, EyeOff, RefreshCw, Shield, UserPlus, X } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api";
import type { Role, UserRecord } from "@/lib/types";
import { useAuth } from "@/components/AuthProvider";
import { Banner, EmptyState, PageHeader, StatusBadge } from "@/components/ui";

const ROLE_DESCRIPTIONS: Record<Role, string> = {
  Viewer: "Read-only dashboards, case briefs, and CSV/JSON exports.",
  Analyst: "Investigate cases, run AI Copilot, submit posting proposals, and export reports.",
  Manager: "Approve/reject maker-checker proposals, reassign cases, transition ML registry models.",
  Admin: "Provision local accounts and inspect audit/ETL. Blocked from financial approvals & exports.",
};

const RBAC_MATRIX: Array<{
  capability: string;
  Viewer: boolean;
  Analyst: boolean;
  Manager: boolean;
  Admin: boolean;
}> = [
  { capability: "Executive KPIs, Controls, ETL & Audit Logs", Viewer: true, Analyst: true, Manager: true, Admin: true },
  { capability: "Case Briefs & CSV/JSON Exports (exports:read)", Viewer: true, Analyst: true, Manager: true, Admin: false },
  { capability: "Case Transitions & AI Investigation Copilot", Viewer: false, Analyst: true, Manager: true, Admin: false },
  { capability: "Submit Posting Proposals (Maker)", Viewer: false, Analyst: true, Manager: true, Admin: false },
  { capability: "Approve/Reject Proposals & Reassign Cases (Checker)", Viewer: false, Analyst: false, Manager: true, Admin: false },
  { capability: "User Provisioning & Role Assignment (admin:users)", Viewer: false, Analyst: false, Manager: false, Admin: true },
];

export default function AdminPage() {
  const { user } = useAuth();
  const [users, setUsers] = useState<UserRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [role, setRole] = useState<Role>("Analyst");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const r = await apiFetch<{ items: UserRecord[] }>("/api/v3/admin/users");
      setUsers(r.items);
    } catch (ex) {
      setError(ex instanceof ApiError ? ex.message : "Admin access required");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const createUser = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!user) return;
    setSubmitting(true);
    setError("");
    setMsg("");
    try {
      await apiFetch("/api/v3/admin/users", {
        method: "POST",
        csrfToken: user.csrf_token,
        body: { username: username.trim(), password, role },
      });
      const created = username.trim();
      setUsername("");
      setPassword("");
      setMsg(`Provisioned ${created} (${role}).`);
      await load();
    } catch (ex) {
      setError(ex instanceof ApiError ? ex.message : "Failed to create user");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-4">
      <PageHeader
        title="Admin & User Management"
        subtitle="Manage local demo principals and inspect server-enforced RBAC separation of duties."
        badge="admin:users"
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
      {msg && <Banner kind="success" message={msg} onDismiss={() => setMsg("")} />}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <section className="rounded-md border border-slate-200 bg-white p-4 lg:col-span-5">
          <div className="mb-3 flex items-center gap-2 border-b border-slate-100 pb-2.5">
            <UserPlus className="h-4 w-4 text-teal-700" />
            <h2 className="text-sm font-semibold text-slate-900">Provision Local Account</h2>
          </div>

          <form onSubmit={createUser} className="space-y-3 text-xs">
            <label className="block space-y-1">
              <span className="font-medium text-slate-700">Username</span>
              <input
                type="text"
                required
                minLength={3}
                placeholder="e.g. analyst_north"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="w-full rounded border border-slate-300 px-2.5 py-2 text-slate-900"
              />
            </label>

            <label className="block space-y-1">
              <span className="font-medium text-slate-700">Password (min 8 characters)</span>
              <div className="relative">
                <input
                  type={showPassword ? "text" : "password"}
                  required
                  minLength={8}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded border border-slate-300 py-2 pl-2.5 pr-9 text-slate-900"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  className="absolute right-2.5 top-2 text-slate-400 hover:text-slate-700"
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </label>

            <label className="block space-y-1">
              <span className="font-medium text-slate-700">Role</span>
              <select
                value={role}
                onChange={(e) => setRole(e.target.value as Role)}
                className="w-full rounded border border-slate-300 bg-white px-2.5 py-2 text-slate-900"
              >
                <option value="Viewer">Viewer</option>
                <option value="Analyst">Analyst</option>
                <option value="Manager">Manager</option>
                <option value="Admin">Admin</option>
              </select>
            </label>

            <div className="rounded border border-slate-200 bg-slate-50 px-3 py-2 text-[11px] text-slate-600">
              <strong className="text-slate-800">{role}:</strong> {ROLE_DESCRIPTIONS[role]}
            </div>

            <button
              type="submit"
              disabled={submitting || user?.role !== "Admin"}
              className="w-full rounded bg-teal-700 px-3 py-2 font-semibold text-white transition-colors hover:bg-teal-600 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {submitting ? "Creating..." : "Create Local User"}
            </button>
          </form>
        </section>

        <section className="overflow-x-auto rounded-md border border-slate-200 bg-white lg:col-span-7">
          <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">User Directory</h2>
              <p className="text-[11px] text-slate-500">
                PBKDF2-SHA256 hashed credentials stored locally; server-side principal sessions only.
              </p>
            </div>
            <span className="text-[11px] tabular-nums text-slate-500">{users.length} accounts</span>
          </div>

          {users.length === 0 && !loading ? (
            <div className="p-4">
              <EmptyState
                title="No users visible"
                detail="Sign in with an Admin principal to list or provision local accounts."
              />
            </div>
          ) : (
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-4 py-2.5">Username</th>
                  <th className="px-4 py-2.5">Role</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-4 py-2.5">User ID</th>
                  <th className="px-4 py-2.5">Created (UTC)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {users.map((u) => (
                  <tr key={u.user_id} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5 font-semibold text-slate-900">
                      {u.username}
                      {u.user_id === user?.user_id && (
                        <span className="ml-1.5 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-normal text-slate-600">
                          you
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-2.5">
                      <StatusBadge value={u.role} />
                    </td>
                    <td className="px-4 py-2.5">
                      <span className="inline-flex items-center gap-1 text-[11px] text-emerald-700">
                        <span className="h-1.5 w-1.5 rounded-full bg-emerald-600" />
                        {u.is_active ? "Active" : "Disabled"}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-[11px] text-slate-500">{u.user_id}</td>
                    <td className="whitespace-nowrap px-4 py-2.5 font-mono text-[11px] text-slate-500">
                      {u.created_at}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      </div>

      <section className="overflow-x-auto rounded-md border border-slate-200 bg-white">
        <div className="flex items-center gap-2 border-b border-slate-200 px-4 py-3">
          <Shield className="h-4 w-4 text-navy-800" />
          <div>
            <h2 className="text-sm font-semibold text-slate-900">
              RBAC Separation-of-Duties Policy Matrix
            </h2>
            <p className="text-[11px] text-slate-500">
              Enforced server-side on every API route; maker and checker cannot be the same principal.
            </p>
          </div>
        </div>
        <table className="w-full text-left text-xs">
          <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-4 py-2.5">Capability</th>
              <th className="px-4 py-2.5 text-center">Viewer</th>
              <th className="px-4 py-2.5 text-center">Analyst</th>
              <th className="px-4 py-2.5 text-center">Manager</th>
              <th className="px-4 py-2.5 text-center">Admin</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {RBAC_MATRIX.map((row) => (
              <tr key={row.capability} className="hover:bg-slate-50">
                <td className="px-4 py-2.5 font-medium text-slate-800">{row.capability}</td>
                {(["Viewer", "Analyst", "Manager", "Admin"] as const).map((r) => (
                  <td key={r} className="px-4 py-2.5 text-center">
                    {row[r] ? (
                      <Check className="mx-auto h-4 w-4 text-teal-700" aria-label="Allowed" />
                    ) : (
                      <X className="mx-auto h-4 w-4 text-slate-300" aria-label="Denied" />
                    )}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
