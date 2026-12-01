"""Generate the freight-audit synthetic corpus from the repository root."""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from random import Random

# Running a script by path sets sys.path to scripts/, while the shared contracts live in app/.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.rules.engine import q  # noqa: E402
from app.schemas.audit import ClassifiedDoc  # noqa: E402
from scripts.synth import corpus, documents  # noqa: E402

ATTACHMENTS = {
    "bill_pdf": "bill.pdf",
    "bill_excel": "bill.xlsx",
    "lr_photo": "lr_photo.jpg",
    "pod_photo": "pod_photo.jpg",
    "voice_note": "voice_note.mp3",
    "chat_text": "chat.txt",
}


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def write_text(path, value):
    path.write_text(value, encoding="utf-8", newline="\n")


def write_case(out, case, previous, seed, hindi_font, voice_audio):
    case_dir = out / case.id
    input_dir = case_dir / "input"
    sidecars = input_dir / "_sidecar"
    sidecars.mkdir(parents=True, exist_ok=True)
    rng = Random(f"{seed}:{case.id}")
    amounts = documents.totals(case.lines, q)
    classified = []
    for kind in case.formats:
        name = ATTACHMENTS[kind]
        target = input_dir / name
        sidecar = sidecars / f"{name}.text.txt"
        lang = "en"
        if kind == "bill_pdf":
            documents.invoice_pdf(target, case, amounts)
            write_text(sidecar, documents.invoice_text(case, amounts, noisy=True))
        elif kind == "bill_excel":
            documents.invoice_xlsx(target, case, amounts)
            write_text(sidecar, documents.invoice_text(case, amounts, noisy=False))
        elif kind in {"lr_photo", "pod_photo"}:
            fields = documents.photo_fields(case, kind)
            hindi = hindi_font is not None and case.lang != "en"
            documents.photo(target, case, kind, fields, rng, hindi_font)
            write_text(sidecar, documents.photo_text(fields, kind, case, hindi=hindi))
        elif kind == "voice_note":
            target.write_bytes(voice_audio)
            truth = case_dir / "truth"
            truth.mkdir(exist_ok=True)
            write_text(truth / "voice_note.script.txt", case.voice_script)
            write_text(sidecar, case.voice_script)
            (input_dir / "voice_note.script.txt").unlink(missing_ok=True)
            (sidecars / "voice_note.script.txt.text.txt").unlink(missing_ok=True)
            lang = "hi"
        elif kind == "chat_text":
            write_text(target, case.chat)
            lang = case.lang
        classified.append(ClassifiedDoc(path=f"input/{name}", kind=kind, lang=lang, confidence=1.0))

    tags = [case.scenario, *corpus.EXTRAS.get(case.scenario, ())]
    if case.id.startswith("demo-"):
        tags.append("demo")
    langs = sorted({document.lang for document in classified} | {case.lang})
    expected = corpus.expected_result(case, classified, previous)
    assert len(expected.lines) == len(case.lines)
    assert ("ask" in tags) == bool(expected.open_questions)
    assert ("rule_hold" in tags) == any(line.verdict == "HOLD" for line in expected.lines)
    meta = {
        "case_id": case.id,
        "tags": tags,
        "langs": langs,
        "formats": case.formats,
        "notes": corpus.NOTES[case.scenario],
    }
    if case.voice_script:
        meta["notes"] += " The voice note is Hindi speech generated from the script in truth/."
    if case.rate_only:
        meta["notes"] += " Simulated OCR drops the photographed identifiers, so offline only the rate matches."
    write_json(case_dir / "expected.json", expected.model_dump(mode="json"))
    write_json(case_dir / "meta.json", meta)


def write_readme(out, seed, cases, hindi_font):
    count = len(cases)
    table = [
        "| Primary case tag | Demo | Additional | Total |",
        "| --- | ---: | ---: | ---: |",
    ]
    totals = Counter(case.scenario for case in cases)
    demos = Counter(case.scenario for case in cases if case.id.startswith("demo-"))
    for tag in corpus.MIX:
        table.append(f"| `{tag}` | {demos[tag]} | {totals[tag] - demos[tag]} | {totals[tag]} |")
    table.append(f"| **All cases** | 5 | {count - 5} | {count} |")
    formats = Counter(kind for case in cases for kind in case.formats)
    lang = Counter(case.lang for case in cases)
    voice_cases = "\n".join(f"- `{case.id}`" for case in cases if case.voice_script)
    font_note = ("Hindi headings use the bundled Noto Sans Devanagari font in `_fonts/`. "
                 "The font license is included there."
                 if hindi_font else "Photo headings are English-only because the Hindi font or shaping support was unavailable.")
    body = f"""# Synthetic freight audit corpus

This seed-{seed} corpus contains {count} labelled freight bills for Indian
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

{chr(10).join(table)}

The `ask`, `rule_hold` and `demo` tags overlap the primary tags.
Sender evidence is English in {lang['en']} cases, Hindi in {lang['hi']} and
Hinglish in {lang['mixed']} ({(lang['hi'] + lang['mixed']) / count:.0%} Hindi or Hinglish).
The corpus includes {formats['bill_pdf']} PDFs, {formats['bill_excel']}
workbooks, {formats['lr_photo']} LR photos, {formats['pod_photo']} POD photos,
{formats['chat_text']} chats and {formats['voice_note']} Hindi MP3 voice notes.
{font_note}

## Hindi audio cases

{voice_cases}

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
uv run --no-project --with pillow --with reportlab --with openpyxl --with "pydantic>=2" --with gtts python apps/api/scripts/gen_synthetic.py --seed {seed} --cases {count} --out data/synthetic
```

The case count includes the five required demos. Use an empty output
directory when changing the seed or count. The generator refreshes the
matching case IDs and stops if any stale case IDs exist. The same seed and
count produce identical files with the same dependencies and font support.
gTTS downloads Hindi speech only for scripts missing from `_audio_cache/`.
The cache uses the SHA-256 of the UTF-8 script text and is included so the
reference corpus can be regenerated without contacting gTTS.
"""
    write_text(out / "README.md", body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--cases", type=int, default=50)
    parser.add_argument("--out", type=Path, default=Path("data/synthetic"))
    args = parser.parse_args()
    if args.cases < 5:
        parser.error("--cases must include the five demos")
    master, cases = corpus.make_corpus(args.seed, args.cases)
    target = args.out / "cases"
    existing = {p.name for p in target.glob("*") if p.is_dir()}
    if existing - {case.id for case in cases}:
        parser.error("output contains stale case IDs. Choose an empty --out directory for a different corpus.")
    audio = {case.id: documents.voice_audio(args.out / "_audio_cache", case.voice_script)
             for case in cases if case.voice_script}
    target.mkdir(parents=True, exist_ok=True)
    font = documents.prepare_font(args.out)
    write_json(args.out / "master.json", master)
    previous = {(entry["lr_no"], entry["charge_type"]) for entry in master["billed_history"]}
    for case in cases:
        write_case(target, case, previous, args.seed, font, audio.get(case.id))
    write_readme(args.out, args.seed, cases, font)
    print(f"Generated {len(cases)} cases, {len(master['rate_lines'])} rates and "
          f"{len(master['shipments'])} shipments in {args.out}")


if __name__ == "__main__":
    main()
