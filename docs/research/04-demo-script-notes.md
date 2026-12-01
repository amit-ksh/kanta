# Demo Video — Talking Points & Cases

## Hook (15 s)
"India spends ₹24 lakh crore a year on logistics — about 8% of GDP (DPIIT, 2025). Around 5–6% of freight invoices carry errors, and the proof for every extra charge lives in WhatsApp photos and voice notes that nobody has time to check."

## Problem (30 s)
Show a real-looking WhatsApp group: bill PDF, blurry LR photo, a Hindi voice note claiming detention. The clerk with Excel open.

## The five demo cases (map to hackathon requirements)
| # | Case | Formats / language | Requirement shown |
|---|---|---|---|
| 1 | Blurry LR photo "Pune-Nsk 32ft" → matched to Pune→Nashik 32 ft rate line (conf 0.91) | Photo, English | Messy reference matched |
| 2 | Driver voice note claims 2-day detention; POD timestamp shows 18 h unload (< 24 h free time) → ₹6,000 held | Voice (Hindi) + photo | Held because of a rule |
| 3 | Truck no. matches two trips that week → agent asks transporter which LR | Text (Hinglish) | Asks instead of guessing |
| 4 | Same LR billed twice across PDF + Excel → duplicate flagged | PDF + Excel | Rule / history |
| 5 | Clean bill, POD attached → approved, Hindi confirmation, payment queued for human approval | PDF, Hindi | Final output + messages, human approval |

## Proof
- Before/after payable amount, structured JSON per line, audit log.
- Measured: extraction/match accuracy on a labelled set of ~50 bills, with vs without SIE reranking.

## Closest products
Fretron, RoaDo, SuperProcure, FreightFox (India); Intelligent Audit, Cass (global). None audit unstructured multilingual WhatsApp evidence.

## Close
Market (mid-market manufacturers, ₹5–50 Cr freight spend), success-fee pricing, next steps.
