import re
from pathlib import Path

from app import storage
from app.config import settings
from app.db import SessionLocal
from app.models import Evidence
from app.pipeline.runner import StepResult
from app.schemas.audit import ClassifiedDoc
from app.sie.calls import model_error
from app.sie.client import sie

KINDS = ["bill_pdf", "bill_excel", "lr_photo", "pod_photo", "eway_bill", "voice_note", "chat_text", "unknown"]
AUDIO_EXT = {".ogg", ".oga", ".mp3", ".wav", ".m4a", ".opus", ".aac"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".heic"}


def language(text: str) -> str:
    if re.search(r"[\u0900-\u097f]", text):
        return "hi"
    if re.search(
        r"\b(?:bhai|bhaiya|namaste|namaskar|hai|hain|nahi|nahin|karo|karna|"
        r"ji|gaadi|gadi|chahiye|bhej|bhejo|bheja|wala|wali|aap|hamara|humne|"
        r"lagao|laga|lagana|dekh|dekho|dijiye|kripya)\b", text, re.I
    ):
        return "mixed"
    return "en"


def kind_for(path: str, mime: str | None = None, hint: str | None = None) -> str:
    name = Path(path).name.lower()
    suffix = Path(name).suffix
    mime = mime or ""
    if suffix == ".xlsx" or "spreadsheet" in mime:
        return "bill_excel"
    if suffix in AUDIO_EXT or mime.startswith("audio/") or name.endswith("voice_note.script.txt"):
        return "voice_note"
    if suffix == ".txt" or mime == "text/plain":
        return "chat_text"
    if re.search(r"e[ _-]?way|(?:^|[^a-z])ewb", name):
        return "eway_bill"
    if re.search(r"proof[ _-]?of[ _-]?delivery|(?:^|[^a-z])pod", name):
        return "pod_photo"
    if re.search(r"lorry[ _-]?receipt|(?:^|[^a-z])lr(?:[^a-z]|$)", name):
        return "lr_photo"
    if suffix == ".pdf" or mime == "application/pdf":
        return "bill_pdf"
    if hint in KINDS and hint != "unknown":
        return hint
    if suffix in IMAGE_EXT or mime.startswith("image/"):
        return "unknown"
    return "unknown"



def sidecar_text(source: str | None) -> str | None:
    if source:
        original = Path(source)
        sidecar = original.parent / "_sidecar" / (original.name + ".text.txt")
        if sidecar.is_file():
            return sidecar.read_text(encoding="utf-8-sig")
    return None


def read_online(uri: str, mime: str, kind: str) -> tuple[str, list | None, str | None, dict | None]:
    path = Path(uri)
    suffix = path.suffix.lower()
    if kind == "chat_text":
        return storage.read_text(uri), None, None, None
    if kind == "voice_note":
        result = sie.transcribe(storage.read_bytes(uri), filename=path.name)
        lang = result.get("language")
        voice = {key: result.get(key) for key in ("words", "duration")}
        return result.get("text", ""), result.get("segments"), (
            "hi" if lang and lang.lower() in {"hi", "hindi"} else None
        ), voice
    if suffix in IMAGE_EXT or mime.startswith("image/"):
        fmt = suffix.lstrip(".") or mime.partition("/")[2]
        return sie.image_to_text(storage.read_bytes(uri), fmt), None, None, None
    if suffix == ".pdf" or mime == "application/pdf":
        return sie.doc_to_markdown(storage.read_bytes(uri)), None, None, None
    return "", None, None, None


def run(ctx: dict) -> StepResult:
    docs = []
    reads = {}
    errors = {}
    used_classifier = False
    with SessionLocal() as session:
        for item in ctx["evidence"]:
            path = Path(item["path"])
            if not settings.offline and path.name.lower().endswith(".script.txt"):
                continue
            row = session.get(Evidence, item["id"])
            kind = kind_for(str(path), item["mime"], item["hint"])
            score = 1.0 if kind != "unknown" else 0.0
            text = row.text
            declared_lang = None
            if settings.offline:
                text = sidecar_text(item["source"]) or text
                if path.suffix.lower() == ".txt" and text is None:
                    text = storage.read_text(item["path"])
            elif kind != "bill_excel":
                doc_errors = {}
                segments = voice = None
                try:
                    text, segments, declared_lang, voice = read_online(item["path"], item["mime"] or "", kind)
                except Exception as exc:
                    doc_errors["read"] = model_error(exc)
                reads[row.id] = {"text": text, "segments": segments, "lang": declared_lang}
                if voice is not None:
                    reads[row.id]["voice"] = voice
                name = path.name.partition("_")[2]
                try:
                    prediction = sie.classify(
                        f"Classify this freight attachment. Filename: {name}\nMIME: {item['mime']}\n"
                        f"Attachment text: {(text or '')[:3000]}", KINDS,
                    )
                    if prediction:
                        label = prediction[0].get("label", prediction[0].get("classification"))
                        allowed = {"bill_pdf", "lr_photo", "pod_photo", "eway_bill"}
                        if kind == "unknown" or (kind in allowed and label in allowed):
                            if label in KINDS and label != "unknown":
                                kind = label
                                score = max(0.0, min(1.0, float(prediction[0]["score"])))
                        used_classifier = True
                except Exception as exc:
                    doc_errors["classify"] = model_error(exc)
                if doc_errors:
                    errors[row.id] = doc_errors
            lang = declared_lang or (language(text) if text else row.lang)
            row.kind, row.lang = kind, lang
            doc = ClassifiedDoc(path=item["path"], kind=kind, confidence=score, lang=lang)
            docs.append({"id": row.id, **doc.model_dump(mode="json")})
        session.commit()
    engine = "sie:classify" if used_classifier else "offline:heuristic" if settings.offline else "code"
    return StepResult({"classified": docs, "reads": reads, "read_errors": errors}, engine,
                      settings.sie_classify_model if used_classifier else None)
