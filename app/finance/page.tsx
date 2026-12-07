"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ColumnDef } from "@tanstack/react-table";
import { Download, ShieldCheck, Upload } from "lucide-react";
import { api, downloadPdf } from "@/lib/api";
import { StatusBadge } from "@/components/status-badge";
import { DataTable } from "@/components/data-table";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

export default function FinancePage() {
  const [fin, setFin] = useState<any | null>(null);
  const [receipts, setReceipts] = useState<any[]>([]);
  const [budgets, setBudgets] = useState<any | null>(null);
  const [ocrFile, setOcrFile] = useState<File | null>(null);
  const [ocrMsg, setOcrMsg] = useState<string | null>(null);
  const [payReq, setPayReq] = useState({ supplier_name: "", amount: 5000, invoice_number: "", reason: "Vendor invoice settlement" });
  const [payMsg, setPayMsg] = useState<string | null>(null);

  const load = useCallback(async () => {
    const [f, r, b] = await Promise.all([api.getFinanceOverview(), api.getReceipts(), api.getFinanceBudgets().catch(() => null)]);
    setFin(f);
    setReceipts(r.items || []);
    setBudgets(b);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleOcrUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ocrFile) return;
    const res = await api.uploadReceiptOcr(ocrFile);
    setOcrMsg(`Extracted ${res.receipt_number}: ${res.extracted.party_name} · Amount ${res.extracted.total_amount} (PII redacted: ${res.pii_redacted_count})`);
    setOcrFile(null);
    load();
  };

  const handleVendorPaymentRequest = async (e: React.FormEvent) => {
    e.preventDefault();
    const res = await api.requestVendorPayment(payReq);
    setPayMsg(`Payment gated for human approval (${res.risk_level.toUpperCase()} risk). Approval ID: ${res.approval_id}`);
    setPayReq({ supplier_name: "", amount: 5000, invoice_number: "", reason: "Vendor invoice settlement" });
  };

  const s = fin?.summary || {};

  const receiptCols: ColumnDef<any>[] = [
    { accessorKey: "receipt_number", header: "Receipt #", cell: ({ row }) => <Link href={`/finance/receipts/${row.original.id}`} className="font-mono text-blue-600 hover:underline">{row.original.receipt_number}</Link> },
    { accessorKey: "party_name", header: "Party" },
    { accessorKey: "receipt_type", header: "Type", cell: ({ row }) => <span className="capitalize">{row.original.receipt_type.replace(/_/g, " ")}</span> },
    { accessorKey: "total_amount", header: "Amount", cell: ({ row }) => <span>{Number(row.original.total_amount).toLocaleString()}</span> },
    { accessorKey: "is_estimate", header: "Classification", cell: ({ row }) => <StatusBadge status={row.original.is_estimate ? "estimated" : "issued"} /> },
    {
      id: "pdf",
      header: "PDF",
      cell: ({ row }) => (
        <Button size="sm" variant="outline" className="h-7 text-xs" onClick={() => downloadPdf(`/api/v1/receipts/${row.original.id}/pdf`, `${row.original.receipt_number}.pdf`)}>
          <Download className="mr-1 h-3 w-3" />PDF
        </Button>
      ),
    },
  ];

  const expCols: ColumnDef<any>[] = [
    { accessorKey: "expense_code", header: "Code", cell: ({ row }) => <span className="font-mono">{row.original.expense_code}</span> },
    { accessorKey: "category", header: "Category" },
    { accessorKey: "description", header: "Description" },
    { accessorKey: "amount", header: "Amount", cell: ({ row }) => <span>{Number(row.original.amount).toLocaleString()}</span> },
    { accessorKey: "status", header: "Status", cell: ({ row }) => <StatusBadge status={row.original.status} /> },
  ];

  const invCols: ColumnDef<any>[] = [
    { accessorKey: "invoice_number", header: "Invoice #", cell: ({ row }) => <span className="font-mono">{row.original.invoice_number}</span> },
    { accessorKey: "amount", header: "Amount", cell: ({ row }) => <span>{Number(row.original.amount).toLocaleString()}</span> },
    { accessorKey: "status", header: "Status", cell: ({ row }) => <StatusBadge status={row.original.status} /> },
    {
      id: "pay",
      header: "Action",
      cell: ({ row }) =>
        row.original.status !== "paid" ? (
          <Button
            size="sm"
            variant="outline"
            className="h-7 text-xs"
            onClick={async () => {
              await api.recordPayment({ invoice_id: row.original.id, customer_id: row.original.customer_id, amount: row.original.amount, method: "ACH / NEFT" });
              load();
            }}
          >
            Record Settlement
          </Button>
        ) : (
          <span className="text-xs text-emerald-600 font-medium">Settled</span>
        ),
    },
  ];

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 lg:grid-cols-6 gap-4">
        <Card><CardContent className="p-4"><p className="text-xs text-slate-500">Settled Revenue</p><p className="text-lg font-semibold mt-1 text-emerald-600">{Number(s.settled_revenue || 0).toLocaleString()}</p></CardContent></Card>
        <Card><CardContent className="p-4"><p className="text-xs text-slate-500">Actual Expenses</p><p className="text-lg font-semibold mt-1">{Number(s.actual_expenses || 0).toLocaleString()}</p></CardContent></Card>
        <Card><CardContent className="p-4"><p className="text-xs text-slate-500">Estimated Costs</p><p className="text-lg font-semibold mt-1 text-amber-600">{Number(s.estimated_expenses || 0).toLocaleString()}</p></CardContent></Card>
        <Card><CardContent className="p-4"><p className="text-xs text-slate-500">Accounts Receivable</p><p className="text-lg font-semibold mt-1">{Number(budgets?.accounts_receivable ?? s.outstanding_invoices ?? 0).toLocaleString()}</p></CardContent></Card>
        <Card><CardContent className="p-4"><p className="text-xs text-slate-500">Accounts Payable</p><p className="text-lg font-semibold mt-1">{Number(budgets?.accounts_payable || 0).toLocaleString()}</p></CardContent></Card>
        <Card><CardContent className="p-4"><p className="text-xs text-slate-500">Active Budgets</p><p className="text-lg font-semibold mt-1">{(budgets?.budgets || []).length}</p></CardContent></Card>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center gap-2 text-sm font-semibold"><Upload className="h-4 w-4 text-blue-600" />Receipt / Invoice OCR Extraction</CardTitle>
            <CardDescription className="text-xs">Upload PDF, TXT, CSV, DOCX, or XLSX receipts for automated extraction, PII redaction, and expense logging.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 text-xs">
            <form onSubmit={handleOcrUpload} className="flex flex-wrap items-center gap-2">
              <input type="file" accept=".pdf,.txt,.csv,.docx,.xlsx" onChange={(e) => setOcrFile(e.target.files?.[0] || null)} className="text-xs flex-1" />
              <Button type="submit" size="sm" disabled={!ocrFile} className="bg-blue-600 hover:bg-blue-700 text-white">Extract &amp; Record</Button>
            </form>
            {ocrMsg && <p className="text-emerald-600 font-medium">{ocrMsg}</p>}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center gap-2 text-sm font-semibold"><ShieldCheck className="h-4 w-4 text-amber-600" />Approval-Gated Vendor Payment</CardTitle>
            <CardDescription className="text-xs">Autonomous payouts are blocked by policy; all vendor payments route to the Approval Center.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 text-xs">
            <form onSubmit={handleVendorPaymentRequest} className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <div><Label className="text-[11px]">Vendor</Label><Input required placeholder="Vendor Name" value={payReq.supplier_name} onChange={(e) => setPayReq({ ...payReq, supplier_name: e.target.value })} /></div>
              <div><Label className="text-[11px]">Amount</Label><Input type="number" required min={1} value={payReq.amount} onChange={(e) => setPayReq({ ...payReq, amount: Number(e.target.value) })} /></div>
              <div className="flex items-end"><Button type="submit" size="sm" variant="outline" className="w-full">Request Approval</Button></div>
            </form>
            {payMsg && <p className="text-amber-700 dark:text-amber-300 font-medium">{payMsg} <Link href="/approvals" className="underline ml-1">Open Approvals</Link></p>}
          </CardContent>
        </Card>
      </div>

      <Tabs defaultValue="receipts">
        <TabsList>
          <TabsTrigger value="receipts">Receipts ({receipts.length})</TabsTrigger>
          <TabsTrigger value="expenses">Expenses ({(fin?.expenses || []).length})</TabsTrigger>
          <TabsTrigger value="invoices">Invoices ({(fin?.invoices || []).length})</TabsTrigger>
          <TabsTrigger value="budgets">Department Budgets ({(budgets?.budgets || []).length})</TabsTrigger>
        </TabsList>
        <TabsContent value="receipts" className="mt-4"><DataTable data={receipts} columns={receiptCols} searchPlaceholder="Search receipts..." /></TabsContent>
        <TabsContent value="expenses" className="mt-4"><DataTable data={fin?.expenses || []} columns={expCols} searchPlaceholder="Search expenses..." /></TabsContent>
        <TabsContent value="invoices" className="mt-4"><DataTable data={fin?.invoices || []} columns={invCols} searchPlaceholder="Search invoices..." /></TabsContent>
        <TabsContent value="budgets" className="mt-4 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {(budgets?.budgets || []).map((b: any) => (
            <Card key={b.id}>
              <CardContent className="p-4 text-xs space-y-1">
                <p className="font-semibold text-sm">{b.department} ({b.fiscal_period})</p>
                <p>Allocated: <strong>{Number(b.allocated_amount).toLocaleString()}</strong></p>
                <p>Spent: {Number(b.spent_amount).toLocaleString()} · Committed: {Number(b.committed_amount).toLocaleString()}</p>
                <p className="text-emerald-600 font-semibold">Remaining: {Number(b.remaining_amount).toLocaleString()}</p>
              </CardContent>
            </Card>
          ))}
        </TabsContent>
      </Tabs>
    </div>
  );
}
