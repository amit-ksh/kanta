import type { BillListItem } from "@/lib/api";
import type { BillMoney } from "@/lib/report-fields";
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
    // Same definitions as the API: savings = REDUCE + DISPUTE lines, held = HOLD lines.
    savings: String(bill.lines
      .filter((line) => ["reduce", "dispute"].includes(line.verdict.toLowerCase()))
      .reduce((sum, line) => sum + line.billed - (line.payable ?? 0), 0)),
    held: String(bill.lines
      .filter((line) => line.verdict.toLowerCase() === "hold")
      .reduce((sum, line) => sum + line.billed - (line.payable ?? 0), 0)),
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

const paise = (value: string | number) => Math.round(Number(value) * 100);

export function approvalMetrics(rows: BillListItem[]) {
  const audited = rows.filter(isAudited);
  // Savings = billed - payable on REDUCE/DISPUTE lines only, as sent by the API. An API without the field
  // falls back to billed - payable, which also counts held lines, so `held` stays unknown (null) then.
  const hasSavings = audited.every((row) => (row as BillMoney).savings != null);
  const savedPaise = audited.reduce((sum, row) =>
    sum + (hasSavings ? paise((row as BillMoney).savings!) : paise(row.total_billed) - paise(row.total_payable)), 0);
  const hasHeld = audited.every((row) => (row as BillMoney).held != null);
  const heldPaise = audited.reduce((sum, row) => sum + paise((row as BillMoney).held ?? 0), 0);
  const clean = audited.filter((row) => row.flagged_count === 0).length;
  return {
    saved: savedPaise / 100,
    held: hasHeld ? heldPaise / 100 : null,
    audited: audited.length,
    auto: audited.length ? clean / audited.length : 0,
    questions: audited.reduce((total, row) => total + (row.open_questions ?? row.verdict_counts?.ASK ?? 0), 0),
  };
}
