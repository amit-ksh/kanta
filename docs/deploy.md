# Deploy: Neon (DB) + Render (API) + Cloudflare Workers (web)

All three have free tiers. Never commit real values; secrets live in each dashboard.

## 1. Neon: database
1. Create a project (Postgres 16/17). pgvector is supported; migrations run `CREATE EXTENSION IF NOT EXISTS vector`.
2. Copy the connection string, e.g. `postgresql://user:pass@ep-xxx.region.aws.neon.tech/neondb?sslmode=require`.
   The API normalises `postgres://` and `postgresql://` to `postgresql+psycopg://` by itself.
   The direct or the `-pooler` host both work (prepared statements are off).
3. Free tier suspends compute when idle. The API retries migrations on start and `ingest.recover` retries, so a cold wake is fine.

## 2. Seed Neon with live SIE (run from your PC)
Files are stored in Postgres (`STORAGE_BACKEND=db`) so they land in Neon. `DATABASE_URL` in the
environment overrides the root `.env`; do not edit `.env`.

```bash
cd apps/api
uv run alembic upgrade head      # with the same two env vars (see below)
DATABASE_URL='<neon url>' STORAGE_BACKEND=db SIE_API_KEY='<key>' \
  uv run python scripts/demo_reset.py --online-demos --yes
```
PowerShell: `$env:DATABASE_URL='<neon url>'; $env:STORAGE_BACKEND='db'; $env:SIE_API_KEY='<key>'`, then the same commands.
- Run `alembic upgrade head` first with the same env (or let the first Render deploy migrate, then seed).
- `demo_reset` prints the database host and the storage backend, then wipes bills, evidence, messages, runs, approvals, stored files and master data before re-seeding. For a non-local host it refuses without `--yes`, and refuses if `STORAGE_BACKEND` is not `db` (the files would stay on your PC). It never deletes local upload folders for a remote DB.
- `--online-demos` uses live SIE for the 5 demo cases (costs credits); `--online` for all; no flag = offline stand-ins. `--live CASE_ID` skips a case so you can send it live.
- Note the public URLs it prints use `PUBLIC_WEB_URL`; set that to the workers.dev URL (step 5) before seeding if you want correct links, or re-seed after.

## 3. Render: API
1. Dashboard: New > Blueprint > pick the GitHub repo. It reads `render.yaml` (service `kanta-api`, Docker, free plan, health check `/health`).
2. Set the `sync: false` env vars (Render prompts for them):

| Var | Value |
|---|---|
| `DATABASE_URL` | Neon connection string |
| `SIE_API_KEY` (and `SIE_BASE_URL` if used) | from SIE |
| `PUBLIC_LINK_SECRET` | long random string (signs transporter links; changing it breaks old links) |
| `PUBLIC_WEB_URL` | workers.dev URL (step 5; placeholder first) |
| `CORS_ORIGINS` | optional comma list of extra origins |
| `WA_PHONE_NUMBER_ID`, `WA_BUSINESS_ACCOUNT_ID`, `WA_ACCESS_TOKEN`, `WA_APP_SECRET`, `WA_VERIFY_TOKEN` | Meta WhatsApp (optional) |
| `WA_PROVIDER` | `meta` or `twilio` (optional) |
| `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_FROM`, `TWILIO_WEBHOOK_URL` | Twilio (optional) |

   Fixed by the blueprint: `STORAGE_BACKEND=db`. Other optional vars (LLM_*, COMPANY_NAME, INBOUND_QUIET_SECONDS ...) can be added in the dashboard.
3. The container runs `alembic upgrade head` (retrying while Neon wakes) and then one uvicorn worker. One worker is required: the inbound quiet-period timers and background audit runs live in the process. Do not raise the worker count.
4. Free Render sleeps after about 15 minutes without traffic; the first request takes ~50 s. A webhook retried by Meta/Twilio is de-duplicated by message id. Messages stored but not yet audited when the instance stopped are re-queued at startup (`ingest.recover`).

Local image check (build context is the repo root):
`docker build -f apps/api/Dockerfile -t kanta-api . && docker run --rm -p 8097:8000 -e DATABASE_URL=... -e STORAGE_BACKEND=db kanta-api`

## 4. Cloudflare Workers: web
`NEXT_PUBLIC_API_URL` is inlined at build time: set it when you build, and rebuild if the API URL changes.
```bash
cd apps/web
pnpm install
pnpm wrangler login
NEXT_PUBLIC_API_URL=https://<render-api>.onrender.com pnpm cf:deploy
```
- `cf:build` builds only, `cf:preview` builds and runs locally with wrangler, `cf:deploy` builds and deploys (worker `kanta-web`).
- PowerShell: `$env:NEXT_PUBLIC_API_URL='https://...'; pnpm cf:deploy`.
- `pnpm install` may ask to approve build scripts; `esbuild` and `workerd` are allowed in `pnpm-workspace.yaml`.
- Config: `open-next.config.ts` (defaults, no R2 cache), `wrangler.jsonc` (`nodejs_compat`, assets binding, images binding). `.open-next/` and `.wrangler/` are git-ignored.
- These builds write `apps/web/.next`; do not run them while something else is serving that folder.
- Deploy prints `https://kanta-web.<account>.workers.dev`.

## 5. Point Render at the web app
Set `PUBLIC_WEB_URL` (and `CORS_ORIGINS` for any extra origin, such as a custom domain) on Render to the workers.dev URL, then redeploy. CORS allows `PUBLIC_WEB_URL`, `http://localhost:3000` and `CORS_ORIGINS`.

## 6. Smoke tests
- `curl https://<render-api>/health` returns `{"status":"ok"}` (first call may take ~50 s).
- Open the workers.dev URL: inbox shows the seeded bills; open a bill and its documents (PDF/photo/audio load from `/api/files/<id>`).
- Open a transporter public link (`/t/<token>`) and upload a small text file; the bill re-audits after the quiet period.
- Check the browser console for CORS errors.

## 7. Optional: WhatsApp / Twilio
- Meta: webhook `https://<render-api>/webhooks/whatsapp`, verify token = `WA_VERIFY_TOKEN`.
- Twilio sandbox: webhook `https://<render-api>/webhooks/twilio`; set `TWILIO_WEBHOOK_URL` to that exact URL (signature validation).
- See `docs/whatsapp-setup.md`.

## Existing databases
Migration `0006` adds the `stored_file` table. A DB already on `0005` (e.g. the local dev DB) only needs `uv run alembic upgrade head` if you want to try `STORAGE_BACKEND=db` there. Rows with disk paths keep working under either backend.
