# Task C2: Frontend follow-up

**Agent:** Codex (gpt-6.2-sol). **You own only `apps/web/**`.** Task A4 is changing the backend at the same time to implement the API spec in `docs/tasks/TASK-A4-backend-fixes.md` → "API additions (exact)". Code against that spec. Use pnpm only. No `git add`/`commit`.

Read: `design/UI-RULES.md` (binding), `docs/tasks/TASK-A4-backend-fixes.md`, `docs/tasks/TASK-C-frontend-wiring.md`, current `apps/web/src/**`.

## Supervisor findings from your Task C screenshots
- Simulator showed the transporter's message **below** the agent's replies (same-second timestamps). Sort by `seq`.
- The `HUMAN` override tag was browser-local; use `overrides` from the API.
- Rule-id chips crowded the line (A3 now sends only the deciding rule ids; show at most 2 chips + "+n").

## Do
1. **Types:** add the new fields to the client types. If A4's endpoints are live when you finish (start the API on a spare port like 8012 and check `/openapi.json`), regenerate `api-types.ts` with `pnpm gen:api`; otherwise hand-write types exactly per the spec and leave a `// TODO regenerate` note. Everything must degrade gracefully when a new field is missing (older API).
2. **Simulator:** order by `seq`; show attachments as file chips (name, open link); show "Agent is waiting for more messages… (Ns)" after a `queued` response using `runs_after_seconds`, then poll; message status badges for `needs_review` / `blocked` on agent messages (they shouldn't appear as delivered bubbles; show them as a muted system note: "Held for review").
3. **Audit view:**
   - Messages panel uses `messages` with status: `sent` ✓, `needs_review` (amber, `RELEASE ↗` button → approver name dialog → `POST /api/messages/{id}/release`), `blocked` (red, reasons, no action), `delivery_failed`.
   - `HUMAN` tag + override note from `overrides`.
   - Voice tab: real transcript from `transcripts` with word-level highlighting synced to wavesurfer playback; clicking a word seeks; selecting a line with audio evidence seeks to its `t_start`.
   - "Transporter link ↗" button showing `public_url` (copy to clipboard).
4. **Inbox:** use `verdict_counts` for small verdict chips per row and sort needs-attention first (ASK/HOLD/DISPUTE > 0); show `reply_lang` as `HI`/`EN` meta.
5. **Approvals:** KPIs from list data (no N+1 detail fetches when `verdict_counts` exists).
6. **Transporter page `/t/[token]` on real data:** `GET /api/public/bills/{token}`; Hindi-first per `reply_lang` with EN toggle; big ink header with payable; per-line verdict chips with the transporter-facing reason; open questions highlighted; **"Upload delivery proof ↗"** → `POST /api/public/bills/{token}/files` (camera-friendly `<input type=file accept="image/*,application/pdf" capture>`), then "Received, we'll re-check within a minute". Keep it light (no console JS bundles; test on a 360 px viewport). Invalid token → friendly not-found page in both languages.
7. **Agent trace:** render each step's `calls` (capability, model, latency, ok/error, previews) as sub-rows under the step; SIE calls get the orange SIE tag. Show a per-run summary: total SIE calls, LLM calls, total latency.
8. Keep i18n complete in `en.json` and `hi.json`.

## Done means
- `pnpm lint && pnpm build` green.
- If A4's API is live: run it on a spare port and exercise the simulator → audit → trace → public page flow with `demo-02-detention-hold` (voice) files; Playwright screenshots of `/simulator`, `/audits/<id>` (voice tab open), `/trace/<run>`, `/t/<token>` at 360 px into `apps/web/.agent-logs/screens/c2-*.png`. If A4 isn't live yet, screenshot with the sample fallback and say so.
- Final report: files changed, commands with results, which spec fields you verified live vs only typed.
