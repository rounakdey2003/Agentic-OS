"use client";

import React, { useCallback, useEffect, useState } from "react";
import { BookOpen, Plus, Search, ShieldCheck, Upload } from "lucide-react";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";

export default function KnowledgeBasePage() {
  const [query, setQuery] = useState("");
  const [deptFilter, setDeptFilter] = useState("All");
  const [data, setData] = useState<any | null>(null);
  const [scopedHits, setScopedHits] = useState<any[]>([]);
  const [open, setOpen] = useState(false);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadMeta, setUploadMeta] = useState({ title: "", category: "SOP", department: "All", source: "Uploaded Enterprise File", access_roles: "Admin,Operations Manager,Finance Controller,Viewer" });
  const [docForm, setDocForm] = useState({ title: "", category: "SOP", source: "Company Operations Manual", content: "" });
  const [msg, setMsg] = useState<string | null>(null);

  const load = useCallback(async (q?: string) => {
    const res = await api.getKnowledgeBase(q);
    setData(res);
    if (q && q.trim()) {
      const scoped = await api.searchKnowledgeScoped(q.trim(), deptFilter === "All" ? undefined : deptFilter).catch(() => ({ items: [] }));
      setScopedHits(scoped.items || []);
    } else {
      setScopedHits([]);
    }
  }, [deptFilter]);

  useEffect(() => {
    load();
  }, [load]);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    load(query);
  };

  const handleAddDoc = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.addKnowledgeDoc({ ...docForm, tags: [docForm.category.toLowerCase()] });
    setOpen(false);
    setDocForm({ title: "", category: "SOP", source: "Company Operations Manual", content: "" });
    load(query);
  };

  const handleUploadFile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!uploadFile) return;
    const fd = new FormData();
    fd.append("title", uploadMeta.title || uploadFile.name);
    fd.append("category", uploadMeta.category);
    fd.append("department", uploadMeta.department);
    fd.append("source", uploadMeta.source);
    fd.append("access_roles", uploadMeta.access_roles);
    fd.append("file", uploadFile);
    const res = await api.uploadKnowledgeFile(fd);
    setMsg(`Indexed '${res.title}' (${res.file_type.toUpperCase()}, v${res.version}, ${res.chunks_indexed} chunks, ${res.pii_redacted} PII redacted).`);
    setUploadOpen(false);
    setUploadFile(null);
    load(query);
  };

  const hitsToShow = scopedHits.length > 0 ? scopedHits : (data?.search_hits || []);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <form onSubmit={handleSearch} className="flex gap-2 flex-1 max-w-2xl">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-slate-400" />
            <Input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Semantic RAG search across SOPs, policies, PDFs, DOCX, CSV, XLSX..."
              className="pl-8 bg-white dark:bg-slate-900"
            />
          </div>
          <Input value={deptFilter} onChange={(e) => setDeptFilter(e.target.value)} placeholder="Department" className="w-36 bg-white dark:bg-slate-900" />
          <Button type="submit" className="bg-blue-600 hover:bg-blue-700 text-white">Search RAG</Button>
        </form>

        <div className="flex items-center gap-2">
          <Dialog open={uploadOpen} onOpenChange={setUploadOpen}>
            <DialogTrigger asChild>
              <Button size="sm" variant="outline">
                <Upload className="mr-1.5 h-3.5 w-3.5" />Upload File (PDF/DOCX/CSV/XLSX)
              </Button>
            </DialogTrigger>
            <DialogContent>
              <DialogHeader><DialogTitle>Upload Enterprise Knowledge Document</DialogTitle></DialogHeader>
              <form onSubmit={handleUploadFile} className="space-y-3 text-xs">
                <div><Label>Title</Label><Input required value={uploadMeta.title} onChange={(e) => setUploadMeta({ ...uploadMeta, title: e.target.value })} className="mt-1" /></div>
                <div className="grid grid-cols-2 gap-2">
                  <div><Label>Category</Label><Input value={uploadMeta.category} onChange={(e) => setUploadMeta({ ...uploadMeta, category: e.target.value })} className="mt-1" /></div>
                  <div><Label>Department</Label><Input value={uploadMeta.department} onChange={(e) => setUploadMeta({ ...uploadMeta, department: e.target.value })} className="mt-1" /></div>
                </div>
                <div><Label>Authorized Roles (comma-separated)</Label><Input value={uploadMeta.access_roles} onChange={(e) => setUploadMeta({ ...uploadMeta, access_roles: e.target.value })} className="mt-1" /></div>
                <div>
                  <Label>File (.pdf, .docx, .txt, .csv, .xlsx)</Label>
                  <input type="file" accept=".pdf,.docx,.txt,.csv,.xlsx" required onChange={(e) => setUploadFile(e.target.files?.[0] || null)} className="mt-1 block w-full text-xs" />
                </div>
                <Button type="submit" className="w-full bg-blue-600 hover:bg-blue-700 text-white">Extract, Redact PII &amp; Index</Button>
              </form>
            </DialogContent>
          </Dialog>

          <Dialog open={open} onOpenChange={setOpen}>
            <DialogTrigger asChild>
              <Button size="sm" className="bg-blue-600 hover:bg-blue-700 text-white">
                <Plus className="mr-1.5 h-3.5 w-3.5" />Add Text SOP
              </Button>
            </DialogTrigger>
            <DialogContent>
              <DialogHeader><DialogTitle>Add Knowledge Document (RAG Indexed)</DialogTitle></DialogHeader>
              <form onSubmit={handleAddDoc} className="space-y-3 text-sm">
                <div><Label>Title</Label><Input required value={docForm.title} onChange={(e) => setDocForm({ ...docForm, title: e.target.value })} className="mt-1" /></div>
                <div className="grid grid-cols-2 gap-2">
                  <div><Label>Category</Label><Input value={docForm.category} onChange={(e) => setDocForm({ ...docForm, category: e.target.value })} className="mt-1" /></div>
                  <div><Label>Source</Label><Input value={docForm.source} onChange={(e) => setDocForm({ ...docForm, source: e.target.value })} className="mt-1" /></div>
                </div>
                <div><Label>Content</Label><Textarea required rows={5} value={docForm.content} onChange={(e) => setDocForm({ ...docForm, content: e.target.value })} className="mt-1" /></div>
                <Button type="submit" className="w-full bg-blue-600 hover:bg-blue-700 text-white">Index Document</Button>
              </form>
            </DialogContent>
          </Dialog>
        </div>
      </div>

      {msg && <div className="rounded border border-emerald-300 bg-emerald-50 dark:bg-emerald-950/30 px-3 py-2 text-xs text-emerald-700 dark:text-emerald-300">{msg}</div>}

      {hitsToShow.length > 0 && (
        <Card className="border-blue-200 dark:border-blue-800">
          <CardHeader className="pb-2"><CardTitle className="text-sm font-semibold">Semantic RAG Matches (Role-Authorized)</CardTitle></CardHeader>
          <CardContent className="space-y-2 text-xs">
            {hitsToShow.map((h: any, i: number) => (
              <div key={i} className="rounded border p-2.5">
                <div className="flex justify-between font-medium">
                  <span>{h.title} ({h.category} · {h.department || "All"})</span>
                  <span className="font-mono text-blue-600">score: {h.score}</span>
                </div>
                <p className="mt-1 text-slate-600 dark:text-slate-400">{h.content}</p>
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader className="pb-2"><CardTitle className="flex items-center gap-2 text-sm font-semibold"><ShieldCheck className="h-4 w-4 text-blue-600" />Active Company Policies</CardTitle></CardHeader>
          <CardContent className="space-y-2.5 text-xs">
            {(data?.policies || []).map((p: any) => (
              <div key={p.id} className="rounded border p-3 flex items-start justify-between gap-3">
                <div>
                  <p className="font-semibold">{p.policy_code} — {p.name}</p>
                  <p className="mt-1 text-slate-600 dark:text-slate-400">{p.rule_description}</p>
                </div>
                <Switch
                  checked={p.is_active}
                  onCheckedChange={async (checked) => {
                    await api.updatePolicy(p.id, { is_active: checked });
                    load(query);
                  }}
                />
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2"><CardTitle className="flex items-center gap-2 text-sm font-semibold"><BookOpen className="h-4 w-4 text-blue-600" />Knowledge Documents</CardTitle></CardHeader>
          <CardContent className="space-y-2.5 text-xs">
            {(data?.documents || []).length ? (
              data.documents.map((d: any) => (
                <div key={d.id} className="rounded border p-3">
                  <div className="flex items-center justify-between">
                    <p className="font-semibold">{d.title}</p>
                    <span className="font-mono text-[10px] text-slate-400">v{d.version || 1} · {(d.file_type || "txt").toUpperCase()}</span>
                  </div>
                  <p className="text-[11px] text-slate-400">{d.category} · {d.department || "All"} · {d.source}</p>
                  <p className="mt-1 text-slate-600 dark:text-slate-400 line-clamp-3">{d.content}</p>
                </div>
              ))
            ) : (
              <p className="text-slate-500 py-6 text-center">No documents uploaded yet. Upload PDF, DOCX, TXT, CSV, or XLSX files for RAG.</p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
