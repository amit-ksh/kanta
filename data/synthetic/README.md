# Synthetic freight audit corpus

This seed-42 corpus contains 50 labelled freight bills for Indian
road transport. `master.json` contains transporters, contracted lane and
vehicle rates, a shipment ledger and billed history. The first five demo
cases share the invoice references used in the console mock. Treat each
case as a separate audit.

Every case has the supplied attachments in `input/`, offline OCR or ASR
text in `input/_sidecar/`, an AuditResult in `expected.json`, and tags and
attachment information in `meta.json`. Invoice GST is shown separately
from the charge subtotal audited by the rules. All shipment times are in
India Standard Time.

## Case distribution

| Primary case tag | Demo | Additional | Total |
| --- | ---: | ---: | ---: |
| `clean` | 1 | 22 | 23 |
| `messy_ref` | 1 | 3 | 4 |
| `detention_within_free` | 1 | 3 | 4 |
| `detention_beyond_free` | 0 | 3 | 3 |
| `extra_drop` | 0 | 3 | 3 |
| `duplicate` | 1 | 3 | 4 |
| `wrong_vehicle` | 0 | 2 | 2 |
| `rate_overcharge` | 0 | 2 | 2 |
| `ambiguous_truck` | 1 | 2 | 3 |
| `no_match_lane` | 0 | 2 | 2 |
| **All cases** | 5 | 45 | 50 |

The `ask`, `rule_hold` and `demo` tags overlap the primary tags.
Sender evidence is English in 29 cases, Hindi in 15 and
Hinglish in 6 (42% Hindi or Hinglish).
The corpus includes 40 PDFs, 11
workbooks, 4 LR photos, 21 POD photos,
47 chats and 6 Hindi MP3 voice notes.
Hindi headings use the bundled Noto Sans Devanagari font in `_fonts/`. The font license is included there.

## Hindi audio cases

- `demo-02-detention-hold`
- `case-003-duplicate`
- `case-006-clean`
- `case-008-extra-drop`
- `case-035-detention-within-free`
- `case-045-rate-overcharge`

## CONTRACT

- The transporter attachment is `input/voice_note.mp3`. The spoken script is
  ground truth in `truth/voice_note.script.txt`. Offline ASR reads
  `input/_sidecar/voice_note.mp3.text.txt`. The classification target for
  `.mp3`, `.ogg` and `.wav` is `voice_note`.
- When there is no confident match, keep any low-confidence candidates in
  `match_candidates` for the UI. Leave the unselected `matched_rate_line_code`
  and `matched_shipment_lr` fields null. The eval scores only the selected IDs.

## Regenerate

From the repository root, run:

```powershell
uv run --no-project --with pillow --with reportlab --with openpyxl --with "pydantic>=2" --with gtts python apps/api/scripts/gen_synthetic.py --seed 42 --cases 50 --out data/synthetic
```

The case count includes the five required demos. Use an empty output
directory when changing the seed or count. The generator refreshes the
matching case IDs and stops if any stale case IDs exist. The same seed and
count produce identical files with the same dependencies and font support.
gTTS downloads Hindi speech only for scripts missing from `_audio_cache/`.
The cache uses the SHA-256 of the UTF-8 script text and is included so the
reference corpus can be regenerated without contacting gTTS.
