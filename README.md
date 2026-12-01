# Freight Audit Agent

> Infer-a-Thon (Superlinked × GeekRoom) — Track 1: Agentic Businesses in India

- **Workflow:** A logistics exec / accounts-payable clerk at a mid-market Indian manufacturer checks every transporter bill by hand against the rate contract, hunting for LR/POD photos in WhatsApp groups and calling plants for gate times.
- **Input:** Transporter bills (PDF/Excel), LR & POD photos, e-way bill PDFs, and driver voice notes in Hindi/English (Hinglish) — over WhatsApp.
- **Action:** Extracts every charge line, matches it to the shipment and rate-contract clause, approves / reduces / disputes / holds each line with a reason, replies to the transporter in their language, and queues the payable amount for human approval.
- **Proof:** Line-level structured JSON + audit log, before/after payable, and measured extraction & match accuracy on a labelled bill set (with vs without SIE reranking).

## Docs
- [Hackathon brief](docs/research/01-hackathon-brief.md)
- [Idea shortlist](docs/research/02-idea-shortlist.md)
- [Market research](docs/research/03-freight-bill-audit-market.md)
- [Demo script notes](docs/research/04-demo-script-notes.md)
- [Architecture](docs/architecture.md)
- [WhatsApp Cloud API setup](docs/whatsapp-setup.md)
- [Design system (open in browser)](design/design-system.html) · [UI rules](design/UI-RULES.md) · [Tokens](design/theme.css)
