# Architecture

Solo build (with Claude + Codex), 7 days. Languages: **Hindi + English** (Hinglish). Channels: **WhatsApp Cloud API + in-app simulator**.

## 1. Big picture

```
                ┌──────────────────────── WhatsApp Cloud API ───────────────────────┐
 Transporter ──►│ webhook (messages, media)              send (text/template/media) │◄── replies
 Driver      ──►└───────────────┬──────────────────────────────────▲────────────────┘
                                │                                  │
 Simulator (web) ───────────────┤  same ingest endpoint            │  same send interface
                                ▼                                  │
 ┌──────────────────────────── FastAPI backend (Python) ────────────────────────────┐
 │  /webhooks/whatsapp  /api/*  /api/runs/{id}/events (SSE)                          │
 │                                                                                   │
 │  Pipeline runner (step-by-step, each step persisted)                              │
 │   01 INGEST → 02 CLASSIFY → 03 EXTRACT → 04 MATCH → 05 RULES → 06 DECIDE          │
 │   → 07 REPLY+GUARD → 08 APPROVE/ACT                                               │
 │         │            │            │          │          │          │              │
 │      SIE SDK      SIE SDK      SIE SDK    pure Python   LLMClient  SIE SDK        │
 └──────────┬────────────────────────────────────┬───────────────────────────────────┘
            ▼                                    ▼
   Postgres + pgvector                  File storage (local → R2/S3)
   (contracts, shipments, bills,        (PDFs, photos, voice notes)
    lines, matches, decisions,
    messages, approvals, audit log)
            ▲
            │ REST + SSE (typed client generated from OpenAPI)
 ┌──────────┴──────────── Next.js 15 frontend ─────────────┐
 │ Console (AP clerk) · Approvals (CFO) · Agent trace (judges) │
 │ Transporter page (mobile, no login) · WhatsApp simulator    │
 └─────────────────────────────────────────────────────────────┘
```

## 2. Who does what: SIE vs LLM vs plain code

**Principle:** use the **smallest model that does the job reliably**, and **never let an LLM do money math**.
- **SIE** = the fast, cheap specialists for perception and matching (reading, extracting, classifying, embedding, reranking, translating, guarding). Called many times per bill.
- **LLM (provider-agnostic)** = the reasoner, called once or twice per bill for judgement and explanation.
- **Plain Python** = rules and arithmetic. Deterministic, unit-tested, explainable.

| Step | What happens | Engine | Why this engine |
|---|---|---|---|
| 01 Ingest | Download media from WhatsApp, hash it (catches duplicate files), store it, create `Bill` + `Evidence` rows | Code | No intelligence needed |
| 02 Classify | Each file → `bill_pdf / bill_excel / lr_photo / pod_photo / eway_bill / voice_note / chat_text`; chat text → intent (`new_bill / answer_to_question / dispute_reply / other`) | **SIE classify** | Small labelled task; a frontier LLM is overkill and slow |
| 03a Read | PDF → markdown; photo → OCR text + boxes; voice → transcript with timestamps (Hindi) | **SIE doc→markdown, OCR / image understanding, speech-to-text** | Specialist models are better and cheaper at perception; timestamps and boxes give us the "evidence-first" UI |
| 03b Extract | Text → typed records (`ChargeLine`, `LR`, `POD`) using our Pydantic JSON schema | **SIE structured extraction** (fallback: LLMClient) | Schema-constrained extraction is what SIE is built for; LLM only if a field fails validation |
| 04 Match | "Pune-Nsk 32ft", "MH12AB1234" → `Shipment` + `RateLine` | **SIE embeddings → pgvector top-k → SIE rerank** + exact keys (LR no., truck no.) | Hybrid: exact keys first, semantic match for messy text. Reranker scores give **calibrated confidence**; bands ≥0.85 / 0.60–0.85 / <0.60 |
| 05 Rules | Contract rate, free time vs POD timestamps, duplicate LR, extra-drop allowance, vehicle-type mismatch, weight cap | **Pure Python** | Money must be exact and auditable. Every rule has an id (`R-DET-01`) shown in the UI |
| 06 Decide & explain | Turn rule results into verdicts per line; write the reason; decide whether to **ask** when evidence conflicts or match is mid-confidence; draft the question | **LLM via `LLMClient`** (model picked by eval, see below) | Needs judgement across documents and good writing. Gets the rule outputs as facts, cannot change amounts, only verdict + explanation within allowed options |
| 07a Reply | Compose the transporter message (English), translate to Hindi when the sender wrote in Hindi | **LLM drafts → SIE translate** (or the LLM writes Hindi directly; SIE detects language) | Language detection + translation are cheap specialist calls |
| 07b Guard | Every outgoing message checked: no accusations/abuse, no amount commitment without approval, no PII leak, matches verdicts | **SIE guard** + our own policy checks in code | Required by the rules; a cheap gate on every message |
| 08 Approve/Act | Human approves the payable → status `APPROVED`, payable JSON exported, WhatsApp message sent, audit event | Code + human | Anything committing money waits for a person |

### LLM is provider-agnostic: chosen by measurement, not upfront
Steps 06 (Decide & explain) and 07a (Reply) go through a thin `LLMClient` interface, **not** a specific vendor SDK. Each step reads its model from config (`LLM_DECIDE_MODEL`, `LLM_REPLY_MODEL`, `LLM_FALLBACK_MODEL`), e.g. `openai_compat:qwen/qwen3-…` or `anthropic:claude-haiku-5-5`.

Adapters:
- **`openai_compat`**: any OpenAI-compatible endpoint (OpenRouter → hundreds of models incl. Gemini, Llama, Qwen, DeepSeek, Claude; Groq; Together; local **Ollama**). This one adapter covers most options.
- **`anthropic`**: native Claude SDK (better structured output and tool use for Claude models).
- **`sie`**: SIE's own **decide** capability (listed in the hackathon brief). If it's good enough for verdict selection, it's the cheapest option and adds SIE usage.

Required from every adapter: JSON-schema-constrained output (validated by Pydantic, retried once on failure), token and latency accounting written to `run_step`.

**How we pick:** the eval script runs the labelled bill set through each candidate and reports **verdict accuracy, ask-vs-guess correctness, Hindi reply quality (guard pass rate + spot check), cost per bill and p50 latency**. We pick the cheapest model that meets the bar. The table goes in the README as part of "Proof". Candidates to test: SIE decide, a small open model (Qwen/Llama via OpenRouter or Groq), Gemini Flash-class, Claude Haiku 5.5, and one frontier model as the ceiling.

The same interface is the fallback for any SIE step that turns out weak in Hindi (e.g. classify or extract).

## 3. Key architecture choices (and why)

1. **Python + FastAPI.** SIE's primary SDK is Python (`sie-sdk`), and Pydantic gives one schema for API, extraction and validation. Solo dev → one backend language.
2. **Our own step runner, not LangGraph/CrewAI.** The pipeline is mostly fixed with one judgement step. A ~150-line runner gives: each step's input/output persisted (that's the agent trace), resume from a failed step, easy unit tests. No framework magic to debug at 2 a.m.
3. **Deterministic rules engine separate from the LLM.** Judges asked for "make the call using rules and explain why". Rules compute; the LLM explains. Unit tests prove the money is right.
4. **Hybrid matching (exact + semantic + rerank).** LR and truck numbers are exact keys when OCR reads them; messy route/vehicle text needs embeddings; rerank gives a confidence score we can threshold. "No match" is a real outcome.
5. **Postgres + pgvector, one database.** Relational data and vectors together; no extra vector DB to run. Docker locally, Neon when deployed.
6. **Evidence with coordinates.** Every extracted field stores `{evidence_id, page, bbox | t_start,t_end}`. Costs a little extra plumbing; it's what makes the UI convincing.
7. **SSE for live progress.** One-way server→client is all we need; simpler than websockets and works through Vercel/Railway.
8. **Channel adapter interface.** `WhatsAppCloudChannel` and `SimulatorChannel` implement the same `receive / send` interface, so the demo works even if Meta has a bad day.
9. **Approval as a state machine.** `DRAFT → AUDITED → PENDING_APPROVAL → APPROVED → PAID_EXPORTED` (+ `WAITING_ON_TRANSPORTER`). Illegal transitions raise errors. Nothing sends money-related messages outside `APPROVED`.
10. **Evaluation built in.** A labelled set (~50 synthetic bills with ground truth) and a script that reports extraction F1, match accuracy and verdict accuracy, **with and without SIE rerank**. That's our "Proof" line.

## 4. Data model (core tables)

| Table | Key fields |
|---|---|
| `transporter` | id, name, gstin, phone, preferred_lang |
| `rate_contract` / `rate_line` | lane_from, lane_to, vehicle_type, base_rate, free_hours, detention_per_day, free_drops, extra_drop_rate, valid_from/to, embedding |
| `shipment` | lr_no, truck_no, lane, vehicle_type, dispatched_at, gate_in_at, unloaded_at, weight_kg |
| `bill` / `bill_line` | bill_no, transporter_id, status · charge_type, billed_amount, payable_amount, verdict, confidence, rule_ids[], explanation |
| `evidence` | bill_id, kind, file_uri, sha256, text, transcript_segments, lang |
| `extracted_field` | evidence_id, name, value, page, bbox, t_start, t_end |
| `match` | bill_line_id, candidates jsonb, chosen_id, score, band |
| `message` | direction, channel, lang, body, guard_result, wa_message_id |
| `approval` | bill_id, approver, amount, decided_at |
| `run_step` | run_id, step, engine, model, input jsonb, output jsonb, latency_ms, status |

## 5. Stack summary
**Backend:** Python 3.12 · uv · FastAPI · Pydantic v2 · SQLAlchemy 2 + Alembic · Postgres 16 + pgvector · `sie-sdk` · `LLMClient` (openai-compatible + anthropic + SIE decide adapters) · httpx · pytest.
**Frontend:** Next.js 15 (App Router) · TypeScript · pnpm · Tailwind v4 · shadcn/ui (restyled through `design/theme.css`) · TanStack Query + Table · openapi-typescript · react-pdf · wavesurfer.js · Recharts · Framer Motion · next-intl (en, hi).
**Infra:** Docker Compose (Postgres) locally · cloudflared tunnel for the webhook · Vercel (web) + Railway/Fly (API) + Neon (DB).

## 6. Day-1 risks to check first
1. SIE: which models support **Hindi speech-to-text**, OCR on blurry phone photos, structured extraction, guard, translate. Swap to the LLMClient fallback where weak.
2. WhatsApp Cloud API: test number working, webhook receiving media.
3. LLM candidates: get API keys for OpenRouter (covers most models) and optionally Anthropic; run the eval to pick per-step models.
