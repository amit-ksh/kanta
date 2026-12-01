# Freight Audit Agent: agent instructions

Freight-bill audit agent for Indian shippers (Infer-a-Thon, Track 1). Transporters send bills, LR/POD photos and voice notes (Hindi/English) over WhatsApp. Pipeline: INGEST -> CLASSIFY -> EXTRACT -> MATCH -> RULES -> DECIDE -> REPLY+GUARD -> APPROVE/ACT. See `docs/architecture.md`, `docs/whatsapp-setup.md`.

## Layout
- `apps/api`: FastAPI backend (Python package `app`, uv project). `app/pipeline`, `app/rules`, `app/llm`, `app/sie`, `app/channels`, `app/routers`, `app/schemas`, `alembic/`, `scripts/`, `tests/`.
- `apps/web`: Next.js frontend (owned separately).
- `design/`: `UI-RULES.md`, `theme.css`, `design-system.html`.
- `docs/`: architecture and setup notes.

## Commands
- DB: `docker compose up -d db`
- API (from `apps/api`): `uv sync`, `uv run alembic upgrade head`, `uv run python scripts/seed.py`, `uv run uvicorn app.main:app --reload --port 8000`, `uv run pytest`, `uv run ruff check .`
- SIE check: `uv run python scripts/sie_probe.py`
- Web (from `apps/web`): `pnpm install`, `pnpm dev`

## Hard rules
1. The LLM never computes money. The rules engine (`app/rules`, Decimal) produces every amount; the LLM only picks a verdict and explains.
2. Every outgoing message must pass the guard (SIE guard + policy checks) before sending.
3. Money-committing actions require human approval state (`APPROVED`); illegal status transitions raise.
4. UI must follow `design/UI-RULES.md` and `design/theme.css`.
5. Languages: Hindi and English only.
6. Use pnpm for JS, uv for Python.
7. The LLM is provider-agnostic via `LLMClient` (`provider:model` strings in env). No vendor SDK in pipeline code.
8. Never commit `.env` or secrets.
