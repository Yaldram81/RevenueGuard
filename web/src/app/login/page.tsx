"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { apiFetch, ApiError } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";

export default function LoginPage() {
  const router = useRouter();
  const { login } = useAuth();
  const [mode, setMode] = useState<"login" | "setup">("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      if (mode === "setup") {
        await apiFetch("/api/v3/auth/setup", {
          method: "POST",
          body: { username, password },
        });
      }
      await login(username, password);
      router.push("/");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Authentication failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 p-4">
      <div className="w-full max-w-md border border-slate-300 bg-white p-6 shadow-sm">
        <div className="mb-3 inline-block border border-amber-300 bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-900">
          SYNTHETIC DATA · LOCAL DEMO
        </div>
        <h1 className="text-xl font-semibold text-slate-900">RevenueGuard AI v3</h1>
        <p className="mt-1 text-xs text-slate-600">
          Server-authenticated session with HttpOnly cookies and CSRF protection.
        </p>

        <div className="mt-4 flex border-b border-slate-200 text-xs">
          <button
            type="button"
            onClick={() => setMode("login")}
            className={`px-3 py-2 font-semibold ${
              mode === "login" ? "border-b-2 border-teal-700 text-teal-700" : "text-slate-500"
            }`}
          >
            Sign in
          </button>
          <button
            type="button"
            onClick={() => setMode("setup")}
            className={`px-3 py-2 font-semibold ${
              mode === "setup" ? "border-b-2 border-teal-700 text-teal-700" : "text-slate-500"
            }`}
          >
            First-time Admin setup
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-3">
          <label className="block text-xs font-medium text-slate-700">
            Username
            <input
              type="text"
              required
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="mt-1 w-full border border-slate-300 px-3 py-2 text-sm text-slate-900"
            />
          </label>
          <label className="block text-xs font-medium text-slate-700">
            Password
            <input
              type="password"
              required
              minLength={mode === "setup" ? 8 : 1}
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1 w-full border border-slate-300 px-3 py-2 text-sm text-slate-900"
            />
          </label>
          {error && (
            <div role="alert" className="border border-red-300 bg-red-50 px-3 py-2 text-xs text-red-800">
              {error}
            </div>
          )}
          <button
            type="submit"
            disabled={busy}
            className="w-full bg-teal-700 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-600 disabled:opacity-50"
          >
            {busy ? "Signing in..." : mode === "setup" ? "Create Admin & Sign in" : "Sign in"}
          </button>
        </form>
      </div>
    </div>
  );
}
