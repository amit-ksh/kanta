# Task E1: Deploy prep: API on Render, web on Cloudflare Workers, DB on Neon

**Agent:** Claude Sonnet.
- **You own:** `apps/api/**`, `apps/web/` config files only (see below), `render.yaml`, `docs/deploy.md`.
- **Git:** no `git add` or commit, no deploys, no pushes.
- **`.env`:** never print or edit the root `.env`.
- **Package managers:** pnpm and uv only.
- **Ports:** never 8000–8060, 3000, 3090, 8095 or 3095. Use 8097 if you need a server.

**Another agent is recording a video from `apps/web/.next`, served on 3095 with its own API on 8095.**
- Do NOT run `pnpm build`, `next build`, `opennextjs-cloudflare build` or anything else that writes `apps/web/.next`.
- Do not restart those servers.
- Write the web config files only; the supervisor runs the web build later.

**Data:**
- Never touch the dev DB (`freight-audit-agent-db-1`, its default database): no migrations, no writes.
- For tests against a real Postgres, create and use a scratch database `kanta_deploytest` in the same container, and drop it at the end. The pytest setup in `tests/conftest.py` may already handle this; check it.

CLAUDE.md rules stay binding: the LLM never computes money; every outgoing message passes the guard; money actions need approval.

## 1. Store files in Postgres (needed: Render's free disk is wiped on every sleep/restart)
- **Find every file write and read:**
  - `settings.upload_dir`, `Path(...)`, and evidence `path`/`content_ref`
  - ingest of simulator, WhatsApp and Twilio media
  - public transporter uploads
  - the file and audio download endpoints used by the console
  - OCR / transcription inputs
  - `demo_reset.py` and the loaders
- **Add a small storage layer** (`app/storage.py`): `put(bytes, mime, name) -> key`, `get(key) -> (bytes, mime)`, plus `url`/`stream` helpers as needed.
  - Backends: `STORAGE_BACKEND=disk` (default, today's behaviour) and `db`.
  - `db` uses a new table, e.g. `stored_file(id, mime, name, size, sha256, data bytea, created_at)`, via Alembic migration **0006**.
  - Existing rows with disk paths keep working under `disk`.
- **Route every read and write through it.** Under `db` nothing may depend on local files except `/tmp` scratch.
- **Tests:** round trip for both backends; an evidence upload plus a download endpoint under `db`; the public-page upload under `db`.

## 2. API container and Render
- **`apps/api/Dockerfile`:**
  - `python:3.13-slim` with uv; install from the lockfile; non-root user.
  - Copy what the app and the demo loader need at runtime: `app/`, `alembic/`, `scripts/`, and any data files the app reads at runtime, e.g. `data/synthetic/master.json`, contracts and rule files. Check them. The build context may need to be the repo root.
  - `CMD`: `alembic upgrade head`, then `uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}`.
  - Add a `.dockerignore`.
- **`config.py`:**
  - Accept Neon's `postgres://` / `postgresql://` URL with `?sslmode=require`, and normalise it to `postgresql+psycopg://`.
  - Use `pool_pre_ping=True`, and keep pool sizes small: Neon's free tier has a connection limit and pauses compute.
  - Make sure `CREATE EXTENSION vector` runs in the migrations. Neon supports pgvector.
- **CORS:** allow `PUBLIC_WEB_URL` plus an optional comma list `CORS_ORIGINS`.
- **Root `render.yaml` (Blueprint):**
  - One free web service `kanta-api`, `runtime: docker`, health check `/health`, `STORAGE_BACKEND=db`.
  - Mark secrets `sync: false`: DATABASE_URL, SIE_API_KEY, PUBLIC_LINK_SECRET, the WA_* / TWILIO_* values, PUBLIC_WEB_URL and CORS_ORIGINS.
  - Do NOT put any real values in it.
- **Long runs on Render:** the inbound debounce and the background pipeline must still work inside one long-running uvicorn process. Confirm there's no assumption that breaks with one worker.
- **Cold starts:** a request after a sleep must not fail. Check the startup recovery of unprocessed inbound events (`ingest.recover`).

## 3. Web on Cloudflare Workers (config only, no build)
- Add `@opennextjs/cloudflare` and `wrangler` as devDependencies (`pnpm add -D`; installing is fine). Check that the version supports **Next.js 16**; read `apps/web/AGENTS.md` and `node_modules/next/dist/docs` where relevant. If it's not compatible, stop and report the exact incompatibility and the alternatives.
- Add:
  - `open-next.config.ts`
  - `wrangler.jsonc`: name `kanta-web`, `nodejs_compat`, assets binding as OpenNext's docs say
  - package scripts `cf:build`, `cf:preview` and `cf:deploy`
- `NEXT_PUBLIC_API_URL` is baked in at build time; document that.
- Make sure `.open-next/` and `.wrangler/` are git-ignored.

## 4. Seeding Neon with live SIE (document, don't run)
- Document in `docs/deploy.md` the exact command to run `demo_reset.py --online-demos --yes` (or the right flags) **from the developer PC** against the Neon URL with `STORAGE_BACKEND=db`, so the files land in Neon. Check how `demo_reset` picks its DB URL; it must be overridable by env without editing `.env`, e.g. `DATABASE_URL=... uv run python scripts/demo_reset.py ...`.
- It must refuse or warn clearly if pointed at an unexpected DB, as it does today.

## 5. `docs/deploy.md`
Step by step:
1. Neon: create a project and copy the connection string.
2. Seed it.
3. Render: New → Blueprint from the GitHub repo; set the secret env vars.
4. Cloudflare: `pnpm wrangler login`, then build and deploy with `NEXT_PUBLIC_API_URL=https://<render-api>`.
5. Set `PUBLIC_WEB_URL` / `CORS_ORIGINS` on Render to the workers.dev URL.
6. Smoke tests.
7. Optional: WhatsApp/Twilio webhook URLs on the Render domain.

## Checks
- `cd apps/api && uv run ruff check . && uv run pytest -q` passes. Existing count 163 plus new tests.
- `docker build` of the API image succeeds. Run it once against `kanta_deploytest` on a port you choose (e.g. 8097 mapped), with `STORAGE_BACKEND=db`: migrations apply and `/health` is OK. Then stop and remove the container and drop the scratch DB.
- `cd apps/web && pnpm lint` passes (lint only; no build).

## Final report
- What changed, by section, with files.
- Migration 0006.
- New env vars, and the exact Render env list.
- Test counts.
- The Docker build/run result.
- Anything the supervisor must do: the web build, seeding, migrating the dev DB to 0006 if wanted.
