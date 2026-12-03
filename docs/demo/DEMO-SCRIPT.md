# Kanta demo video — script and recording plan

Target length **3:30–4:00**. Screen recording at 1440×900 (console) + one phone-sized window (transporter page). Voice-over in English; Hindi appears on screen in the product itself.

## Recorded draft (automated)
An automated draft of this video is in `docs/demo/video/`:
- `kanta-demo.mp4` — 1920x1080, H.264 + AAC, burned-in captions, Windows TTS voice (Zira), about 3:44
- `kanta-demo-silent.mp4` — same cut, captions only, no voice
- `kanta-demo.srt` — captions
- `narration.md` — the final voice-over text per shot. **The voice can be re-recorded from `narration.md`** in your own voice; lay your take over `kanta-demo-silent.mp4` (the shots are timed to the narration lengths listed there).
- `scripts/video/` — the Playwright recording and ffmpeg assembly scripts that produced it (`record.cjs`, `tts.ps1`, `build.cjs`, `finalize.cjs`).
The draft follows an 8-shot story (landing, simulator, audit view, trace, demo-01 messy reference, demo-03 ask + demo-04 duplicate, transporter page, approve/export/dashboard/close); the shot table below is the longer plan.

## Hackathon checklist → where it is shown
| Requirement | Shot |
|---|---|
| Uses SIE | 4 (trace), 9 (models + eval) |
| ≥3 input formats | 3 (PDF bill, POD photo, Hindi voice note), 6 (Excel), text replies |
| ≥2 languages | Hindi voice + Hindi replies (3, 4, 6), English bills/replies |
| Structured records + JSON | 4 (lines, typed fields), 8 (CSV / JSON) |
| Messy reference matched with confidence | 5 (demo-01 "Pune-Nsk 32ft", confidence bar) |
| Asks instead of guessing | 6 (demo-03 two trips → asks which LR → reply resolves) |
| Held because of a rule | 3–4 (demo-02 detention inside free time → ₹6,000 held) |
| Rules + history, explains why | 4 (rule chip + explanation), 6 (demo-04 duplicate) |
| Reply in sender's language + guard on every message | 4 (Hindi summary ✓ guard), 7 |
| Money waits for human approval | 8 (submit → approve → export) |
| Closest product | 10 |
| Final output and messages | 7, 8 |

## Before recording (10 min)
1. `docker compose up -d db`
2. `cd apps/api && uv run python scripts/demo_reset.py --online-demos --live demo-02-detention-hold --yes`
   (background bills offline, demo cases through live SIE, demo-02 left out so it can be sent live). ~1 min.
3. API: `uv run uvicorn app.main:app --port 8000` · Web: `cd apps/web && pnpm build && pnpm start` (prod build — no Next dev badge).
4. Open tabs: `/` (landing), `/simulator` (phone +919800001204 Shree Ram Roadlines), `/dashboard`, a 390×844 window for the transporter page.
5. Have demo-02 files ready to drag in: `data/synthetic/cases/demo-02-detention-hold/input/` (bill.pdf, pod photo, voice_note.mp3).
6. Browser zoom 100 %, hide bookmarks bar, notifications off.

## Shot list
| # | Time | Screen | Do | Say (voice-over) |
|---|---|---|---|---|
| 1 | 0:00–0:15 | Landing hero | Slow scroll to "Where freight bills leak money" | "India spends about 8 % of GDP on logistics. Around 5–6 % of freight invoices carry errors — and the proof for every extra charge lives in WhatsApp photos and Hindi voice notes nobody has time to check." |
| 2 | 0:15–0:30 | Landing "From WhatsApp to approval" | Hover the 8 steps | "Kanta is an agent that sits on the shipper's WhatsApp. Transporters send bills the way they already do; the agent audits every line against the contract and replies in their language." |
| 3 | 0:30–1:05 | Simulator | Drag in demo-02 bill PDF + POD photo + Hindi voice note from Shree Ram Roadlines → "Agent is waiting for more messages…" → run starts (cut the wait) | "Here a transporter bills ₹6,000 detention. The driver's Hindi voice note says the truck waited two days. Three formats, two languages — exactly how it arrives today." |
| 4 | 1:05–1:45 | Audit view → Voice tab → Trace | Select the detention line: waveform jumps to the words, POD times highlighted; show HOLD ₹6,000 → ₹0 with the explanation; open the Hindi summary (✓ guard); click View trace: steps with SIE calls (Whisper, GLM-OCR, docling, GLiClass, bge-m3, reranker, Qwen, Qwen3Guard, pii-redact) | "The agent transcribes the voice note with Whisper, reads the POD photo with GLM-OCR, and the rules engine — not the LLM — compares gate-in and unload times: 18 hours, inside the 24-hour free time. So the ₹6,000 is held, with the evidence. Every step and every SIE call is in the trace." |
| 5 | 1:45–2:05 | Inbox → demo-01 | Open the line, show confidence bar and matched rate line | "A blurry LR says 'Pune-Nsk 32ft'. The agent matches it to the Pune→Nashik 32-foot contract line with a confidence score — and below a threshold it says 'no match' instead of guessing." |
| 6 | 2:05–2:40 | demo-03 → simulator → back | Show ASK question in Hindi naming two LRs; in simulator reply "LR 458904 है"; bill re-runs, line resolves to APPROVE. Then flash demo-04: duplicate DISPUTE (same LR already billed in the PDF and Excel) | "When the truck did two trips that week, it doesn't guess — it asks which LR, in Hindi. The transporter answers, and the bill re-audits itself. And when the same LR is billed twice, history catches it." |
| 7 | 2:40–2:55 | Phone window: transporter link | Show Hindi-first page, toggle EN, "Upload delivery proof" | "Every transporter gets a private link — Hindi first — showing each line's decision and reason, with one tap to upload missing proof." |
| 8 | 2:55–3:20 | demo-05 → Approvals → Export | Submit for approval → approve as "Priya (Finance)" → Hindi confirmation sent → Export approved → CSV | "Nothing that commits money happens without a person. Finance approves, the transporter gets a confirmation in Hindi, and approved bills export straight to payments." |
| 9 | 3:20–3:40 | Dashboard → Landing eval + models | Savings tile, savings by rule; scroll to Online evaluation + SIE models | "On 50 labelled bills run through live SIE models the agent was fully correct on 45; after quality fixes, 19 of 20 with every payable total exact. We compared four LLMs and kept the one that was accurate without inventing lines." |
| 10 | 3:40–4:00 | Landing / slide | Closest products + close | "The closest products — Fretron, FreightFox, Cass — audit structured invoices. None read the WhatsApp photos and Hindi voice notes where the disputes actually live. We'd sell to mid-market manufacturers on a share of what we save them." |

## Fallbacks during recording
- If the live demo-02 run is slow, cut the wait in editing; if it fails, run `demo_reset.py --online-demos --yes` (demo-02 preloaded) and record shot 3 from the conversation history.
- If WhatsApp Cloud API is connected by then, record shot 3 on a real phone instead of the simulator (strongest proof) and keep the simulator as backup.

## After recording
- README: embed 4 screenshots (audit voice tab, trace, transporter page, dashboard) + link to the video.
- Upload unlisted (YouTube/Drive), put the link at the top of the README.
