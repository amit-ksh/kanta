# UI / UX Rules — Freight Audit

Read this before building any screen. Tokens live in `design/theme.css`; visual reference in `design/design-system.html`.
Built on **shadcn/ui + Tailwind v4**. We restyle shadcn through tokens — we don't fork components unless a rule below demands it.

## 1. The look (from the reference)
Industrial logistics: **heavy condensed UPPERCASE display type**, **signal orange** used sparingly, **ink-black and steel-grey blocks**, **sharp corners**, hairline borders, generous whitespace, numbered labels like `01/`.

| Do | Don't |
|---|---|
| `radius: 0` everywhere (buttons, cards, inputs, badges, dialogs) | Rounded pills, soft blobs, gradients |
| Depth from **fill change** (white → steel-100 → ink) | Drop shadows on cards (only popovers/dialogs get `--shadow-pop`) |
| Orange for **one primary action per view**, active nav, brand marks, evidence highlights | Orange for decoration, large backgrounds in the console, or status |
| Display font (Barlow Condensed 700/800, uppercase, tight tracking −0.01em, line-height 0.95) for titles and KPI numbers | Display font for body copy, table cells or anything under 20px |
| Inter for UI text, JetBrains Mono for amounts, LR/truck numbers, IDs | Mixing more than these three families (+ Noto Sans Devanagari for Hindi) |
| Meta labels: 11px, uppercase, +0.08em tracking, muted | Sentence-case micro labels |
| Section numbering `01/ 02/ 03/` for multi-step flows and pipeline steps | Random icons as section markers |
| Primary button: orange block, white uppercase label + `↗` arrow | Ghost-only primary actions |

## 2. Two densities — never mix on one screen
- **Showcase density** (landing page, demo intro, empty states, CFO dashboard KPIs): mega/d1 display type, big blocks, black sections, imagery of trucks/containers.
- **Console density** (bill inbox, audit view, approvals): 15px body, 40px rows, d3 page titles, no hero type. This is where the AP clerk spends 8 hours — calm and fast beats loud.

## 3. Verdict system (the core visual language)
Every audit decision is one of five verdicts. **Always colour + icon + label** — never colour alone (orange/red/amber must stay distinguishable for colour-blind users).

| Verdict | Token | Icon (lucide) | Meaning |
|---|---|---|---|
| APPROVE | `--verdict-approve` | `check` | Matches contract & evidence |
| REDUCE | `--verdict-reduce` | `minus` | Partially valid; amount lowered |
| DISPUTE | `--verdict-dispute` | `x` | Not payable; reason sent to transporter |
| HOLD | `--verdict-hold` | `pause` | Blocked by a rule, awaiting human |
| ASK | `--verdict-ask` | `help-circle` | Agent unsure; question sent instead of guessing |

Verdict chip: square, 22px tall, bg = `-bg` token, text + left 3px bar = verdict colour, uppercase 11px label.

## 4. Confidence
- Show as a **5-segment bar + number on hover**, never a bare `0.8734`.
- Bands are fixed and shared with the backend: **≥0.85 high (auto) · 0.60–0.85 mid (ask) · <0.60 low (no match)**.
- "No match" is a first-class state with its own empty card: "No confident match — asked transporter".

## 5. Evidence-first rule
Every number the agent extracted must be **clickable back to its source**:
- PDF/photo → orange box (`--evidence-stroke` / `--evidence-fill`) around the region; viewer scrolls/zooms to it.
- Voice note → waveform jumps to the timestamp; transcript words highlight.
- If a value has no source (computed), label it `COMPUTED` and show the formula.

## 6. Money rules
- Amounts in **JetBrains Mono**, right-aligned, Indian grouping: `₹1,24,500.00` (use `Intl.NumberFormat('en-IN')`).
- Reductions show `billed → payable` with the delta in verdict colour.
- Anything that commits money uses a **two-step confirm** (button → dialog with total + count) — never one click.
- Totals row: `--rule-strong` top border, display font for the payable total.

## 7. Screen-by-screen
**Console shell:** black sidebar (`--sidebar`), white content. Sidebar sections numbered `01/ INBOX`, `02/ AUDITS`, `03/ APPROVALS`, `04/ TRANSPORTERS`, `05/ CONTRACTS`, `06/ AGENT TRACE`.

**Bill inbox:** table — transporter, bill no., received via (WhatsApp/upload icon), lines, billed, payable, flagged count, status. Default sort: needs-attention first.

**Audit view (hero screen):** split 50/50. **Left: evidence viewer** (tabs per document, highlight overlay). **Right: line items** with verdict chip, confidence, rule id, one-line reason; expand row → full explanation + matched rate line. Sticky footer: totals + `SEND FOR APPROVAL ↗`. Keyboard: `j/k` move, `a` approve, `e` edit, `d` dispute, `?` help.

**Agent trace (judges):** vertical numbered steps `01/ INGEST … 08/ ACT`, each with model used (SIE capability / Claude), latency, input→output preview. Steps animate in via SSE.

**Approvals (CFO):** KPI tiles (display font): `₹ SAVED THIS MONTH`, `BILLS AUDITED`, `% AUTO-APPROVED`, `AVG TIME TO AUDIT`. Below: pending approvals with one-tap approve on mobile.

**Transporter page (mobile web, no login):** Hindi by default with English toggle; big status block; per-line verdict with plain-language reason; "Upload missing POD" button. Must work on a ₹8k Android on 3G — no heavy JS, images lazy.

**WhatsApp simulator:** canvas `--wa-canvas`, bubbles `--wa-in/--wa-out`, rounded **only here** (it imitates a phone — the one sanctioned exception to radius 0).

## 8. Language
- Hindi + English only for v1. Hindi text uses Noto Sans Devanagari; never render Hindi in the display font (Barlow has no Devanagari) — use Noto Sans Devanagari 700 for Hindi headings.
- All user-facing strings via `next-intl`; no hard-coded copy in components.

## 9. Accessibility & quality bar
- Contrast AA minimum; orange-on-white only for ≥14px bold or as a fill with white text.
- Focus ring: 2px `--ring` offset 2px, always visible on keyboard focus.
- Every icon-only button has `aria-label`. Tables use real `<table>`.
- Loading = skeleton blocks in `--muted` (sharp), never spinners on the whole page.
- Empty states use display type + one sentence + one action.
- Respect `prefers-reduced-motion`: trace animations become instant.

## 10. shadcn component overrides
| Component | Override |
|---|---|
| Button | radius 0; `default` = orange; `secondary` = ink; uppercase 13px semibold tracking +0.04em; optional trailing `ArrowUpRight` |
| Card | radius 0; bg `--card` (steel-100); no shadow; no border in light mode |
| Badge | becomes `VerdictChip` / `MetaLabel` variants |
| Table | 40px rows, hairline row borders, sticky header with uppercase meta labels |
| Tabs | underline style, 2px orange active indicator |
| Dialog/Sheet | radius 0, `--shadow-pop` |
| Input | radius 0, 40px, 1px `--input` border, orange focus ring |
| Sidebar | ink background, numbered items, orange left bar on active |
