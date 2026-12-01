# Infer-a-Thon — Hackathon Brief (Superlinked × GeekRoom)

Source: `Infer-a-Thon_ Problem Statements.pdf` (read 2026-11-30)

## Timeline
| Date | What |
|---|---|
| **Dec 3–5** | RSVP form opens → $20 Kiro IDE credits (fill it in!) |
| **Dec 7** | **Submission deadline** |
| After Dec 7 | Shortlisting |
| Dec 12 | Mentoring round (shortlisted) |
| Dec 20 | Final judging — 5 teams per track |

## Hard rules
- **Every project must use SIE** (Superlinked Inference Engine). No minimum number of models.
  - SIE Serverless: sign up at console.superlinked.com → $20 credits. $500 grant after round 1 (Usage page).
  - Or self-host: https://github.com/superlinked/sie (Apache 2.0). SDK: `pip install sie-sdk` / `@superlinked/sie-sdk`.
- Any frontier LLM allowed alongside.
- "A chatbot with a clever prompt won't get far."

## README must start with four lines
- **Workflow:** whose job is this, and how is it done today?
- **Input:** what comes in, and in what form?
- **Action:** what does your agent produce or change?
- **Proof:** how do you show it got it right?

## Track 1 — Agentic Businesses in India (our track)
Problem: take what comes in over WhatsApp, phone and paper, in mixed languages, and turn it into a finished transaction (or one ready for a person to approve) without retyping.

### Agent must
- Use SIE.
- Read **≥3 input formats** (text, voice, photo, PDF, bank/UPI export) and **≥2 languages**.
- Pull out **structured records** (typed fields: amounts, dates, codes).
- **Match messy names/references** to a catalogue/ledger/policy/customer list **with confidence**; say "no match" rather than guess.
- **Make the call** using rules + history, and **explain why**.
- **Reply in the other person's language**; a **guard model** checks every outgoing message; anything committing **money waits for human approval**.
- Produce **structured JSON** alongside messages.

### Demo must show
- 5 cases across 3 input formats and 2 languages
- 1 messy reference matched correctly
- 1 unclear case where the agent asks instead of guessing
- 1 case held back because of a rule
- Final output and messages

Also: **name the closest product anywhere in the world** and what our agent handles that it doesn't.

Mock APIs + synthetic data are fine; hooking up something real counts in our favour.

SIE capabilities listed: audio transcription, document→markdown, image understanding, structured extraction, embeddings + reranking, decide, classify, translation, guard. *Check model availability and language support before building.*

## Track 2 — Agentic Engineering (not chosen)
Real 50k+ LOC repo / running cluster / real history; tools; self-verification; safety (allow-list, human approval, block destructive, log); a measured number; 3 real cases; one unsafe action blocked.
