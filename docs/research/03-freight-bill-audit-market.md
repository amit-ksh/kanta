# Freight Bill Audit — Market Research

Researched 2026-11-30. ⚠️ = vendor-sourced claim, not independently verified.

## One-liner
Indian shippers pay hundreds of transporters every month. The base freight is usually right; the money leaks in the **add-on charges** (detention, extra drops, loading/unloading, wrong vehicle-type rate, duplicate LRs). The proof for those charges arrives as **WhatsApp photos of LR/POD, e-way bill PDFs and driver voice notes** — and someone checks it by hand, or doesn't check it at all.

## The workflow today
1. Transporter sends monthly bill (PDF/Excel) + LR/POD photos on WhatsApp.
2. Logistics exec / AP clerk opens the rate contract in Excel.
3. Hunts for the LR photo in a WhatsApp group; calls the plant to confirm gate-in/out time.
4. Approves or disputes each line by hand. Most add-ons get waved through due to volume.

## Typical leak points
- **Detention** — "truck waited 2 days at consignee, ₹3,000/day" (India detention ₹3k–8k/day ⚠️ RoaDo)
- **Multi-drop / loading-unloading / two-way toll / overload** charges
- **Rate errors** — old rate, wrong vehicle type (32 ft billed for a 20 ft truck), wrong lane
- **Duplicate bills** for the same LR
- **Shortage / damage** not deducted

## Market size
| Fact | Value | Source quality |
|---|---|---|
| India logistics cost | **₹24.01 lakh crore ≈ 7.97% of GDP (FY24)** | ✅ Govt — DPIIT/NCAER, Sept 2025 |
| India road freight market | ~$154B (2025) → $256B (2031) | Market research firm |
| Road share of freight | ~65–70% | Mixed |
| Trucks owned by small fleet operators | ~75% | Deloitte |
| Freight invoices with errors | ~5–6% | Industry study (SupplyChain247) |
| Rate leakage | 2–4% of freight spend; 7–15% incl. detention | ⚠️ Fretron |
| Recoverable via audit | 5–12% | ⚠️ RoaDo |

## Who uses it / who pays
| Segment | Freight spend | Pain | Willing to pay? |
|---|---|---|---|
| Enterprise (₹1,000 Cr+) | ₹50 Cr+/yr | High, but often have a TMS | Yes — but incumbents (Fretron/RoaDo/SAP) own it |
| **Mid-market manufacturers (₹100–1,000 Cr)** ⭐ | ₹5–50 Cr/yr | **Highest** — many transporters, no TMS, WhatsApp + Excel | **Most likely**, especially success-fee |
| 3PLs | Both payer and biller | Margin depends on it | Yes |
| MSMEs (<₹50 Cr) | <₹2 Cr/yr | Low in ₹; relationship-sensitive | Low |
| Transporters | — | They're the billers | No |

**User:** logistics manager / AP head at a mid-market manufacturer. **Buyer:** CFO.

### Unit economics example (assumptions — validate in interviews)
₹200 Cr revenue × ~5% freight = ₹10 Cr spend → 2% recoverable = **₹20 L/yr saved**. Pricing ₹3–5 L/yr is an easy CFO yes.

## Competition
| Product | What they do | Gap we fill |
|---|---|---|
| **Fretron** | TMS + freight billing/reconciliation. ~$500/user/mo listed; ₹3–8 L/yr mid-market ⚠️ | Needs structured TMS data; no WhatsApp photo/voice evidence |
| **RoaDo** | Enterprise freight audit; claims 650+ enterprises ⚠️ | Enterprise-focused, digital-data based |
| **SuperProcure** | Freight procurement + auto-approve invoices | Assumes transporter uses their portal |
| **FreightFox** | Freight payment & audit | Needs TMS data |
| Intelligent Audit, Cass (global) | US/EU freight audit | No Indian docs, languages or WhatsApp |

**Positioning:** *Others audit the bill against TMS data. We audit the evidence — LR photo, stamped POD, driver's voice note, straight from WhatsApp, in their language — against the rate contract, and hold anything that breaks a rule. No TMS required.*

## Monetization
- **Success fee:** 15–25% of recovered amount (easiest sale)
- **Per audited line:** ₹5–15
- **SaaS tiers:** ₹15k–50k/month by transporters or bill volume
- **Later:** early-payment financing for clean bills, lane-rate benchmarking across customers, Tally/SAP connectors

## Willingness to pay — honest verdict
**For:** incumbents prove companies pay to cut freight; savings are hard ₹ the CFO sees; success-fee removes risk.

**Against / risks:**
- **Relationships** — shippers avoid disputing trusted transporters → agent must be polite ("please clarify").
- **Event data** — detention can't be verified without gate-in/out times; if those are paper, we must read them too.
- **Long sales cycles** — 3–6 months in mid-market manufacturing.
- **Thin moat** — incumbents could add WhatsApp intake; our edge is multilingual unstructured evidence.
- **Leakage %s are vendor numbers** — no independent Indian benchmark.

**Hackathon:** strong. **Startup:** real but crowded at enterprise; mid-market + WhatsApp/voice wedge needs validating.

## Validation to-do (this week)
1. Day 1: confirm SIE supports Hindi + Punjabi ASR and OCR on blurry LR photos.
2. Talk to 3–5 logistics/AP people at mid-size manufacturers: bill volume/month, most-disputed add-ons, how proof arrives, "would you pay 20% of recovered?" — put one real quote in the README.
3. Get a sample rate contract + anonymised transporter bill format for realistic synthetic data.

## Sources
- DPIIT/PIB — logistics cost 7.97% of GDP: https://www.pib.gov.in/PressReleasePage.aspx?PRID=2168995
- NCAER Logistics Study Sept 2025: https://ncaer.org/wp-content/uploads/2025/09/NCAER_Logistic_Study_Report_Sept2025.pdf
- Deloitte road logistics: https://www2.deloitte.com/in/en/pages/consumer-business/articles/road-logistics-india/press-release.html
- Mordor Intelligence road freight: https://www.mordorintelligence.com/industry-reports/india-road-freight-transport-market
- SupplyChain247 freight bill audit: https://www.supplychain247.com/article/what_is_a_freight_bill_audit_and_why_do_you_need_one/smc3
- Fretron cost leakage: https://www.fretron.com/initiatives/reduce-freight-costs/
- Fretron freight billing: https://www.fretron.com/solutions/freight-billing/
- Fretron billing software list: https://www.fretron.com/blog/best-freight-billing-software-india-2026/
- Fretron pricing (Capterra): https://www.capterra.in/software/206132/fretron
- Fretron (Software Advice): https://www.softwareadvice.com/scm/fretron-profile/
- RoaDo audit guide: https://www.roado.tech/blog/freight-bill-audit-and-reconciliation-the-enterprise-guide-to-recovering-5-12-of-transport-spend/
- RoaDo India: https://roado.tech/in
- RoaDo detention: https://www.roado.tech/blog/detention-and-demurrage-charges-explained-causes-costs-and-prevention-strategies/
- SuperProcure: https://www.superprocure.com/e-invoicing/
- FreightFox: https://freightfox.ai/blog/freight-payment-how-it-works-key-benefits-and-optimization-strategies
- Beacon overcharges: https://beacon.com/resources/how-to-check-freight-invoice-overcharges
- FleetX settlement: https://blog.fleetx.io/automating-freight-settlement-for-transporters/
- Clickpost tech in logistics: https://www.clickpost.ai/blog/tech-inclusion-in-indian-logistics-build
- Deccan Herald MSME logistics: https://www.deccanherald.com/connect/the-msme-logistics-cost-penalty-4105568
- SIE repo: https://github.com/superlinked/sie · SDK docs: https://superlinked.com/docs/reference/sdk
