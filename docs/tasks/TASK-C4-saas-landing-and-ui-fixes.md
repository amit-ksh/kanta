# Task C4: B2B SaaS landing, brand, and UI fixes (user review notes)

**Agent:** Claude Sonnet. Owns `apps/web/**` only (plus `design/brand/` for logo files). No API changes. pnpm only. Next.js 16 (read `apps/web/AGENTS.md`). `design/UI-RULES.md` + `design/theme.css` stay binding — the user loves the current industrial design; keep its look (ink / steel / signal orange, radius 0, Barlow Condensed, JetBrains Mono for numbers). No `git add`/commit. Never print/edit root `.env`.

**Ports:** the user is reviewing on web 3000 / API 8000 — do NOT stop or use those. Your checks: API `127.0.0.1:8021`, web `3021`. Never use 8020 (another project). Don't write to the dev DB.

## 1. Brand: name **Kanta** + logo
- Name: **Kanta** (from *dharam kanta*, the weighbridge every truck crosses — an honest scale for freight bills). Tagline: "Freight bill audit on WhatsApp".
- Logo: a bold geometric monogram in the style of the user's reference — a single thick white letterform on black, built from an outlined/offset double stroke that interlocks (the reference is an interlocking "C/O" with an inner offset outline). Make a **K** monogram in that style (thick strokes, offset outline line, interlocking), as an inline SVG component `src/components/brand/KantaMark.tsx` (+ `design/brand/kanta-mark.svg`, and a wordmark lockup "KANTA" in Barlow Condensed). Works on ink and on white (invert). Use it in: landing nav/footer, console sidebar (replace "FREIGHT/AUDIT"), transporter public page header, favicon (`src/app/icon.svg`), `<title>` ("Kanta — Freight bill audit").
- Replace remaining "Freight Audit" product-name strings in UI + `en.json`/`hi.json` (Hindi: "कांटा").

## 2. Landing → proper B2B SaaS landing (keep current visual style)
Sections, top to bottom:
1. Sticky nav: logo · Product · How it works · Proof · Pricing · FAQ · EN/हिंदी · "Open console ↗" (secondary) · "Book a demo ↗" (primary, `mailto:` placeholder `demo@kanta.example` — clearly a placeholder constant).
2. Hero: B2B headline aimed at the buyer (finance/logistics heads at Indian mid-market manufacturers), e.g. "Stop overpaying freight bills. Kanta audits every transporter bill on WhatsApp — in Hindi and English — before you pay." Sub-copy short and simple. CTAs. Right side: product visual — a real screenshot from `docs/demo/screens/` (copy the best one, e.g. `final-audit-demo02-voice.png` or dashboard, into `public/`) in a framed browser/phone mock, OR a muted autoplay loop placeholder slot for the demo video (`public/demo.mp4` if present, else the screenshot). **No abstract animation / sphere.**
3. Proof strip: the eval numbers from `eval-proof.json` (45/50, 19/20, 100% exact payable) + "SIE models" + "Hindi + English".
4. Problem ("Where freight bills leak money", keep the 3 sourced stats).
5. How it works (keep the 8 steps but **simple phrases**, plain words, no jargon).
6. Features grid (6): Reads bills, photos and voice notes · Matches to your contract with a confidence score · Asks instead of guessing · Replies in the transporter's language, every message checked · Nothing is paid without your approval · Payment-ready export.
7. Product screenshots row (dashboard, audit + trace, transporter phone page) from `docs/demo/screens/`.
8. Pricing: simple success-fee model (e.g. "Pilot — free for 30 days", "Growth — % of verified savings", "Enterprise — custom"); copy short, no fake customer logos or testimonials.
9. Built with SIE: the models section (keep, from `/api/meta/models` with fallback).
10. FAQ (5–6 short Q&As: data/privacy, WhatsApp number, languages, ERP export, accuracy, human approval).
11. Final CTA band + footer (logo, links, © Kanta). **Remove "Infer-a-Thon · Track 1"** from the footer. Hackathon context may stay in one small, tasteful place (e.g. FAQ "Built for the Superlinked Infer-a-Thon" or a line in the Proof section) — not in the footer bar.
- Bilingual (EN/HI) complete; works at 360 px; server component, fast; plain simple language throughout.

## 3. Simulator page height overflow
At 1920×1080 the page scrolls: the phone frame is taller than the viewport and the console sidebar stops at ~640 px (doesn't fill the height). Fix: console layout uses full viewport height (sidebar full-height, sticky); simulator content fits the viewport — the phone frame height = available height (chat area scrolls inside), "View audit" button visible without page scroll. Check 1440×900 and 1920×1080 and 390×844.

## 4. Dashboard
- "View daily figures" expand: cap height (e.g. max-h ~320px with internal scroll, sticky header row) so a long list never pushes/breaks other cards; keep grid alignment.
- Daily audit trend chart: use colour — billed bars in a steel tone, **savings in signal orange**, held in the HOLD colour if available from data (else skip); legend matches; gridlines subtle; works in the existing card.

## Checks
`pnpm lint && pnpm build` green. Screenshots `apps/web/.agent-logs/screens/c4-*.png`: landing desktop full page EN + HI, landing 390, simulator 1920×1080 + 1440×900, dashboard with daily figures expanded, console sidebar with new logo, public page header. Read every PNG and fix what looks off. Stop your servers.

## Final report
What changed per item, files, lint/build, screenshot list, anything left.
