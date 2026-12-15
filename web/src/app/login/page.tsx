"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { Eye, EyeOff, Lock, ShieldCheck } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { Banner } from "@/components/ui";

export default function LoginPage() {
  const router = useRouter();
  const { login } = useAuth();
  const [mode, setMode] = useState<"login" | "setup">("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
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
    <div className="grid min-h-screen grid-cols-1 bg-slate-100 lg:grid-cols-12">
      {/* Left Enterprise Context Panel */}
      <div className="hidden flex-col justify-between bg-navy-900 p-10 text-slate-200 lg:col-span-5 lg:flex">
        <div>
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded border border-teal-500/40 bg-teal-900/50 text-sm font-bold text-teal-300">
              RG
            </div>
            <div>
              <div className="text-sm font-semibold text-white">RevenueGuard AI v3</div>
              <div className="text-[11px] text-slate-400">Business Assurance & Governance</div>
            </div>
          </div>

          <h2 className="mt-10 text-2xl font-semibold leading-snug text-white">
            Integer-paisa telecom reconciliation, versioned controls, and maker-checker governance.
          </h2>
          <p className="mt-3 text-xs leading-relaxed text-slate-400">
            Independent synthetic-data portfolio platform simulating 100,000 telecom usage events with
            SQL Server 2025 parity, native Power BI TMDL reporting, leak-free fraud benchmarks, and
            citation-verified investigation briefs.
          </p>

          <div className="mt-8 space-y-3 border-t border-slate-800 pt-6 text-xs">
            <div className="flex items-start gap-2.5">
              <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-teal-400" />
              <div>
                <div className="font-semibold text-white">Deny-by-Default RBAC</div>
                <div className="text-slate-400">Viewer, Analyst, Manager, and Admin separation of duties enforced server-side.</div>
              </div>
            </div>
            <div className="flex items-start gap-2.5">
              <Lock className="mt-0.5 h-4 w-4 shrink-0 text-teal-400" />
              <div>
                <div className="font-semibold text-white">HttpOnly Sessions & CSRF</div>
                <div className="text-slate-400">No tokens in localStorage; server-side principal recorded in append-only audit logs.</div>
              </div>
            </div>
          </div>
        </div>
        <div className="text-[11px] text-slate-500">
          SYNTHETIC DATA ONLY · Not affiliated with JazzWorld · Local demonstration mode
        </div>
      </div>

      {/* Right Sign-in Form */}
      <div className="flex items-center justify-center p-6 lg:col-span-7">
        <div className="w-full max-w-md rounded-md border border-slate-200 bg-white p-7 shadow-sm">
          <div className="mb-3 inline-block rounded border border-amber-300 bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-900">
            SYNTHETIC DATA · LOCAL DEMO
          </div>
          <h1 className="text-xl font-semibold text-slate-900">
            {mode === "setup" ? "Bootstrap Initial Admin" : "Sign in to Workspace"}
          </h1>
          <p className="mt-1 text-xs text-slate-600">
            {mode === "setup"
              ? "One-time setup for a fresh runtime database. Afterward, create Manager, Analyst, and Viewer roles in Admin."
              : "Authenticate with your local RevenueGuard account."}
          </p>

          <div className="mt-5 grid grid-cols-2 rounded bg-slate-100 p-1 text-xs">
            <button
              type="button"
              onClick={() => {
                setMode("login");
                setError("");
              }}
              className={`rounded py-1.5 font-semibold transition-colors ${
                mode === "login" ? "bg-white text-slate-900 shadow-sm" : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Sign in
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("setup");
                setError("");
              }}
              className={`rounded py-1.5 font-semibold transition-colors ${
                mode === "setup" ? "bg-white text-slate-900 shadow-sm" : "text-slate-600 hover:text-slate-900"
              }`}
            >
              First-time Admin setup
            </button>
          </div>

          <form onSubmit={handleSubmit} className="mt-5 space-y-4">
            <label className="block text-xs font-medium text-slate-700">
              Username
              <input
                type="text"
                required
                autoComplete="username"
                placeholder="e.g. admin, manager1, analyst1"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="mt-1.5 w-full rounded border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400"
              />
            </label>
            <label className="block text-xs font-medium text-slate-700">
              Password {mode === "setup" && <span className="text-slate-400">(minimum 8 characters)</span>}
              <div className="relative mt-1.5">
                <input
                  type={showPw ? "text" : "password"}
                  required
                  minLength={mode === "setup" ? 8 : 1}
                  autoComplete={mode === "setup" ? "new-password" : "current-password"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded border border-slate-300 py-2 pl-3 pr-10 text-sm text-slate-900"
                />
                <button
                  type="button"
                  aria-label={showPw ? "Hide password" : "Show password"}
                  onClick={() => setShowPw((s) => !s)}
                  className="absolute inset-y-0 right-0 flex items-center px-2.5 text-slate-400 hover:text-slate-700"
                >
                  {showPw ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </label>

            {error && <Banner kind="error" message={error} onDismiss={() => setError("")} />}

            <button
              type="submit"
              disabled={busy}
              className="w-full rounded bg-teal-700 px-4 py-2.5 text-xs font-semibold text-white transition-colors hover:bg-teal-600 disabled:opacity-50"
            >
              {busy
                ? "Authenticating..."
                : mode === "setup"
                  ? "Create Admin & Sign in"
                  : "Sign in"}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
