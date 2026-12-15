"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  CheckSquare,
  ChevronLeft,
  ChevronRight,
  Database,
  Download,
  FileSearch,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  Scale,
  ShieldAlert,
  ShieldCheck,
  SlidersHorizontal,
  Users,
  X,
} from "lucide-react";
import { useAuth } from "@/components/AuthProvider";
import { StatusBadge } from "@/components/ui";

interface NavItem {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  group: "Assurance" | "Governance" | "Platform";
  adminOnly?: boolean;
}

const NAV_ITEMS: NavItem[] = [
  { href: "/", label: "Executive Overview", icon: LayoutDashboard, group: "Assurance" },
  { href: "/revenue-assurance", label: "Revenue Assurance", icon: Activity, group: "Assurance" },
  { href: "/reconciliation", label: "Reconciliation", icon: Scale, group: "Assurance" },
  { href: "/fraud", label: "Fraud Intelligence", icon: ShieldAlert, group: "Assurance" },
  { href: "/controls", label: "Control Catalog", icon: SlidersHorizontal, group: "Governance" },
  { href: "/investigations", label: "Investigations", icon: FileSearch, group: "Governance" },
  { href: "/approvals", label: "Preventive Approvals", icon: CheckSquare, group: "Governance" },
  { href: "/audit", label: "Audit History", icon: History, group: "Governance" },
  { href: "/data-ops", label: "Data Operations", icon: Database, group: "Platform" },
  { href: "/exports", label: "BI & Exports", icon: Download, group: "Platform" },
  { href: "/admin", label: "Admin & Users", icon: Users, group: "Platform", adminOnly: true },
];

const GROUPS: Array<NavItem["group"]> = ["Assurance", "Governance", "Platform"];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, loading, logout } = useAuth();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  if (pathname === "/login") {
    return <>{children}</>;
  }

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <div className="flex items-center gap-3 rounded-md border border-slate-200 bg-white px-5 py-3 text-xs font-medium text-slate-600 shadow-sm">
          <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-teal-600" />
          Verifying server session...
        </div>
      </div>
    );
  }

  if (!user) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center bg-slate-100 p-6">
        <div className="w-full max-w-md rounded-md border border-slate-200 bg-white p-6 shadow-sm">
          <div className="mb-3 flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded bg-navy-900 text-xs font-bold text-teal-400">
              RG
            </div>
            <span className="rounded border border-amber-300 bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-900">
              SYNTHETIC DATA · DEMO
            </span>
          </div>
          <h1 className="text-lg font-semibold text-slate-900">RevenueGuard AI v3</h1>
          <p className="mt-1 text-xs leading-relaxed text-slate-600">
            Session authentication is required to inspect assurance KPIs, investigation evidence, and preventive approvals.
          </p>
          <Link
            href="/login"
            className="mt-5 inline-flex w-full items-center justify-center rounded bg-teal-700 px-4 py-2 text-xs font-semibold text-white transition-colors hover:bg-teal-600"
          >
            Continue to Sign In
          </Link>
        </div>
      </div>
    );
  }

  const visibleItems = NAV_ITEMS.filter((i) => !i.adminOnly || user.role === "Admin");
  const currentItem = visibleItems.find((i) => i.href === pathname);

  const handleLogout = async () => {
    await logout();
    router.push("/login");
  };

  const renderNavGroups = (isCollapsed: boolean, onSelect?: () => void) => (
    <nav aria-label="Main navigation" className="rg-scroll-dark flex-1 space-y-4 overflow-y-auto px-2 py-3">
      {GROUPS.map((grp) => {
        const groupItems = visibleItems.filter((i) => i.group === grp);
        if (groupItems.length === 0) return null;
        return (
          <div key={grp}>
            {!isCollapsed && (
              <div className="mb-1 px-2.5 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                {grp}
              </div>
            )}
            <div className="space-y-0.5">
              {groupItems.map((item) => {
                const Icon = item.icon;
                const active = pathname === item.href;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    title={isCollapsed ? item.label : undefined}
                    onClick={onSelect}
                    className={`group flex items-center gap-2.5 rounded px-2.5 py-2 text-xs font-medium transition-colors ${
                      active
                        ? "bg-teal-700/20 text-white ring-1 ring-inset ring-teal-500/40"
                        : "text-slate-300 hover:bg-navy-800 hover:text-white"
                    }`}
                  >
                    <Icon className={`h-4 w-4 shrink-0 ${active ? "text-teal-400" : "text-slate-400 group-hover:text-slate-200"}`} />
                    {!isCollapsed && <span className="truncate">{item.label}</span>}
                  </Link>
                );
              })}
            </div>
          </div>
        );
      })}
    </nav>
  );

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      {/* Desktop Sidebar */}
      <aside
        className={`sticky top-0 hidden h-screen shrink-0 border-r border-slate-800 bg-navy-900 text-slate-200 transition-[width] duration-150 md:flex md:flex-col ${
          collapsed ? "w-16" : "w-60"
        }`}
      >
        <div className="flex h-14 items-center justify-between border-b border-slate-800 px-3">
          <Link href="/" className="flex items-center gap-2 overflow-hidden">
            <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded border border-teal-500/40 bg-teal-900/50 text-xs font-bold text-teal-300">
              RG
            </div>
            {!collapsed && (
              <div className="min-w-0">
                <div className="truncate text-xs font-semibold tracking-tight text-white">
                  RevenueGuard AI
                </div>
                <div className="text-[10px] text-slate-400">v3.0 Assurance</div>
              </div>
            )}
          </Link>
          <button
            type="button"
            aria-label={collapsed ? "Expand navigation" : "Collapse navigation"}
            onClick={() => setCollapsed((c) => !c)}
            className="rounded p-1 text-slate-400 hover:bg-navy-800 hover:text-white"
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        </div>
        {renderNavGroups(collapsed)}
        {!collapsed && (
          <div className="border-t border-slate-800 p-3 text-[10px] text-slate-400">
            <div className="flex items-center gap-1.5 text-teal-400">
              <ShieldCheck className="h-3.5 w-3.5" />
              <span className="font-semibold">RBAC & Audit Active</span>
            </div>
            <p className="mt-1 leading-snug">Integer paisa · Synthetic ledger · No live writes</p>
          </div>
        )}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden" role="dialog" aria-modal="true" aria-label="Navigation menu">
          <div className="flex w-64 flex-col bg-navy-900 text-slate-200 shadow-2xl">
            <div className="flex h-14 items-center justify-between border-b border-slate-800 px-3">
              <span className="text-sm font-semibold text-white">RevenueGuard AI v3</span>
              <button
                type="button"
                aria-label="Close navigation"
                onClick={() => setMobileOpen(false)}
                className="rounded p-1 text-slate-300 hover:bg-navy-800"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            {renderNavGroups(false, () => setMobileOpen(false))}
          </div>
          <button
            type="button"
            aria-label="Dismiss drawer"
            className="flex-1 bg-slate-900/50"
            onClick={() => setMobileOpen(false)}
          />
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between gap-3 border-b border-slate-200 bg-white/95 px-4 backdrop-blur md:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              aria-label="Open menu"
              onClick={() => setMobileOpen(true)}
              className="rounded p-1 text-slate-700 hover:bg-slate-100 md:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="hidden items-center gap-2 text-xs text-slate-500 sm:flex">
              <span>{currentItem?.group ?? "Workspace"}</span>
              <span>/</span>
              <span className="font-semibold text-slate-900">{currentItem?.label ?? "Overview"}</span>
            </div>
            <span className="truncate rounded border border-amber-300 bg-amber-50 px-2 py-0.5 text-[10px] font-semibold tracking-wide text-amber-900">
              SYNTHETIC DATA · NOT JAZZWORLD · DEMO
            </span>
          </div>
          <div className="flex shrink-0 items-center gap-2.5 text-xs">
            <div className="hidden items-center gap-1.5 sm:flex">
              <span className="font-medium text-slate-900">{user.username}</span>
              <StatusBadge value={user.role} />
            </div>
            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex items-center gap-1.5 rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-100"
            >
              <LogOut className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Sign out</span>
            </button>
          </div>
        </header>
        <main className="mx-auto w-full max-w-[1440px] flex-1 p-4 md:p-6">{children}</main>
      </div>
    </div>
  );
}
