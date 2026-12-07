"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { api } from "@/lib/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

export default function UsersPermissionsPage() {
  const [users, setUsers] = useState<any[]>([]);
  const [roles, setRoles] = useState<any[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [uRes, rRes] = await Promise.all([api.getUsers(), api.getRoles()]);
      setUsers(uRes.items || []);
      setRoles(rRes.roles || []);
    } catch (err: any) {
      setError(err?.message || "Admin permission required to manage users and roles.");
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="space-y-6">
      <Link href="/settings" className="inline-flex items-center gap-1.5 text-xs text-slate-500 hover:text-slate-900">
        <ArrowLeft className="h-3.5 w-3.5" />
        Back to Settings
      </Link>

      {error ? (
        <Card><CardContent className="py-10 text-center text-sm text-rose-600">{error}</CardContent></Card>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <Card>
            <CardHeader className="pb-2"><CardTitle className="text-sm font-semibold">Organization Users</CardTitle></CardHeader>
            <CardContent className="space-y-2.5 text-xs">
              {users.map((u) => {
                const currentRole = roles.find((r) => r.name === u.roles[0]);
                return (
                  <div key={u.id} className="rounded border p-3 flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <p className="font-semibold">{u.full_name}</p>
                      <p className="text-slate-500">{u.email} · {u.department}</p>
                    </div>
                    <Select
                      value={currentRole?.id || ""}
                      onValueChange={async (roleId) => {
                        await api.assignUserRole(u.id, roleId);
                        load();
                      }}
                    >
                      <SelectTrigger className="w-44 h-8 text-xs"><SelectValue placeholder="Assign role" /></SelectTrigger>
                      <SelectContent>
                        {roles.map((r) => <SelectItem key={r.id} value={r.id}>{r.name}</SelectItem>)}
                      </SelectContent>
                    </Select>
                  </div>
                );
              })}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2"><CardTitle className="text-sm font-semibold">RBAC Role Matrix</CardTitle></CardHeader>
            <CardContent className="space-y-2.5 text-xs">
              {roles.map((r) => (
                <div key={r.id} className="rounded border p-3">
                  <p className="font-semibold">{r.name}</p>
                  <p className="text-slate-500 mt-0.5">{r.description}</p>
                  <p className="mt-1.5 font-mono text-[10px] text-slate-500">{(r.permissions || []).join(", ")}</p>
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
