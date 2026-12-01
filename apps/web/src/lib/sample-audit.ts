import type { AuditLine, BillDetail } from "@/lib/api";
import { billTotals, type Bill } from "@/lib/mock";

const documents = [
  { evidence_id: "lr", kind: "lr_photo" },
  { evidence_id: "pod", kind: "pod_photo" },
  { evidence_id: "bill", kind: "bill_pdf" },
  { evidence_id: "voice", kind: "voice_note" },
] as const;

export function sampleAudit(bill: Bill): BillDetail {
  const totals = billTotals(bill);
  return {
    id: bill.id,
    bill_no: bill.billNo,
    transporter_name: bill.transporter,
    status: bill.status === "approved" ? "APPROVED" : bill.status === "pending_approval" ? "PENDING_APPROVAL"
      : bill.status === "waiting" ? "WAITING_ON_TRANSPORTER" : "AUDITED",
    total_billed: String(totals.billed),
    total_payable: String(totals.payable),
    open_questions: totals.asks,
    needs_human_approval: true,
    reply_lang: "hi",
    public_url: "",
    documents: documents.map((doc) => ({ ...doc, path: "", url: "", confidence: 0, mime: null })),
    lines: bill.lines.map((line, i) => ({
      line_no: i + 1,
      charge_type: "other",
      description: line.charge,
      billed_amount: String(line.billed),
      payable_amount: line.payable === null ? null : String(line.payable),
      verdict: line.verdict.toUpperCase() as AuditLine["verdict"],
      explanation: line.reason,
      transporter_reason: line.reason,
      reason_en: line.reason,
      reason_hi: line.reason,
      rule_ids: line.ruleId ? [line.ruleId] : [],
      match_score: line.confidence,
      evidence: [{ evidence_id: line.source }],
    })),
  };
}
