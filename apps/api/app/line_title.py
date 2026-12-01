"""Clean, code-built line titles for people-facing views: charge label + the line's own LR."""

import re

LABELS = {
    "freight": ("Freight", "माल भाड़ा"),
    "detention": ("Detention", "रुकने का शुल्क (डिटेंशन)"),
    "extra_drop": ("Extra drop", "एक्स्ट्रा ड्रॉप"),
    "loading": ("Loading", "लोडिंग"),
    "toll": ("Toll", "टोल"),
    "other": ("Other charge", "अन्य चार्ज"),
}


def line_titles(charge_type: str, description: str | None, lr_no: str | None) -> tuple[str, str]:
    """Return (title_en, title_hi). Never includes rate codes, scores or raw OCR text."""
    if charge_type == "toll" and re.search(r"return|वापसी", description or "", re.I):
        en, hi = "Return toll", "वापसी टोल"
    else:
        en, hi = LABELS.get(charge_type, LABELS["other"])
    lr = (lr_no or "").strip()
    if not lr:
        return en, hi
    return f"{en} · LR {lr}", f"{hi} · LR {lr}"
