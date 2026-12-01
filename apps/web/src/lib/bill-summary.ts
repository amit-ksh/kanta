import type { BillDetail, BillListItem } from "@/lib/api";
import { billTotals, bills, type Bill } from "@/lib/mock";

export const needsAttention = (bill?: BillDetail) =>
  (bill?.lines ?? []).some(({ verdict }) => verdict === "ASK" || verdict === "HOLD" || verdict === "DISPUTE");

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
  };
});

export const sampleNeedsAttention = (bill: Bill) =>
  bill.lines.some(({ verdict }) => verdict === "ask" || verdict === "hold" || verdict === "dispute");

export function approvalMetrics(rows: BillListItem[], details: BillDetail[]) {
  const audited = rows.filter(isAudited);
  const savedPaise = audited.reduce((sum, row) =>
    sum + Math.round(Number(row.total_billed) * 100) - Math.round(Number(row.total_payable) * 100), 0);
  const automatic = details.filter((bill) => !bill.needs_human_approval && bill.status !== "DRAFT" && bill.lines?.length).length;
  return {
    saved: savedPaise / 100,
    audited: audited.length,
    auto: audited.length ? automatic / audited.length : 0,
    questions: details.reduce((total, bill) => total + bill.open_questions, 0),
  };
}
