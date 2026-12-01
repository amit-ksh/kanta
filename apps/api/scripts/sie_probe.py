"""Day-1 risk check: try every SIE capability with Hindi + English samples.

Usage: uv run python scripts/sie_probe.py [--audio voice.ogg] [--image lr.jpg] [--pdf bill.pdf]
Needs SIE_API_KEY (and optionally SIE_BASE_URL) in the root .env.
"""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import settings  # noqa: E402
from app.sie.client import SIE  # noqa: E402

EN = "Bill 4471 for LR 1003 Pune to Nashik 32ft, freight Rs 18000, detention 2 days Rs 6000"
HI = "बिल 4471, एलआर 1003, पुणे से नासिक 32 फीट, भाड़ा 18000 रुपये, डिटेंशन 2 दिन 6000 रुपये"
SCHEMA = {
    "type": "object",
    "properties": {
        "bill_no": {"type": "string"},
        "lr_no": {"type": "string"},
        "freight": {"type": "number"},
        "detention": {"type": "number"},
    },
}
KINDS = ["bill_pdf", "lr_photo", "pod_photo", "voice_note", "chat_text"]

rows: list[tuple[str, str, str, str, str]] = []


def probe(cap: str, model: str, fn) -> None:
    t0 = time.perf_counter()
    try:
        out = fn()
        ok, snippet = "ok", str(out).replace("\n", " ")[:70]
    except NotImplementedError as e:
        ok, snippet = "skip", f"not configured: {str(e)[:50]}"
    except Exception as e:  # noqa: BLE001
        ok, snippet = "FAIL", f"{type(e).__name__}: {str(e)[:55]}"
    ms = f"{(time.perf_counter() - t0) * 1000:.0f}ms"
    rows.append((cap, model or "-", ok, ms, snippet))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio")
    ap.add_argument("--image")
    ap.add_argument("--pdf")
    a = ap.parse_args()
    if not (settings.sie_api_key or settings.sie_base_url):
        sys.exit("Set SIE_API_KEY (or SIE_BASE_URL) in .env first.")
    s = SIE()
    for lang, text in (("en", EN), ("hi", HI)):
        probe(f"classify[{lang}]", settings.sie_classify_model, lambda t=text: s.classify(t, KINDS)[:2])
        probe(f"extract[{lang}]", settings.sie_extract_model, lambda t=text: s.extract(t, SCHEMA))
        probe(f"embed[{lang}]", settings.sie_embed_model, lambda t=text: f"dim={len(s.embed([t])[0])}")
        probe(f"rerank[{lang}]", settings.sie_rerank_model,
              lambda t=text: s.rerank(t, ["Pune to Nashik 32ft", "Pune to Mumbai 20ft"]))
        probe(f"translate->{'hi' if lang == 'en' else 'en'}", settings.sie_chat_model,
              lambda t=text, g=lang: s.translate(t, "hi" if g == "en" else "en"))
        probe(f"guard[{lang}]", settings.sie_chat_model, lambda t=text: s.guard(t))
    for label, path, model, fn in (
        ("ocr", a.image, settings.sie_ocr_model,
         lambda p: s.image_to_text(Path(p).read_bytes(), Path(p).suffix.lstrip(".") or "png")),
        ("doc_to_markdown", a.pdf, settings.sie_doc_model,
         lambda p: s.doc_to_markdown(Path(p).read_bytes(), "pdf")),
        ("transcribe[hi]", a.audio, settings.sie_stt_model,
         lambda p: s.transcribe(Path(p).read_bytes(), "hi", Path(p).name).get("text")),
    ):
        if path and Path(path).exists():
            probe(label, model, lambda p=path, f=fn: f(p))
        else:
            rows.append((label, model, "skip", "-", "no file given"))
    w = [max(len(r[i]) for r in rows + [("capability", "model", "ok", "latency", "output")])
         for i in range(5)]
    hdr = ("capability", "model", "ok", "latency", "output")
    for r in [hdr, *rows]:
        print("  ".join(c.ljust(w[i]) for i, c in enumerate(r)))


if __name__ == "__main__":
    main()
