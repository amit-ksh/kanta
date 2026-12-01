// Realistic MOCK data mirroring design/design-system.html. Replace with API calls later.

export type Verdict = "approve" | "reduce" | "dispute" | "hold" | "ask";
export type EvidenceTab = "lr" | "pod" | "bill" | "voice";

export interface BillLine {
  id: string;
  charge: string;
  verdict: Verdict;
  /** null = no match */
  confidence: number | null;
  ruleId: string | null;
  reason: string;
  reasonHi: string;
  billed: number;
  /** null = not decided yet (ASK) */
  payable: number | null;
  source: EvidenceTab;
}

export interface Bill {
  id: string;
  billNo: string;
  transporter: string;
  via: "whatsapp" | "upload";
  receivedAt: string;
  docs: number;
  status: "needs_attention" | "pending_approval" | "approved" | "waiting";
  lines: BillLine[];
}

export const srrBill: Bill = {
  id: "SRR-2611-0457",
  billNo: "SRR/2611/0457",
  transporter: "Shree Ram Roadlines",
  via: "whatsapp",
  receivedAt: "26 Nov 2026, 10:02",
  docs: 4,
  status: "needs_attention",
  lines: [
    {
      id: "l1",
      charge: "Base freight",
      verdict: "approve",
      confidence: 0.94,
      ruleId: "RATE-PNQ-NSK-32FT",
      reason: "Matches contract rate Pune–Nashik 32ft SXL",
      reasonHi: "कॉन्ट्रैक्ट रेट से मेल खाता है",
      billed: 18400,
      payable: 18400,
      source: "lr",
    },
    {
      id: "l2",
      charge: "Detention · 2 days",
      verdict: "hold",
      confidence: 0.88,
      ruleId: "R-DET-01",
      reason: "Unloaded in 18h, inside the 24h free time in the contract",
      reasonHi: "गाड़ी 18 घंटे में खाली हुई, 24 घंटे के फ्री टाइम के अंदर",
      billed: 6000,
      payable: 0,
      source: "pod",
    },
    {
      id: "l3",
      charge: "Extra drop · Sinnar",
      verdict: "reduce",
      confidence: 0.72,
      ruleId: "R-DRP-01",
      reason: "Contract allows 1 free drop; extra drop capped at ₹1,500",
      reasonHi: "कॉन्ट्रैक्ट में 1 ड्रॉप फ्री है; अतिरिक्त ड्रॉप ₹1,500",
      billed: 2500,
      payable: 1500,
      source: "bill",
    },
    {
      id: "l4",
      charge: "Loading charges",
      verdict: "dispute",
      confidence: 0.97,
      ruleId: "R-DUP-02",
      reason: "LR 458821 already billed on #SRR/2611/0449",
      reasonHi: "LR 458821 पहले ही बिल 0449 में लगाया गया है",
      billed: 1200,
      payable: 0,
      source: "lr",
    },
    {
      id: "l5",
      charge: "Toll (return)",
      verdict: "ask",
      confidence: null,
      ruleId: null,
      reason: "Truck no. fits 2 trips, asked which LR",
      reasonHi: "गाड़ी दो ट्रिप में फिट होती है, LR पूछा गया",
      billed: 0,
      payable: null,
      source: "voice",
    },
  ],
};

export const billTotals = (b: Bill) => {
  const billed = b.lines.reduce((s, l) => s + l.billed, 0);
  const payable = b.lines.reduce((s, l) => s + (l.payable ?? 0), 0);
  const asks = b.lines.filter((l) => l.verdict === "ask").length;
  const flagged = b.lines.filter((l) => l.verdict !== "approve").length;
  const decided = b.lines.length - asks;
  return { billed, payable, saved: billed - payable, asks, flagged, decided };
};

const simple = (id: string, billed: number, payable: number | null, verdict: Verdict = "approve"): BillLine => ({
  ...srrBill.lines[0],
  id,
  billed,
  payable,
  verdict,
});

export const bills: Bill[] = [
  srrBill,
  {
    id: "VTL-2611-1180",
    billNo: "VTL/2611/1180",
    transporter: "Vijay Transport Lines",
    via: "upload",
    receivedAt: "26 Nov 2026, 09:41",
    docs: 3,
    status: "needs_attention",
    lines: [simple("a1", 42000, 42000), simple("a2", 9000, 4500, "reduce")],
  },
  {
    id: "GRC-2611-0092",
    billNo: "GRC/2611/0092",
    transporter: "Gupta Roadcarriers",
    via: "whatsapp",
    receivedAt: "25 Nov 2026, 18:20",
    docs: 2,
    status: "pending_approval",
    lines: [simple("b1", 31500, 31500), simple("b2", 1800, 1800)],
  },
  {
    id: "MKT-2611-0310",
    billNo: "MKT/2611/0310",
    transporter: "Mahalaxmi Karwan Transport",
    via: "whatsapp",
    receivedAt: "25 Nov 2026, 14:05",
    docs: 5,
    status: "waiting",
    lines: [simple("c1", 56200, 56200), simple("c2", 2200, null, "ask")],
  },
  {
    id: "NHL-2611-0204",
    billNo: "NHL/2611/0204",
    transporter: "National Hind Logistics",
    via: "upload",
    receivedAt: "24 Nov 2026, 11:30",
    docs: 3,
    status: "approved",
    lines: [simple("d1", 24800, 24800)],
  },
];

export const statusOrder: Record<Bill["status"], number> = {
  needs_attention: 0,
  waiting: 1,
  pending_approval: 2,
  approved: 3,
};

export const kpis = { saved: "₹4.8L", audited: "1,240", auto: "86%", avgTime: "2m 14s" };

export const approvals = [
  { id: "SRR-2611-0457", billNo: "SRR/2611/0457", transporter: "Shree Ram Roadlines", billed: 28100, payable: 19900, flagged: 4 },
  { id: "GRC-2611-0092", billNo: "GRC/2611/0092", transporter: "Gupta Roadcarriers", billed: 33300, payable: 33300, flagged: 0 },
  { id: "VTL-2611-1180", billNo: "VTL/2611/1180", transporter: "Vijay Transport Lines", billed: 51000, payable: 46500, flagged: 1 },
];

export const transporters = [
  { id: "t1", name: "Shree Ram Roadlines", gstin: "27AAECS1234F1Z5", phone: "+91 98•••• 1204", lang: "hi", bills: 42, disputed: "6.4%" },
  { id: "t2", name: "Vijay Transport Lines", gstin: "27AABCV5521K1Z2", phone: "+91 97•••• 8830", lang: "hi", bills: 31, disputed: "11.2%" },
  { id: "t3", name: "Gupta Roadcarriers", gstin: "07AAFCG9087M1Z9", phone: "+91 99•••• 4417", lang: "en", bills: 58, disputed: "2.1%" },
  { id: "t4", name: "Mahalaxmi Karwan Transport", gstin: "27AAHFM3340B1Z1", phone: "+91 90•••• 6172", lang: "hi", bills: 19, disputed: "8.0%" },
];

export const contracts = [
  { id: "RATE-PNQ-NSK-32FT", lane: "Pune (Chakan) → Nashik", vehicle: "32ft SXL", baseRate: 18400, freeHours: 24, detention: 3000, freeDrops: 1, extraDrop: 1500, validTo: "31 Mar 2027" },
  { id: "RATE-PNQ-MUM-20FT", lane: "Pune → Mumbai (Bhiwandi)", vehicle: "20ft", baseRate: 12600, freeHours: 12, detention: 2200, freeDrops: 1, extraDrop: 1200, validTo: "31 Mar 2027" },
  { id: "RATE-DEL-JPR-32FT", lane: "Delhi → Jaipur", vehicle: "32ft MXL", baseRate: 31500, freeHours: 24, detention: 3500, freeDrops: 2, extraDrop: 1800, validTo: "30 Sep 2027" },
  { id: "RATE-NSK-AMD-24FT", lane: "Nashik → Ahmedabad", vehicle: "24ft", baseRate: 28900, freeHours: 24, detention: 2800, freeDrops: 1, extraDrop: 1600, validTo: "30 Jun 2027" },
];

export type Engine = "sie" | "llm" | "code";

export interface TraceStepData {
  n: string;
  key: "ingest" | "classify" | "extract" | "match" | "rules" | "decide" | "reply" | "act";
  detail: string;
  engine: Engine;
  engineLabel: string;
  latency: string;
  pending?: boolean;
}

export const traceSteps: TraceStepData[] = [
  { n: "01", key: "ingest", detail: "4 files from WhatsApp +91 98•••• 1204", engine: "code", engineLabel: "code", latency: "40ms" },
  { n: "02", key: "classify", detail: "bill_pdf · lr_photo · pod_photo · voice_note", engine: "sie", engineLabel: "SIE classify", latency: "180ms" },
  { n: "03", key: "extract", detail: "OCR + speech-to-text (hi) → 5 charge lines, 14 typed fields", engine: "sie", engineLabel: "SIE OCR · ASR · extract", latency: "2.1s" },
  { n: "04", key: "match", detail: "\"Pune-Nsk 32ft\" → RATE-PNQ-NSK-32FT (0.91) · toll → 2 candidates (0.58)", engine: "sie", engineLabel: "SIE embed + rerank", latency: "320ms" },
  { n: "05", key: "rules", detail: "R-DET-01 free time · R-DUP-02 duplicate LR · R-DRP-01 extra drop", engine: "code", engineLabel: "deterministic", latency: "6ms" },
  { n: "06", key: "decide", detail: "Explanations for 5 lines; 1 question drafted", engine: "llm", engineLabel: "Claude", latency: "3.4s" },
  { n: "07", key: "reply", detail: "Hindi reply drafted → guard: pass", engine: "sie", engineLabel: "SIE translate · guard", latency: "410ms" },
  { n: "08", key: "act", detail: "Waiting for a person to approve ₹19,900", engine: "code", engineLabel: "human", latency: "pending", pending: true },
];

export interface ChatMessage {
  id: string;
  /** "out" = sent by the transporter (simulator user), "in" = agent reply */
  dir: "in" | "out";
  text: string;
  time: string;
  attachment?: string;
}

export const simulatorSeed: ChatMessage[] = [
  { id: "m1", dir: "out", text: "Bill SRR/2611/0457 attached 📄", time: "10:02", attachment: "SRR-0457.pdf" },
  { id: "m2", dir: "out", text: "🎤 Voice note · 0:12", time: "10:03" },
  {
    id: "m3",
    dir: "in",
    text: "नमस्ते, बिल 0457 की जाँच हो गई है।\n✅ फ्रेट ₹18,400 मंज़ूर\n⏸ डिटेंशन ₹6,000 रोका: गाड़ी 18 घंटे में खाली हुई (फ्री टाइम 24 घंटे)\n❓ वापसी टोल: कौन सा LR? 458821 या 458904?",
    time: "10:06",
  },
];

export const evidenceDoc = [
  "LORRY RECEIPT    No. 458821",
  "From: PUNE (Chakan)   To: NSK",
  "Vehicle: MH12 AB 1234   32FT SXL",
  "Consignor: Acme Auto Components",
  "Pkgs: 42    Wt: 7,450 kg",
  "Date: 26/11/2026",
];

export const voiceTranscript = {
  duration: "0:12",
  before: "भैया नासिक में ",
  highlight: "दो दिन रुके",
  after: " अनलोडिंग के लिए…",
};
