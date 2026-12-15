"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  CheckSquare,
  Database,
  Download,
  FileSearch,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  Scale,
  ShieldAlert,
  SlidersHorizontal,
  Users,
  X,
} from "lucide-react";
import { useAuth } from "@/components/AuthProvider";

interface NavItem {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  adminOnly?: boolean;
}

const NAV_ITEMS: NavItem[] = [
  { href: "/", label: "Executive Overview", icon: LayoutDashboard },
  { href: "/revenue-assurance", label: "Revenue Assurance", icon: Activity },
  { href: "/reconciliation", label: "Reconciliation", icon: Scale },
  { href: "/fraud", label: "Fraud Intelligence", icon: ShieldAlert },
  { href: "/controls", label: "Control Catalog", icon: SlidersHorizontal },
  { href: "/investigations", label: "Investigations", icon: FileSearch },
  { href: "/approvals", label: "Preventive Approvals", icon: CheckSquare },
  { href: "/data-ops", label: "Data Operations", icon: Database },
  { href: "/exports", label: "BI & Exports", icon: Download },
  { href: "/audit", label: "Audit History", icon: History },
  { href: "/admin", label: "Admin & Users", icon: Users, adminOnly: true },
];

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
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-600">
        Verifying session...
      </div>
    );
  }

  if (!user) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center bg-slate-100 p-6">
        <div className="w-full max-w-md border border-slate-300 bg-white p-6 shadow-sm">
          <div className="mb-2 inline-block border border-amber-300 bg-amber-50 px-2 py-0.5 text-xs font-semibold text-amber-900">
            SYNTHETIC DATA · DEMO
          </div>
          <h1 className="text-lg font-semibold text-slate-900">RevenueGuard AI v3</h1>
          <p className="mt-1 text-sm text-slate-600">
            Authentication is required to access assurance analytics and case governance.
          </p>
          <Link
            href="/login"
            className="mt-4 inline-block bg-teal-700 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-600"
          >
            Sign in
          </Link>
        </div>
      </div>
    );
  }

  const visibleItems = NAV_ITEMS.filter((i) => !i.adminOnly || user.role === "Admin");

  const handleLogout = async () => {
    await logout();
    router.push("/login");
  };

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      {/* Desktop Sidebar */}
      <aside
        className={`hidden border-r border-slate-800 bg-navy-900 text-slate-200 md:flex md:flex-col ${
          collapsed ? "w-16" : "w-60"
        }`}
      >
        <div className="flex h-14 items-center justify-between border-b border-slate-800 px-3">
          {!collapsed && (
            <span className="text-sm font-semibold tracking-tight text-white">RevenueGuard AI</span>
          )}
          <button
            type="button"
            aria-label="Toggle navigation"
            onClick={() => setCollapsed((c) => !c)}
            className="p-1 text-slate-400 hover:text-white"
          >
            <Menu className="h-4 w-4" />
          </button>
        </div>
        <nav aria-label="Main navigation" className="flex-1 space-y-0.5 p-2">
          {visibleItems.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center gap-2.5 px-2.5 py-2 text-xs font-medium ${
                  active
                    ? "border-l-2 border-teal-500 bg-navy-800 text-white"
                    : "text-slate-300 hover:bg-navy-800 hover:text-white"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                {!collapsed && <span>{item.label}</span>}
              </Link>
            );
          })}
        </nav>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden">
          <div className="w-64 bg-navy-900 p-3 text-slate-200">
            <div className="mb-3 flex items-center justify-between border-b border-slate-800 pb-2">
              <span className="text-sm font-semibold text-white">RevenueGuard AI</span>
              <button
                type="button"
                aria-label="Close navigation"
                onClick={() => setMobileOpen(false)}
                className="p-1 text-slate-300"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <nav className="space-y-1">
              {visibleItems.map((item) => {
                const Icon = item.icon;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={() => setMobileOpen(false)}
                    className="flex items-center gap-2 px-2 py-2 text-xs text-slate-200 hover:bg-navy-800"
                  >
                    <Icon className="h-4 w-4" />
                    <span>{item.label}</span>
                  </Link>
                );
              })}
            </nav>
          </div>
          <button
            type="button"
            aria-label="Dismiss drawer"
            className="flex-1 bg-black/40"
            onClick={() => setMobileOpen(false)}
          />
        </div>
      )}

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 items-center justify-between border-b border-slate-200 bg-white px-4">
          <div className="flex items-center gap-3">
            <button
              type="button"
              aria-label="Open menu"
              onClick={() => setMobileOpen(true)}
              className="p-1 text-slate-700 md:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span className="border border-amber-300 bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-900">
              SYNTHETIC DATA · NOT JAZZWORLD · DEMO
            </span>
          </div>
          <div className="flex items-center gap-3 text-xs">
            <span className="text-slate-600">
              <strong className="text-slate-900">{user.username}</strong> ({user.role})
            </span>
            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex items-center gap-1 border border-slate-300 px-2.5 py-1 text-slate-700 hover:bg-slate-100"
            >
              <LogOut className="h-3.5 w-3.5" />
              <span>Sign out</span>
            </button>
          </div>
        </header>
        <main className="flex-1 p-4 md:p-6">{children}</main>
      </div>
    </div>
  );
}
