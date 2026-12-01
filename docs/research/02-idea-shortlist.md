# Idea Shortlist (how we picked)

Crowding: 🟢 few teams · 🟡 some · 🔴 many. The official examples (WhatsApp order desk, health insurance claim, code migration, SRE incident agent) are 🔴 — most teams will build those.

## Track 1 candidates
| # | Industry | Idea | Crowding |
|---|---|---|---|
| 1 | Manufacturing | Job-work challan reconciler (GST 1-yr/3-yr return rule) | 🟢 |
| 2 | Manufacturing | Shop-floor defect → supplier debit note | 🟢 |
| **3** | **Logistics** | **Freight bill audit (detention, extra drops, rate contract)** ✅ **CHOSEN** | 🟢 |
| 4 | Healthcare | PM-JAY (Ayushman Bharat) pre-authorisation | 🟡 |
| 5 | Pharma | Expiry / returns claims for distributors | 🟢 |
| 6 | Agriculture | Mandi commission agent settlement | 🟢 |
| 7 | Agri-insurance | PMFBY crop-loss intimation (72 h) | 🟢 |
| 8 | Construction | Labour contractor bill verification | 🟢 |

## Track 2 candidates
| # | Area | Idea | Crowding |
|---|---|---|---|
| 9 | DevSecOps | CVE reachability triage → fix PR | 🟡 |
| 10 | DB | Migration safety reviewer | 🟢 |
| 11 | IaC | Terraform plan guard on LocalStack | 🟢 |
| 12 | Frontend | Accessibility fixer (axe + screenshots) | 🟢 |
| 13 | Health-tech | FHIR/HL7 interface error triage | 🟢 |
| 14 | K8s | Resource right-sizing | 🟡 |
| 15 | API | Breaking-change detector | 🟢 |
| 16 | CI | Flaky-test quarantine | 🟡 |

## Why freight bill audit
- Hard money story (CFO-visible savings), easy for judges to grasp.
- Naturally satisfies every Track 1 requirement: PDF bills, LR/POD photos, driver voice notes, Excel; Hindi/Punjabi/English.
- Messy matching is the core job (truck no. / lane / vehicle type → shipment + rate contract line).
- Rules are crisp (free time, contracted rate, duplicate LR, max drops).
- Fewer teams will pick it.
