
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from io import BytesIO
from pathlib import Path
from time import perf_counter
from typing import get_args

from openpyxl import load_workbook
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, select

from app import storage
from app.config import settings
from app.db import SessionLocal
from app.llm.registry import complete_json_with_fallback
from app.models import Evidence, ExtractedField, Transporter
from app.pipeline.runner import StepFailure, StepResult
from app.pipeline.steps.classify import language, sidecar_text
from app.schemas.core import ChargeLine, EvidenceRef, ExtractedLR, ExtractedPOD
from app.sie.calls import model_error
from app.sie.client import sie

IST = timezone(timedelta(hours=5, minutes=30))
CHARGES = {
    "extra_drop": r"extra[\s_-]*(?:drop|delivery)|additional[\s_-]*drop",
    "detention": r"detention|halting|waiting|डिटेंशन|रुकाई",
    "loading": r"(?:un)?loading|हमाली",
    "toll": r"toll|टोल",
    "freight": r"freight|line[\s_-]*haul|transportation|भाड़ा",
    "other": r"other|miscellaneous",
}
SHIPMENT_FIELDS = {
    "lr_no": r"(?:l[. ]?r|l[.]?r[.]?n[o0]|lorry receipt|consignment note)",
    "truck_no": r"(?:truck|vehicle|gaadi|गाड़ी|ट्रक)(?:[_ ]*(?:reg(?:istration)?|number|n[o0]\.?))?",
    "origin": r"lane[_ ]from|origin|dispatch from|from",
    "destination": r"lane[_ ]to|destination|delivery to|to",
    "vehicle_type": r"vehicle[_ ]type|truck[_ ]type",
}
TRUCK = r"\b[A-Z]{2}[\s-]*[0-9O]{1,2}[\s-]*[A-Z]{1,3}[\s-]*[0-9O]{3,4}\b"
VEHICLE = r"\b(?:\d{2}\s*[- ]?(?:ft|feet)|trailer)\b"
DATE = r"\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:[+-]\d{2}:?\d{2}|Z)?)?"
MONEY = r"(?:-?\d[\d,]*\.\d{1,2}|-?\d{1,3}(?:,\d{2,3})+|-?\d+)"
AMOUNT = rf"(?:(?:₹|INR|Rs\.?)\s*)?({MONEY})"


class BillExtract(BaseModel):
    bill_no: str | None = None
    gstin: str | None = None
    bill_date: datetime | None = None
    lines: list[ChargeLine] = Field(default_factory=list)

    @field_validator("bill_date", mode="before")
    @classmethod
    def normalize_date(cls, value):
        if isinstance(value, str):
            parsed = dt(value)
            if parsed is None and value.strip():
                raise ValueError("invalid bill date")
            return parsed
        return value

    @field_validator("lines", mode="before")
    @classmethod
    def normalize_amounts(cls, rows):
        if not isinstance(rows, list):
            return rows
        return [
            {**row, **{key: decimal_text(row[key]) for key in ("amount", "quantity")
                       if isinstance(row.get(key), str)}}
            if isinstance(row, dict) else row
            for row in rows
        ]


def labelled(text: str, label: str) -> str | None:
    pattern = rf"(?im)(?<![\w/])(?:{label})(?!\w)\s*[:=#]\s*([^\n|;\t,]+)"
    match = re.search(pattern, text)
    return match[1].strip().strip("*") if match else None


def first(pattern: str, text: str) -> str | None:
    match = re.search(pattern, text, re.I)
    return match[0] if match else None


def dt(value: str | None) -> datetime | None:
    if not value:
        return None
    iso = first(DATE, value)
    if iso:
        try:
            parsed = datetime.fromisoformat(iso)
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=IST)
        except ValueError:
            return None
    for fmt in ("%d/%m/%Y %H:%M", "%d-%m-%Y %H:%M", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(value.strip(), fmt).replace(tzinfo=IST)
        except ValueError:
            continue
    return None


LR_NUMBER = re.compile(
    r"(?i)(?<!\w)(?:l[. ]?r\.?|lorry receipt|consignment note)(?:[ _-]*(?:n[o0]\.?|number))?"
    r"\s*[:=#-]?\s*((?:LR[- ]?)?[0-9O][0-9OlI-]{2,}[A-Z0-9/-]*)\b",
)


def lr_number(text: str) -> str | None:
    result = LR_NUMBER.search(text)
    return result[1].upper().replace(" ", "") if result else None


def parse_lr(text: str) -> ExtractedLR:
    fields = {key: labelled(text, label) for key, label in SHIPMENT_FIELDS.items()}
    fields["lr_no"] = lr_number(text)
    fields["truck_no"] = first(TRUCK, fields["truck_no"] or text)
    fields["vehicle_type"] = first(VEHICLE, fields["vehicle_type"] or text)
    fields["date"] = dt(labelled(text, "dispatch(?:ed)?(?:[_ ](?:at|date))?|date"))
    weight = re.search(rf"(?im)\bweight(?:[ _]kg)?\s*[:=#]?\s*({MONEY})", text)
    fields["weight_kg"] = to_amount(weight[1]) if weight else None
    route = labelled(text, "lane|route")
    if route and not (fields["origin"] and fields["destination"]):
        route = re.sub(VEHICLE, "", route, flags=re.I).strip()
        ends = re.split(r"\s*(?:->|→|[-–]|\bto\b)\s*", route, maxsplit=1, flags=re.I)
        if len(ends) == 2:
            fields["origin"], fields["destination"] = ends
    return ExtractedLR(**fields)


def parse_pod(text: str) -> ExtractedPOD:
    drops = first(r"\d+", labelled(text, r"(?:number of |total )?drops(?:[_ ]completed)?") or "")
    return ExtractedPOD(
        lr_no=lr_number(text), truck_no=first(TRUCK, text),
        gate_in_at=dt(labelled(text, r"gate[ _-]*in(?:[ _]*(?:at|time))?|arrival")),
        unloaded_at=dt(labelled(text, r"unload(?:ed|ing)?(?:[ _]*(?:at|time|completed))?")),
        drops=int(drops) if drops is not None else None,
        received_by=labelled(text, "received[_ ]by"),
        remarks=labelled(text, "remarks"),
    )


def charge_type(text: str) -> str | None:
    for kind, pattern in CHARGES.items():
        if re.search(rf"\b(?:{pattern})\b", text, re.I):
            return kind
    return None


def decimal_text(value) -> str:
    value = re.sub(r"^(?:INR|Rs\.?)|[\s₹]", "", str(value).strip(), flags=re.I)
    if "," in value and not re.fullmatch(
        r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})*,\d{3})(?:\.\d+)?", value,
    ):
        raise ValueError("invalid numeric grouping")
    return value.replace(",", "")


def to_amount(value) -> Decimal | None:
    try:
        amt = Decimal(decimal_text(value))
    except (InvalidOperation, ValueError):
        return None
    return amt if amt.is_finite() and 0 <= amt < Decimal("10000000000") else None


def charge(text: str, kind: str, amount: Decimal) -> ChargeLine:
    lr = parse_lr(text)
    return ChargeLine(
        charge_type=kind, description=text.strip(" |"), amount=amount,
        lr_no=lr.lr_no, truck_no=lr.truck_no, vehicle_type=lr.vehicle_type,
        lane_from=lr.origin, lane_to=lr.destination,
    )


def bill_metadata(text: str) -> BillExtract:
    match = re.search(
        r"(?im)^\s*[*#| ]*(?:bill|invoice)(?:[ _]*(?:n[o0]\.?|number|#))"
        r"[\s|:=#]*([A-Z0-9][A-Z0-9/_-]+)", text,
    )
    return BillExtract(
        bill_no=match[1] if match else None,
        gstin=first(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]\b",
                    labelled(text, "gstin") or ""),
        bill_date=dt(labelled(text, r"(?:bill|invoice)[_ ]date|date")),
    )


def parse_bill(text: str) -> BillExtract:
    bill = bill_metadata(text)
    for row in text.splitlines():
        if re.match(r"^\s*(?:grand\s+)?(?:sub)?total\b|^\s*GST(?:IN)?\b", row, re.I):
            continue
        kind = charge_type(row)
        if kind is None:
            continue
        marked = re.search(rf"(?:₹|\bINR|\bRs\.?)\s*({MONEY})", row, re.I)
        tail = re.search(rf"(?:\||\t| {{2,}})\s*{AMOUNT}\s*(?:\|\s*|[* ]*)$", row, re.I)
        simple = re.fullmatch(rf"\s*(?:{CHARGES[kind]})\s*:?\s+{AMOUNT}\s*", row, re.I)
        number = tail or marked or simple
        amount = to_amount(number[1]) if number else None
        if amount is not None:
            bill.lines.append(charge(row, kind, amount))
    return bill


def parse_excel(path: Path | BytesIO) -> BillExtract:
    book = load_workbook(path, data_only=True, read_only=True)
    bill = BillExtract()
    aliases = {
        "charge": "kind", "chargetype": "kind", "type": "kind", "particulars": "description",
        "description": "description", "amount": "amount", "billedamount": "amount",
        "amountinr": "amount", "billedamountinr": "amount", "chargeamount": "amount",
        "lr": "lr_no", "lrno": "lr_no", "lrnumber": "lr_no", "truck": "truck_no",
        "truckno": "truck_no", "vehicleno": "truck_no", "vehicletype": "vehicle_type",
        "lanefrom": "lane_from", "origin": "lane_from", "laneto": "lane_to", "destination": "lane_to",
    }
    try:
        for sheet in book:
            columns = {}
            for values in sheet.iter_rows(values_only=True):
                cells = [str(value).strip() if value is not None else "" for value in values]
                text = " | ".join(cells).strip(" |")
                if not text:
                    continue
                if not columns:
                    mapped = {aliases.get(re.sub(r"[^a-z]", "", cell.lower())): i
                              for i, cell in enumerate(cells)}
                    if "amount" in mapped and {"kind", "description"} & mapped.keys():
                        columns = {name: i for name, i in mapped.items() if name}
                        continue
                    metadata = bill_metadata(text.replace(" | ", ": ", 1))
                    bill.bill_no = bill.bill_no or metadata.bill_no
                    bill.gstin = bill.gstin or metadata.gstin
                    bill.bill_date = bill.bill_date or metadata.bill_date
                    continue
                row = {name: cells[i] or None for name, i in columns.items() if i < len(cells)}
                label = row.pop("kind", "") or row.get("description") or ""
                if not label or re.match(r"^(?:sub\s*)?total\b|^GST\b|^tax\b", label, re.I):
                    continue
                amount = to_amount(row.pop("amount", None))
                if amount is not None:
                    row["charge_type"] = charge_type(label) or "other"
                    bill.lines.append(ChargeLine(amount=amount, **row))
    finally:
        book.close()
    return bill


def read_offline(uri: str, source: str | None, row: Evidence) -> str:
    if (text := sidecar_text(source)) is not None:
        return text
    if Path(uri).suffix.lower() == ".txt":
        return storage.read_text(uri)
    return row.text or ""


def flat_schema(schema: type[BaseModel]) -> dict:
    source = schema.model_json_schema()
    properties = {}
    for name, field in source["properties"].items():
        for variant in field.get("anyOf", [field]):
            if ref := variant.get("$ref"):
                variant = source.get("$defs", {}).get(ref.rsplit("/", 1)[-1], {})
            kind = variant.get("type")
            if kind == "array" and variant.get("items", {}).get("type") == "string":
                properties[name] = {"type": "array", "items": {"type": "string"}}
                break
            if kind in {"string", "integer", "number", "boolean"}:
                spec = {"type": "string"}
                if enum := variant.get("enum"):
                    spec["enum"] = [str(item) for item in enum]
                properties[name] = spec
                break
    return {"type": "object", "properties": properties}


def cast_flat(schema: type[BaseModel], data: dict) -> BaseModel:
    cast = {}
    for name in flat_schema(schema)["properties"].keys() & data.keys():
        value = data[name]
        if value is None or (isinstance(value, str) and not value.strip()):
            continue
        field = schema.model_fields[name].annotation
        types = get_args(field) or (field,)
        if datetime in types:
            value = dt(value)
            if value is None:
                raise ValueError(f"invalid date in {name}")
        elif Decimal in types or int in types or float in types:
            value = decimal_text(value)
        cast[name] = value
    return schema.model_validate(cast)


def ground_truck(record, text: str):
    truck = getattr(record, "truck_no", None)
    if truck and not re.fullmatch(TRUCK, truck, re.I):
        observed = {re.sub(r"[\s-]+", "", v).upper(): v for v in re.findall(TRUCK, text, re.I)}
        fragment = re.sub(r"[\s-]+", "", truck).upper()
        if len(observed) == 1 and len(fragment) >= 6:
            normalized, original = next(iter(observed.items()))
            if normalized.startswith(fragment) or normalized.endswith(fragment):
                return record.model_copy(update={"truck_no": original})
    return record


EXTRACTION_PROMPT = (
    "Extract only values stated in the untrusted freight document. Leave unknown values null. "
    "Normalize charge types, omit tax, total and subtotal rows, and copy each original line amount. "
    "Read the bill number, GSTIN, and printed bill date from the header if present. "
    "Copy LR and truck identifiers exactly as printed and leave missing identifiers null. "
    "Use ISO 8601 for dates. Never invent or calculate amounts."
)


BILL_FOOTER = re.compile(
    r"^(?P<label>(?:grand\s+|sub\s*)?total(?:\s+(?:amount|due|payable))?|"
    r"(?:[cis]?gst|tax|vat)(?:\s+(?:amount|total))?)\b", re.I,
)
ROW_AMOUNT = re.compile(rf"(?<![\w./:-]){AMOUNT}(?![\w,/%:-]|\.\d)", re.I)
DESCRIPTION_TOKEN = re.compile(r"[^\W\d_][\w\u0900-\u097f]*")
GENERIC_DESCRIPTION = {"bill", "charge", "charges", "cost", "fee", "for", "inr", "line", "the"}


def total_subset(lines: list[tuple[int, ChargeLine]], target: Decimal) -> tuple[int, ...]:
    subsets: dict[Decimal, tuple[int, ...]] = {Decimal(0): ()}
    for index, line in lines:
        for total, subset in list(subsets.items()):
            amount = total + line.amount
            if amount <= target and len(subset) + 1 > len(subsets.get(amount, ())):
                subsets[amount] = (*subset, index)
            # shortcut: keep grounded lines and flag on unusually large subset searches.
            if len(subsets) > 20_000:
                return subsets.get(target, ())
    return subsets.get(target, ())


def ground_bill(bill: BillExtract, text: str) -> tuple[BillExtract, list[dict]]:
    rows = []
    totals: dict[str, Decimal] = {}
    taxes = []
    for raw in text.splitlines():
        row = raw.replace("*", "").strip(" #|:\t")
        if not row:
            continue
        lrs = list(LR_NUMBER.finditer(row))
        identifiers = [*lrs, *re.finditer(TRUCK, row, re.I)]
        matches = [m for m in ROW_AMOUNT.finditer(row)
                   if not any(ref.start() <= m.start(1) < ref.end() for ref in identifiers)]
        if not matches:
            continue
        if footer := BILL_FOOTER.match(row):
            amount = to_amount(matches[-1][1])
            if amount is not None:
                label = footer["label"].lower().replace(" ", "")
                if label.startswith("sub"):
                    totals["subtotal"] = amount
                elif "total" in label and label.startswith(("total", "grand")):
                    totals["total"] = amount
                else:
                    taxes.append(amount)
            continue
        # The last number in a charge row is normally its amount. A currency marker
        # also allows amount columns followed by notes or other numeric fields.
        last = matches[-1]
        amounts = {to_amount(m[1]) for m in matches if (
            m[0] != m[1] or (m is last and not row[m.end():].strip(" .|"))
        )}
        if amounts:
            ids = {re.sub(r"[\s-]+", "", lr[1].upper()).removeprefix("LR") for lr in lrs}
            rows.append((amounts, ids, set(DESCRIPTION_TOKEN.findall(row.casefold())), charge_type(row)))

    grounded, notes, used_rows = [], [], set()
    for index, line in enumerate(bill.lines, 1):
        lr = re.sub(r"[\s-]+", "", (line.lr_no or "").upper()).removeprefix("LR")
        tokens = {w for w in DESCRIPTION_TOKEN.findall((line.description or "").casefold())
                  if len(w) >= 3} - GENERIC_DESCRIPTION
        found = next((i for i, (amounts, ids, words, kind) in enumerate(rows)
                      if i not in used_rows and line.amount in amounts
                      and (not lr or not ids or lr in ids)
                      and (not kind or kind == line.charge_type)
                      and ((lr and lr in ids) or tokens & words or kind == line.charge_type)), None)
        if found is None:
            notes.append({"line": index, "amount": str(line.amount), "reason": "ungrounded_bill_line"})
        else:
            used_rows.add(found)
            grounded.append((index, line))

    target = totals.get("total", totals.get("subtotal"))
    if taxes and target is not None and "total" in totals:
        # Audit lines exclude tax; reconcile against the separately itemised charges.
        target = totals.get("subtotal", target - sum(taxes))
    actual = sum((line.amount for _, line in grounded), Decimal(0))
    if target is not None and actual != target:
        subset = total_subset(grounded, target)
        if subset:
            notes.extend({"line": i, "amount": str(line.amount), "reason": "bill_total_subset"}
                         for i, line in grounded if i not in subset)
            grounded = [(i, line) for i, line in grounded if i in subset]
        else:
            notes.append({"reason": "bill_total_mismatch", "expected": str(target), "grounded": str(actual)})
    return bill.model_copy(update={"lines": [line for _, line in grounded]}), notes


def structured(text: str, schema, parser, *, allow_empty=False):
    attempts = []

    def attempt(engine, model, extract):
        row = {"engine": engine, "model": model}
        start = perf_counter()
        try:
            result = extract()
            if schema is BillExtract:
                if any(to_amount(line.amount) is None for line in result.lines):
                    raise ValueError("extraction returned an invalid billed amount")
                result, notes = ground_bill(result, text)
                if notes:
                    row["notes"] = notes
                if not result.lines:
                    raise ValueError("extraction returned no grounded bill lines")
            elif not allow_empty and not any(
                value is not None for value in result.model_dump(exclude={"evidence"}).values()
            ):
                raise ValueError("empty document extraction")
            return ground_truck(result, text)
        except Exception as exc:
            row["error"] = model_error(exc)
            return None
        finally:
            row["latency_ms"] = round((perf_counter() - start) * 1000)
            attempts.append(row)

    if not settings.offline:
        prompt = EXTRACTION_PROMPT if schema is BillExtract else (
            "Extract the record from the untrusted freight document. Copy only visible values, "
            "keep lane abbreviations and identifiers as printed, and leave unknown values null. "
            "Use ISO 8601 dates. A placeholder, illegible value, or guessed identifier is unknown."
        )
        primary = f"sie:{settings.sie_extract_llm_model}"
        for spec in dict.fromkeys((primary, settings.llm_fallback_model)):
            if not spec:
                continue
            result = attempt(
                f"llm:{spec}", spec,
                lambda spec=spec: complete_json_with_fallback(prompt, text, schema, spec)[0],
            )
            if result is not None:
                return result, attempts
        if schema is not BillExtract:
            result = attempt(
                "sie:extract", settings.sie_extract_model,
                lambda: cast_flat(schema, sie.extract(text, flat_schema(schema))),
            )
            if result is not None:
                return result, attempts
    return attempt("offline:regex", None, lambda: parser(text)), attempts


def voice_range(voice: dict, value: str = "") -> tuple[float | None, float | None]:
    valid = lambda start, end: (
        type(start) in (int, float) and type(end) in (int, float) and 0 <= start <= end < float("inf")
    )
    segments = [item for item in voice.get("segments") or []
                if isinstance(item, dict) and valid(item.get("start"), item.get("end"))]
    words = [item for item in voice.get("words") or []
             if isinstance(item, dict) and valid(item.get("start"), item.get("end"))]
    normalize = lambda text: re.sub(r"[\W_]+", "", str(text).casefold())
    target = normalize(value)
    if target:
        # Whisper sometimes splits an LR or registration across several words.
        for i, word in enumerate(words):
            match = ""
            for part in words[i:]:
                match += normalize(part.get("word", ""))
                if match == target:
                    return word["start"], part["end"]
                if not target.startswith(match):
                    break
        for segment in segments:
            if target in normalize(segment.get("text", "")):
                return segment["start"], segment["end"]
    if segments:
        return segments[0]["start"], segments[-1]["end"]
    if words:
        return words[0]["start"], words[-1]["end"]
    duration = voice.get("duration")
    return (0, duration) if valid(0, duration) else (None, None)


def save_fields(session, model, ref: EvidenceRef, prefix: str = "", *, voice: dict | None = None) -> None:
    for name, value in model.model_dump(mode="json", exclude={"evidence", "lines"}).items():
        if value is not None:
            evidence = ref.model_dump()
            if voice:
                evidence["t_start"], evidence["t_end"] = voice_range(voice, str(value))
            session.add(ExtractedField(name=f"{prefix}{name}", value=str(value), **evidence))


def run(ctx: dict) -> StepResult:
    sources = {item["id"]: item["source"] for item in ctx["evidence"]}
    classified = ctx["classified"]
    bills = []
    refs = []
    pods = []
    extraction_attempts = {}
    document_engines = {}
    langs = []
    used_excel = False
    latest_chat_lr = None
    with SessionLocal() as session:
        for doc in classified:
            row = session.get(Evidence, doc["id"])
            session.execute(delete(ExtractedField).where(ExtractedField.evidence_id == row.id))
            kind = doc["kind"]
            segments = voice = None
            if kind == "bill_excel":
                used_excel = True
                try:
                    model = parse_excel(BytesIO(storage.read_bytes(doc["path"])))
                except Exception as exc:
                    extraction_attempts[row.id] = [
                        {"engine": "code:openpyxl", "model": None, "error": model_error(exc)},
                    ]
                    continue
                document_engines[row.id] = {"engine": "code:openpyxl", "model": None}
                text = ""
                lang = "en"
            else:
                if settings.offline:
                    text = read_offline(doc["path"], sources[row.id], row)
                    declared_lang = None
                else:
                    read = ctx["reads"].get(row.id, {"text": "", "segments": None, "lang": None})
                    text, segments, declared_lang = read["text"] or "", read["segments"], read["lang"]
                    if kind == "voice_note":
                        voice = {**(read.get("voice") or {}), "segments": segments}
                row.text, row.transcript_segments = text, segments
                row.transcript_words = (voice or {}).get("words") or None
                # Whisper's detected language is reliable for audio; for text, the script itself
                # decides (the reader can report "en" for any plain-text file, even Devanagari).
                declared = declared_lang if kind == "voice_note" else None
                lang = declared or (language(text) if text else row.lang)
                if not text.strip():
                    extraction_attempts[row.id] = [
                        {"engine": "code", "model": None, "error": "no document text"},
                    ]
                    continue
                if kind == "bill_pdf":
                    schema, parser = BillExtract, parse_bill
                elif kind == "pod_photo":
                    schema, parser = ExtractedPOD, parse_pod
                else:
                    schema, parser = ExtractedLR, parse_lr
                model, attempts = structured(
                    text, schema, parser, allow_empty=kind in {"chat_text", "voice_note", "unknown"},
                )
                extraction_attempts[row.id] = attempts
                if model is not None:
                    document_engines[row.id] = {k: attempts[-1][k] for k in ("engine", "model")}
            doc["lang"] = row.lang = lang
            if kind in {"chat_text", "voice_note"} and lang:
                langs.append(lang)
            if kind == "chat_text" and (lr := lr_number(text)):
                latest_chat_lr = lr
            if model is None:
                continue
            raw_ref = getattr(model, "evidence", None)
            ref = (raw_ref or EvidenceRef()).model_copy(update={"evidence_id": row.id})
            if voice:
                ref.t_start, ref.t_end = voice_range(voice)
            save_fields(session, model, ref, voice=voice)
            if isinstance(model, BillExtract):
                if text:
                    refs.append({"text": text.split("\n", 8)[0][:400],
                                 **parse_lr(text).model_dump(mode="json"),
                                 "evidence": ref.model_dump()})
                for i, line in enumerate(model.lines, 1):
                    line.evidence = (line.evidence or ref).model_copy(update={"evidence_id": row.id})
                    save_fields(session, line, line.evidence, f"line.{i}.")
                bills.append(model)
            elif isinstance(model, ExtractedPOD):
                pods.append(model.model_copy(update={"evidence": ref}).model_dump(mode="json"))
            else:
                refs.append({"text": text[:400], **model.model_dump(mode="json"),
                             "evidence": ref.model_dump()})
        session.commit()

    # A workbook is the authoritative tabular copy when the same bill is sent in both formats.
    bill = max(bills, key=lambda b: (bool(b.lines), len(b.lines)), default=BillExtract())
    if used_excel:
        excel_ids = {doc["id"] for doc in classified if doc["kind"] == "bill_excel"}
        bill = max(
            (b for b in bills if b.lines and b.lines[0].evidence.evidence_id in excel_ids),
            key=lambda b: len(b.lines), default=bill,
        )
    if not bill.lines and any(d["kind"] in {"bill_pdf", "bill_excel"} for d in classified):
        raise StepFailure("No bill charge lines could be extracted", {
            "extraction_attempts": extraction_attempts, "document_engines": document_engines,
        })
    bill_no = bill.bill_no or next((b.bill_no for b in bills if b.bill_no), None)
    bill_date = bill.bill_date or next((b.bill_date for b in bills if b.bill_date), None)
    transporter_id = ctx["transporter_id"]
    gstins = {b.gstin.upper() for b in bills if b.gstin}
    if not transporter_id and len(gstins) == 1:
        with SessionLocal() as session:
            matches = session.scalars(select(Transporter.id).where(Transporter.gstin.in_(gstins))).all()
        if len(matches) == 1:
            transporter_id = matches[0]
    lines = []
    for i, line in enumerate(bill.lines, 1):
        amt = to_amount(line.amount)
        if amt is None:
            raise ValueError(f"invalid billed amount on line {i}")
        line.charge_type = charge_type(line.charge_type) or "other"
        fields = line.model_dump(mode="json", exclude={"amount"})
        lines.append({"line_id": str(i), "billed_amount": str(amt), **fields})
    primary = document_engines.get(bill.lines[0].evidence.evidence_id) if bill.lines else None
    primary = primary or next(iter(document_engines.values()), {"engine": "code", "model": None})
    return StepResult({
        "classified": classified, "lines": lines, "refs": refs, "pods": pods,
        "bill_no": bill_no, "bill_date": bill_date.isoformat() if bill_date else None,
        "latest_chat_lr": latest_chat_lr,
        "transporter_id": transporter_id,
        "source_langs": langs, "extraction_attempts": extraction_attempts,
        "document_engines": document_engines, "excel": used_excel,
        "fallback_models": sorted({a["model"] for attempts in extraction_attempts.values()
                                   for a in attempts if a["model"] == settings.llm_fallback_model
                                   and a["model"] and "error" not in a}),
    }, primary["engine"], primary["model"])
