"use client";

import React, { useCallback, useEffect, useState } from "react";
import { apiFetch, ApiError } from "@/lib/api";
import type { Role, UserRecord } from "@/lib/types";
import { useAuth } from "@/components/AuthProvider";

export default function AdminPage() {
  const { user } = useAuth();
  const [users, setUsers] = useState<UserRecord[]>([]);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<Role>("Analyst");
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const load = useCallback(async () => {
    try {
      const r = await apiFetch<{ items: UserRecord[] }>("/api/v3/admin/users");
      setUsers(r.items);
    } catch (ex) {
      setError(ex instanceof ApiError ? ex.message : "Admin access required");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const createUser = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!user) return;
    setError("");
    setMsg("");
    try {
      await apiFetch("/api/v3/admin/users", {
        method: "POST",
        csrfToken: user.csrf_token,
        body: { username, password, role },
      });
      setUsername("");
      setPassword("");
      setMsg("User created.");
      void load();
    } catch (ex) {
      setError(ex instanceof ApiError ? ex.message : "Failed to create user");
    }
  };

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-semibold text-slate-900">Admin & User Management</h1>
        <p className="text-xs text-slate-600">
          Admin manages accounts and roles; separation of duties blocks Admin from approving financial proposals.
        </p>
      </div>
      <section className="border border-slate-200 bg-white p-4">
        <h2 className="mb-2 text-sm font-semibold">Provision Local Account</h2>
        <form onSubmit={createUser} className="flex flex-wrap items-end gap-3 text-xs">
          <label className="flex flex-col gap-1">
            Username
            <input type="text" required value={username} onChange={(e) => setUsername(e.target.value)} className="border border-slate-300 px-2 py-1.5" />
          </label>
          <label className="flex flex-col gap-1">
            Password (min 8)
            <input type="password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} className="border border-slate-300 px-2 py-1.5" />
          </label>
          <label className="flex flex-col gap-1">
            Role
            <select value={role} onChange={(e) => setRole(e.target.value as Role)} className="border border-slate-300 bg-white px-2 py-1.5">
              <option value="Viewer">Viewer</option>
              <option value="Analyst">Analyst</option>
              <option value="Manager">Manager</option>
              <option value="Admin">Admin</option>
            </select>
          </label>
          <button type="submit" className="bg-teal-700 px-3 py-1.5 font-semibold text-white hover:bg-teal-600">
            Create User
          </button>
        </form>
        {error && <div role="alert" className="mt-2 text-xs text-red-700">{error}</div>}
        {msg && <div className="mt-2 text-xs text-teal-700">{msg}</div>}
      </section>

      <section className="border border-slate-200 bg-white p-4">
        <table className="w-full text-left text-xs">
          <thead className="border-b bg-slate-50">
            <tr>
              <th className="px-2 py-2">User ID</th>
              <th className="px-2 py-2">Username</th>
              <th className="px-2 py-2">Role</th>
              <th className="px-2 py-2">Created</th>
            </tr>
          </thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.user_id} className="border-b border-slate-100">
                <td className="px-2 py-2 font-mono">{u.user_id}</td>
                <td className="px-2 py-2 font-medium">{u.username}</td>
                <td className="px-2 py-2">{u.role}</td>
                <td className="px-2 py-2 text-slate-500">{u.created_at}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
