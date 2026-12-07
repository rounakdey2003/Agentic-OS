"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, Download } from "lucide-react";
import { api, downloadPdf } from "@/lib/api";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export default function ReceiptDetailPage() {
  const params = useParams<{ id: string }>();
  const [rcpt, setRcpt] = useState<any | null>(null);

  useEffect(() => {
    if (!params?.id) return;
    api.getReceiptDetail(params.id).then(setRcpt);
  }, [params?.id]);

  if (!rcpt) return <div className="py-12 text-center text-sm text-slate-500">Loading receipt...</div>;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <Link href="/finance" className="inline-flex items-center gap-1.5 text-xs text-slate-500 hover:text-slate-900">
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Finance & Receipts
        </Link>
        <Button size="sm" onClick={() => downloadPdf(`/api/v1/receipts/${rcpt.id}/pdf`, `${rcpt.receipt_number}.pdf`)} className="bg-blue-600 hover:bg-blue-700 text-white text-xs">
          <Download className="mr-1.5 h-3.5 w-3.5" />
          Download PDF Receipt
        </Button>
      </div>

      <Card>
        <CardHeader>
          <div className="flex items-center justify-between">
            <CardTitle className="font-mono text-base">{rcpt.receipt_number}</CardTitle>
            <StatusBadge status={rcpt.is_estimate ? "estimated" : "issued"} />
          </div>
        </CardHeader>
        <CardContent className="space-y-4 text-xs">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="rounded border p-3"><span className="text-slate-500 block">Party</span><span className="font-semibold">{rcpt.party_name}</span></div>
            <div className="rounded border p-3"><span className="text-slate-500 block">Total</span><span className="font-semibold">INR {Number(rcpt.total_amount).toLocaleString()}</span></div>
            <div className="rounded border p-3"><span className="text-slate-500 block">Settlement Mode</span><span className="font-semibold">{rcpt.payment_mode}</span></div>
            <div className="rounded border p-3"><span className="text-slate-500 block">Workflow</span>{rcpt.origin_workflow_id ? <Link href={`/workflows/${rcpt.origin_workflow_id}`} className="text-blue-600 hover:underline font-medium">View Workflow</Link> : <span>Manual</span>}</div>
          </div>

          <div className="rounded border border-slate-200 dark:border-slate-800 overflow-hidden">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 dark:bg-slate-900 border-b">
                <tr>
                  <th className="px-3 py-2">Description</th>
                  <th className="px-3 py-2">Qty</th>
                  <th className="px-3 py-2">Unit Price</th>
                  <th className="px-3 py-2">Subtotal</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {(rcpt.line_items || []).map((li: any, idx: number) => (
                  <tr key={idx}>
                    <td className="px-3 py-2">{li.description}</td>
                    <td className="px-3 py-2">{li.quantity}</td>
                    <td className="px-3 py-2">INR {Number(li.unit_price).toLocaleString()}</td>
                    <td className="px-3 py-2 font-medium">INR {Number(li.amount).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
