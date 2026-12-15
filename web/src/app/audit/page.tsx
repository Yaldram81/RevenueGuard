"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";

interface AuditResp {
  governance_audit: Array<{
    audit_id: number;
    request_id: string;
    entity_type: string;
    entity_id: string;
    action: string;
    actor_username: string;
    created_at: string;
  }>;
  auth_audit: Array<{
    audit_id: number;
    action: string;
    target_id: string;
    detail: string;
    created_at: string;
  }>;
}

export default function AuditPage() {
  const [data, setData] = useState<AuditResp | null>(null);

  useEffect(() => {
    void apiFetch<AuditResp>("/api/v3/audit/recent").then(setData);
  }, []);

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-semibold text-slate-900">Append-Only Audit History</h1>
        <p className="text-xs text-slate-600">Protected by SQLite BEFORE UPDATE / BEFORE DELETE triggers.</p>
      </div>
      {data && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <section className="border border-slate-200 bg-white p-4">
            <h2 className="mb-2 text-sm font-semibold">Governance Audit</h2>
            {data.governance_audit.length === 0 ? (
              <p className="text-xs text-slate-500">No governance transitions recorded yet.</p>
            ) : (
              <table className="w-full text-left text-xs">
                <thead className="border-b bg-slate-50">
                  <tr>
                    <th className="px-2 py-1.5">Action</th>
                    <th className="px-2 py-1.5">Entity</th>
                    <th className="px-2 py-1.5">Actor</th>
                    <th className="px-2 py-1.5">Timestamp</th>
                  </tr>
                </thead>
                <tbody>
                  {data.governance_audit.map((a) => (
                    <tr key={a.audit_id} className="border-b border-slate-100">
                      <td className="px-2 py-1.5 font-mono">{a.action}</td>
                      <td className="px-2 py-1.5">{a.entity_id}</td>
                      <td className="px-2 py-1.5">{a.actor_username}</td>
                      <td className="px-2 py-1.5 text-slate-500">{a.created_at}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
          <section className="border border-slate-200 bg-white p-4">
            <h2 className="mb-2 text-sm font-semibold">Authentication Audit</h2>
            <table className="w-full text-left text-xs">
              <thead className="border-b bg-slate-50">
                <tr>
                  <th className="px-2 py-1.5">Action</th>
                  <th className="px-2 py-1.5">Detail</th>
                  <th className="px-2 py-1.5">Timestamp</th>
                </tr>
              </thead>
              <tbody>
                {data.auth_audit.map((a) => (
                  <tr key={a.audit_id} className="border-b border-slate-100">
                    <td className="px-2 py-1.5 font-mono">{a.action}</td>
                    <td className="px-2 py-1.5">{a.detail}</td>
                    <td className="px-2 py-1.5 text-slate-500">{a.created_at}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </div>
      )}
    </div>
  );
}
