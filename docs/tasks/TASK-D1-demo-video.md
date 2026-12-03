# Task D1: Record the Kanta demo video (automated draft)

**Agent:** Claude Sonnet.
- **You own:** `docs/demo/video/**`, `scripts/video/**` (new) and `docs/demo/DEMO-SCRIPT.md`.
- **App code:** don't change it. If a bug blocks recording, stop and report it.
- **Git:** no `git add`, no commit.
- **`.env`:** never print or edit the root `.env`.
- **JS tooling:** pnpm only.
- **Ports:** API `127.0.0.1:8095`, web `3095`. Never use 8000–8060, 3000 or 3090. Stop your servers at the end.
- **Data:**
  - Use the dev DB as it is. It already holds the 15 demo bills: demo-01 … demo-05 plus background cases, all under Shree Ram Roadlines (SRR) and other transporters.
  - **Never** run `demo_reset.py`, migrations or SQL writes.
  - Actions through the app UI are allowed (simulator sends, submit for approval, approve, export), because they are part of the demo.

## Goal
A ~3:00–3:45 screen-recorded walkthrough of the product, `docs/demo/video/kanta-demo.mp4`:
- 1920×1080 (or 1440×900 scaled to 1080p), H.264, AAC.
- Burned-in captions.
- An English narration track made with Windows TTS. The voices "Microsoft Zira Desktop" and "Microsoft David Desktop" are installed; use `System.Speech` via PowerShell. Pick Zira, rate about 0.
- Also write `kanta-demo.srt`, `narration.md` (the final voice-over text per shot, so the user can re-record it in their own voice) and `kanta-demo-silent.mp4` (captions, no voice).

## Story (8 shots, Hindi visible on screen, English voice-over)
1. **Landing (0:00–0:15).** Hero "Stop overpaying freight bills", then a slow scroll to "Where freight bills leak money".
   - Say: about 8 % of GDP goes to logistics; 5–6 % of freight invoices carry errors; the proof lives in WhatsApp photos and Hindi voice notes.
2. **Simulator, demo-02 (0:15–0:45).** Show the existing Shree Ram Roadlines conversation for bill SRR/2611/0461: bill PDF, POD photo, Hindi voice note, and the agent's Hindi reply. Scroll it. Don't re-send.
   - Say: three formats, two languages, exactly how it arrives today.
3. **Audit view, demo-02 (0:45–1:25).**
   - Voice note tab: play or select the detention line so the waveform jumps to the words.
   - Show HOLD ₹6,000 → ₹0 with the explanation (18 h on site, inside the 24 h free time) and the Hindi summary marked ✓ sent.
   - Say: Whisper transcribes, GLM-OCR reads the POD, and the rules engine (not the LLM) computes the amount.
4. **Trace (1:25–1:45).** Scroll the agent trace: 13 SIE calls, each step with its model.
5. **demo-01, messy reference (1:45–2:00).** Open the line showing the confidence bar and the matched contract line ("Pune-Nsk 32ft" → Pune→Nashik 32 ft).
6. **demo-03 ASK and demo-04 duplicate (2:00–2:25).**
   - demo-03: the agent asks in Hindi which LR. Show it; don't send a reply unless that's already in history.
   - Then flash demo-04 DISPUTE: the duplicate LR.
7. **Transporter page (2:25–2:40).**
   - Open the transporter link for demo-02 in a 390×844 viewport, captured into the same video, e.g. as its own clip.
   - Hindi first, then toggle EN.
8. **Approve, export and close (2:40–3:30).**
   - demo-05: Send for approval → Approvals → approve as "Priya (Finance)" → Export.
   - Then the dashboard (savings tile, savings by rule), and end on the landing proof numbers (45/50, 19/20, 20/20) with the Kanta logo.
   - Say: nothing that commits money happens without a person; closest products audit structured data, Kanta audits the WhatsApp evidence.

If a step's data isn't in the expected state, adapt the shot and note it in the report. For example, demo-05 may already be approved: then show the approvals history and the export.

## How (suggested)
- **Servers:**
  - API: `cd apps/api && PUBLIC_WEB_URL=http://localhost:3095 uv run uvicorn app.main:app --host 127.0.0.1 --port 8095`
  - Web: `cd apps/web && NEXT_PUBLIC_API_URL=http://127.0.0.1:8095 pnpm build && pnpm start --port 3095`
  - Use a production build, so there's no dev badge.
- **Recording:**
  - Playwright Chromium browsers are installed in `%LOCALAPPDATA%\ms-playwright`. Check how earlier agents took screenshots under `apps/web/.agent-logs/` or with `npx playwright` in apps/web.
  - Write one script per shot, or one script, in `scripts/video/`, using `recordVideo` (size 1920×1080, deviceScaleFactor 1) and smooth, human-paced scrolls and pauses with a visible cursor highlight.
  - Look up IDs and URLs through the API (e.g. `GET /api/bills`), never hard-coded DB writes.
- **Audio:** TTS each shot's line to WAV, then measure its duration. Each shot lasts max(narration + 0.6 s, the actions). Pace the Playwright actions to match.
- **Assembly with ffmpeg** (installed): trim, concat, burn captions (Barlow-like sans, white on a dark band, bottom), add a 1.5 s title card ("Kanta — Freight bill audit on WhatsApp") and an end card.
- **Check your work:** extract frames every ~10 s to `docs/demo/video/frames/`, Read them, and fix anything that looks broken: blank pages, loading spinners, cut-off captions or the old "FREIGHT/AUDIT" logo.

## Also
Update `docs/demo/DEMO-SCRIPT.md`:
- rename the product from "Freight Audit" to "Kanta"
- point to the new video files
- add a note that the voice can be re-recorded from `narration.md`

## Final report
- file paths, duration and resolution
- the per-shot timing table
- any shot you had to adapt, and why
- the dev-DB state changes your UI actions caused (e.g. demo-05 approved)
- confirmation that your servers are stopped
