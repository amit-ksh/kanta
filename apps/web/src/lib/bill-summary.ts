import type { BillListItem } from "@/lib/api";
import { billTotals, bills } from "@/lib/mock";

/** ASK / HOLD / DISPUTE lines need a person. Older APIs send no verdict_counts, so fall back to flagged_count. */
export const needsAttention = (bill: BillListItem) => bill.verdict_counts
  ? bill.verdict_counts.ASK + bill.verdict_counts.HOLD + bill.verdict_counts.DISPUTE > 0
  : bill.flagged_count > 0;

export const isAudited = (bill: BillListItem) => bill.status !== "DRAFT" && bill.line_count > 0;

const sampleStatus = {
  needs_attention: "AUDITED",
  waiting: "WAITING_ON_TRANSPORTER",
  pending_approval: "PENDING_APPROVAL",
  approved: "APPROVED",
} as const;

export const sampleBills: BillListItem[] = bills.map((bill) => {
  const totals = billTotals(bill);
  return {
    id: bill.id,
    bill_no: bill.billNo,
    transporter: bill.transporter,
    received_via: bill.via,
    line_count: bill.lines.length,
    total_billed: String(totals.billed),
    total_payable: String(totals.payable),
    flagged_count: totals.flagged,
    status: sampleStatus[bill.status],
    created_at: bill.receivedAt,
    run_id: null,
    verdict_counts: Object.fromEntries(
      (["APPROVE", "REDUCE", "DISPUTE", "HOLD", "ASK"] as const).map((v) =>
        [v, bill.lines.filter((line) => line.verdict.toUpperCase() === v).length])) as BillListItem["verdict_counts"],
    open_questions: totals.asks,
    reply_lang: "hi",
  };
});

export function approvalMetrics(rows: BillListItem[]) {
  const audited = rows.filter(isAudited);
  const savedPaise = audited.reduce((sum, row) =>
    sum + Math.round(Number(row.total_billed) * 100) - Math.round(Number(row.total_payable) * 100), 0);
  const clean = audited.filter((row) => row.flagged_count === 0).length;
  return {
    saved: savedPaise / 100,
    audited: audited.length,
    auto: audited.length ? clean / audited.length : 0,
    questions: audited.reduce((total, row) => total + (row.open_questions ?? row.verdict_counts?.ASK ?? 0), 0),
  };
}
