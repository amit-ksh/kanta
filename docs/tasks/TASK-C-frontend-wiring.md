# Task C: Wire the frontend to the real API

**Agent:** Codex (gpt-6.2-sol). **You own only `apps/web/**`.** Tasks A2 (`apps/api/app/**`) and B2 (`data/synthetic/**`, `apps/api/eval/**`) are running at the same time: read their code, never edit it. No `git add`/`commit`. Use **pnpm** only.

Read first: `AGENTS.md`, `design/UI-RULES.md` (binding), `design/theme.css`, `docs/tasks/CONTRACT.md`, `apps/api/app/schemas/audit.py`, `apps/api/app/routers/*.py` (the real endpoints and response models), `apps/web/src/lib/mock.ts`, `apps/web/src/lib/api.ts`, the existing pages and components.

## Do
1. **Typed client:** start the API yourself on a spare port (`cd apps/api && uv run uvicorn app.main:app --port 8011`; Postgres runs in Docker as `freight-audit-agent-db-1`; if it's down, `docker compose up -d db` from the repo root), run `pnpm gen:api` against `http://localhost:8011/openapi.json` (adjust the script to take `API_URL`, default 8000), commit the generated `src/lib/api-types.ts`. All API calls typed from it. Stop the server when done.
2. **Data hooks** (`src/hooks/`, TanStack Query): `useBills`, `useBill(id)`, `useConversation(phone)` (polls every 2 s), `useSubmitApproval`, `useApprove`, `useOverrideLine`, `useRunEvents(runId)` (already exists; point it at the real SSE and keep the mock fallback). Show a small "API offline · showing sample data" meta label when falling back to `mock.ts` (keep mocks so the UI demo never breaks).
3. **Pages on real data:**
   - `/inbox`: real bill list; needs-attention first (ASK/HOLD/DISPUTE count > 0), row → `/audits/[id]`.
   - `/audits/[id]`: map `AuditResult` + bill detail to the existing AuditView. Evidence viewer shows the **real files** via `GET /api/files/{evidence_id}`: images in the viewer with `EvidenceHighlight` boxes from EvidenceRef bboxes when present; PDFs with `react-pdf` (page from EvidenceRef); audio with `wavesurfer.js` + transcript (seek to `t_start` when a line with audio evidence is selected). If no bbox, highlight nothing rather than faking one.
     - Line override (`PATCH .../lines/{line_no}`): inline edit of verdict + payable + note (human override is audited; mark overridden lines with a `HUMAN` meta tag).
     - Footer: `SEND FOR APPROVAL ↗` → submit-approval; on `PENDING_APPROVAL`, show `APPROVE ₹X` with the two-step confirm dialog → approve (approver name input). Disable with a reason when status doesn't allow it.
     - Keyboard: `j/k` move, `a` approve line, `d` dispute line, `e` edit, `?` shortcut help (the TODO from scaffolding).
     - Messages panel: drafted transporter messages (lang, kind, guard pass/fail with reasons). A failed-guard message shows as blocked, never as sent.
     - Link "View trace ↗" → `/trace/[run_id]`.
   - `/approvals`: KPI tiles computed from real bills (₹ saved = Σ billed − Σ payable on audited bills, bills audited, % auto-approved, open questions); list of PENDING_APPROVAL bills with approve action.
   - `/trace/[runId]`: real SSE steps (engine tag from step `engine`: `sie:*` = SIE tag, `llm:*` = LLM tag, `code`/`offline:*` = code tag; show model, latency, short output preview, expandable JSON).
   - `/simulator`: post text/files to `/api/simulator/messages`, poll the conversation, render agent replies (Hindi in Noto Sans Devanagari), show a "View audit ↗" link once a bill exists. Phone number selectable from seeded transporters (default SRR `+919800001204`).
   - `/t/[token]`: if the API has no public transporter endpoint, keep it on mock data and write that in your report (don't add backend endpoints).
4. **Quality:** loading = sharp skeletons, errors = inline message with retry; money via the existing `Money` component; no new colours outside tokens; Hindi/English strings through next-intl (add keys to both `en.json` and `hi.json`).

## Done means
- `pnpm lint && pnpm build` green.
- With the API running on a spare port and `NEXT_PUBLIC_API_URL` pointing at it: seed a bill through the simulator (post `data/synthetic/cases/demo-01-messy-ref/input/*` files plus a text message), then confirm with curl that `/inbox`, `/audits/<that id>`, `/trace/<its run_id>`, `/approvals`, `/simulator` return 200. If you can, also take screenshots with Playwright (`pnpm dlx playwright` is fine) of `/audits/<id>` and `/simulator` into `.agent-logs/screens/` for the supervisor.
- Final report: files changed, commands with results, which pages are on real data vs mock fallback, any API gaps you found (don't fix them in the backend; list them).
