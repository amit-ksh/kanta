# Task E2: Login wall (no signup), protecting both the console and the API

**Agent:** Claude Sonnet.
- **You own:** `apps/api/**`, `apps/web/**`, `render.yaml`, `docs/deploy.md`, `README.md` (auth section only).
- **Git:** no `git add` or commit, no deploys.
- **`.env`:** never print or edit the root `.env`.
- **Package managers:** pnpm and uv only.
- **Ports:** 8097 (API) and 3097 (web) only. Never 8000–8060, 3000, 3090 or 8095/3095.
- **Databases:** the root `.env` has two of them:
  - The **last** `DATABASE_URL` line was changed to the production Neon DB, and `NEON_DATABASE_URL` also exists.
  - For every command that touches a DB, set `DATABASE_URL` explicitly to sqlite or a scratch Postgres DB (`kanta_authtest` in the local container, dropped at the end).
  - Never touch Neon or the dev DB.

CLAUDE.md rules stay binding. UI follows `design/UI-RULES.md` + `design/theme.css` (industrial look, radius 0, Barlow Condensed, JetBrains Mono for numbers). Bilingual EN/HI via next-intl.

## Requirements
- **No signup, ever.** Accounts come only from configuration set by the operator.
- **Public, no login:**
  - landing `/`
  - transporter pages `/t/*`
  - `GET /health`
  - `GET /api/meta/*` (the landing page uses it)
  - `/api/public/bills/*` (already secured by signed tokens)
  - `/webhooks/*` (Meta/Twilio, already signature-checked)
  - `POST /api/auth/login`
- **Everything else needs a logged-in user:** every other `/api/*` route (read and write), and the console pages (dashboard, inbox, audits, approvals, transporters, contracts, trace, simulator, exports).

## API
- **Accounts:** env `AUTH_USERS`, a `;`-separated list of `username:password_hash:Display Name`.
  - Hash with the stdlib only, e.g. `hashlib.scrypt` with a random salt, encoded as `scrypt$N$r$p$salt_b64$hash_b64`. No new dependency unless it's clearly better.
  - Add `apps/api/scripts/make_user.py`: it prompts for a password with getpass, or reads `--password-stdin`, and prints one `AUTH_USERS` entry. Document it.
- **Sessions:** `POST /api/auth/login {username,password}` returns `{token, user:{username, display_name}, expires_at}`.
  - The token is an HMAC-SHA256-signed payload: username, expiry (default 12 h, `AUTH_SESSION_HOURS`) and a token version.
  - The key is env `AUTH_SECRET`. If it's empty and `AUTH_USERS` is set, refuse to start.
  - Also add `GET /api/auth/me` and `POST /api/auth/logout` (stateless; the client drops the token).
- **Dependency:** a FastAPI dependency (router-level or global with an allow-list) requires `Authorization: Bearer <token>` and returns 401 otherwise.
  - Use constant-time compares.
  - Brute-force guard: an in-memory per-IP and per-username limit on login (e.g. 10 per 10 min), returning 429.
  - Generic error text: "Invalid username or password".
- **Local dev:** if `AUTH_USERS` is empty, auth is disabled with a loud startup warning, so local dev and tests keep working. Production (Render) sets it.
- **Approvals use the logged-in user:**
  - Approve, release and line-override actions record `approved_by` / `released_by` from the session's display name, not from a free-text field. Keep the request field optional for backward compatibility, but ignore it when a session exists.
  - The web UI must stop asking for a name where the session supplies it.
- **Tests:**
  - login OK and bad password
  - 401 without a token, and an expired or tampered token
  - the public allow-list stays reachable
  - the rate limit
  - approval records the session user
  - auth disabled when `AUTH_USERS` is empty
  - The existing 169 tests must stay green. Adjust fixtures so they run with auth disabled, or with a test user.

## Web
- **The API sits behind a same-origin proxy, so the browser never holds the token in JS-readable storage.**
  - Add a Next route handler `/backend/[...path]` that forwards to the real API (server-side env `API_URL`, falling back to `NEXT_PUBLIC_API_URL`).
  - It attaches `Authorization: Bearer <token>` from an **HttpOnly, Secure, SameSite=Lax** cookie (`kanta_session`).
  - It passes through method, query, body (including multipart uploads and binary/audio downloads with Range), status and headers.
  - It must work on Cloudflare Workers via OpenNext; avoid Node-only APIs.
- **All browser API calls go through `/backend`**, including the openapi client base URL, file and audio links, and the simulator uploads. Server components fetch the API directly with the cookie's token.
- **Login page `/login`:**
  - Kanta logo, username, password, a submit button, the error message, EN/हिंदी.
  - **No signup link.**
  - Use a route handler `POST /auth/login` that calls the API, sets the cookie and redirects to `?next=` or `/dashboard`. Logout clears the cookie.
- **Route protection** (Next 16 middleware/proxy file, whichever this version uses; read `node_modules/next/dist/docs`):
  - Console routes without a cookie redirect to `/login?next=…`.
  - A 401 from the API clears the cookie and redirects to login.
- **Sidebar:** show the logged-in display name and a "Log out" button.
- **Landing page:** "Open console" goes to `/login` when logged out.
- **Checks:**
  - `pnpm lint` passes.
  - `pnpm build` passes. You may run it: nothing else is serving `apps/web/.next` now.
  - A local run with the API on 8097 (`AUTH_USERS` set to a test user you generate, `AUTH_SECRET` random, the DB a scratch DB seeded only if you need it) and the web on 3097 (`API_URL=http://127.0.0.1:8097`).
  - Playwright screenshots in `apps/web/.agent-logs/screens/e2-*.png`:
    - the login page EN and HI
    - a wrong-password error
    - the dashboard after login, with the name in the sidebar
    - a redirect when opening `/dashboard` logged out
    - the transporter page `/t/...` still public
  - Read them and fix what looks off. Stop your servers.

## Deploy config and docs
- `render.yaml`: add `AUTH_SECRET` (`generateValue: true` is fine here) and `AUTH_USERS` (`sync: false`).
- Web build env: document that `API_URL` must be set for the Worker (in `wrangler.jsonc` `vars`, or at build time). Set `vars.API_URL` to `https://kanta-api.onrender.com` in `wrangler.jsonc`; it's not a secret.
- `docs/deploy.md`: how to create judge accounts with `make_user.py`, set `AUTH_USERS` on Render, and redeploy.

## Final report
- What changed (API and web), with files.
- Env vars.
- Test counts.
- The screenshot list.
- Exact steps for the supervisor to redeploy, both Render and Cloudflare.
- Anything left open.
