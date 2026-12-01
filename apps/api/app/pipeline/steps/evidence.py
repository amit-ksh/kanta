"""Render the facts used by an audit decision and check model-written references."""

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from unicodedata import decimal

from app.pipeline.steps.extract import IST, decimal_text, dt

# Keep connected identifiers intact, and compare dates, currency and durations by value.
TOKEN = re.compile(r"[+-]?[^\W_]+(?:[./:_-][^\W_]+|(?<=\d),(?=\d)\d+)*")
NUMBER = r"[+-]?\d+(?:,\d+)*(?:\.\d+)?"
CURRENCY = re.compile(rf"(?:(?:₹|\bINR\b|\bRs\.?)\s*({NUMBER})|({NUMBER})\s+rupees?\b)", re.I)
HOURS = re.compile(rf"(?<![\w./:-])({NUMBER})\s*(?:h(?:ours?)?\b|घंटे|घंटा)", re.I)
DATE_TIME = re.compile(
    r"(?<![\w/])(?:\d{4}-\d{2}-\d{2}|\d{1,2}[/\-]\d{1,2}[/\-]\d{4})"
    r"(?:[ T](?:at\s+)?\d{2}:\d{2}(?::\d{2})?(?:[+-]\d{2}:?\d{2}|Z)?)?(?![\w/])",
    re.I,
)
LR_ID = re.compile(
    r"\b(?i:LR)(?:\s*[:#-]\s*|\s+)(?:(?i:LR)[ -]?)?"
    r"([A-Z0-9][A-Z0-9_/-]*\d[A-Z0-9_/-]*|\d|[A-Z]{2,})\b",
    re.I,
)
TAGGED_ID = re.compile(r"(?i:\b(?:rate code|bill no\.?)\s*[:#]?\s+)([A-Z][A-Z0-9_/-]+)\b")


def number_value(value: str) -> Decimal | str:
    try:
        return Decimal(decimal_text(value))
    except (InvalidOperation, ValueError):
        return value


def fact_references(text: str) -> set[tuple[str, Decimal | str]]:
    text = "".join(str(decimal(char)) if char.isdecimal() else char for char in text)
    references = set()
    for pattern, label in ((DATE_TIME, "date"), (CURRENCY, "amount"), (HOURS, "hours"), (LR_ID, "lr")):
        for found in pattern.finditer(text):
            token = next((part for part in found.groups() if part), found[0])
            if label == "date":
                stamp = dt(token.replace(" at ", " ")) if ":" in token else dt(token)
                value = stamp.astimezone(IST).isoformat() if stamp else token
                # A date without a time carries less information than a timestamp.
                if ":" not in token and stamp:
                    value = stamp.date().isoformat()
            elif label == "lr":
                if not (token.isupper() or any(char.isdecimal() for char in token)):
                    continue
                value = token.upper()
            else:
                value = number_value(token)
            references.add((label, value))
        text = pattern.sub(
            lambda m, label=label: " " if label != "lr" or m[1].isupper() or any(c.isdecimal() for c in m[1])
            else m[0],
            text,
        )
    references.update(("reference", token.upper()) for token in TAGGED_ID.findall(text))
    for token in TOKEN.findall(text):
        if re.fullmatch(NUMBER, token):
            references.add(("number", number_value(token)))
        elif any(char.isdecimal() for char in token) or (
            token.isupper() and any(char in token for char in "-_/")
        ):
            references.add(("reference", token.upper()))
    return references


def preserves_facts(text: str, source: str) -> bool:
    return bool(text.strip()) and fact_references(text) == fact_references(source)


def money(value) -> str:
    return f"₹{Decimal(value):,.2f}"


def clock_time(value: str) -> str:
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo:
        stamp = stamp.astimezone(IST)
    return stamp.strftime("%d/%m/%Y %H:%M")


def rule_evidence(rule: dict, row: dict, *, hindi: bool = False) -> str:
    facts = rule["facts"]
    if rule["rule_id"] == "R-RATE-01":
        billed, rate = money(facts["billed"]), money(facts["contract_rate"])
        if hindi:
            return f"बिल में भाड़ा {billed} है और अनुबंध की दर {rate} है।"
        return f"Freight billed at {billed} against a contract rate of {rate}."
    if rule["rule_id"] == "R-DUP-02":
        lr = facts.get("lr_no") or row.get("lr_no")
        if rule["passed"]:
            if not lr:
                return "No prior charge was identified for this line."
            return f"No prior charge of this type was found for LR {lr}."
        bill = facts.get("previous_bill")
        charge = row.get("charge_type", "").replace("_", " ")
        prior = facts.get("previous_amount")
        if hindi:
            on_bill = f" बिल {bill} में" if bill else ""
            subject = f"एलआर {lr} का यह शुल्क" if lr else "यह शुल्क"
            return f"{subject} पहले{on_bill} शामिल किया जा चुका है।"
        subject = f"LR {lr} {charge}".strip() if lr else "This charge"
        amount = f" ({money(prior)})" if prior is not None else ""
        return f"{subject}{amount} was already billed{f' on {bill}' if bill else ''}."
    if rule["rule_id"] == "R-DET-01":
        if facts.get("needs_evidence"):
            if hindi:
                return "कृपया गाड़ी के पहुँचने और माल उतरने का समय दिखाने वाला दस्तावेज़ भेजें।"
            return "The gate-in or unloading time is missing. Please send a record of both times."
        hours = format(Decimal(facts["hours_at_site"]).normalize(), "f")
        free = facts["free_hours"]
        allowed = Decimal(facts["allowed"])
        if hindi:
            if not allowed and Decimal(hours) <= free:
                return f"गाड़ी {hours} घंटे रुकी। अनुबंध के अनुसार {free} घंटे तक रुकने पर शुल्क नहीं लगता।"
            return f"गाड़ी {hours} घंटे रुकी। {free} घंटे की छूट के बाद मान्य शुल्क {money(allowed)} है।"
        times = ""
        if facts.get("gate_in_at") and facts.get("unloaded_at"):
            gate_in = clock_time(facts["gate_in_at"])
            unloaded = clock_time(facts["unloaded_at"])
            times = f"Gate-in {gate_in}, unloaded {unloaded}. "
        if not allowed and Decimal(hours) <= free:
            return f"{times}{hours} h on site, within the {free} h free time. Detention is not payable."
        return f"{times}{hours} h on site with {free} h free. The contract allows {money(allowed)}."
    if rule["rule_id"] == "R-DRP-01":
        drops, free = facts["drops"], facts["free_drops"]
        allowed = money(facts["allowed"])
        if hindi:
            return f"{drops} जगह माल उतरा। अनुबंध में {free} की छूट है। मान्य अतिरिक्त शुल्क {allowed} है।"
        rate = facts.get("extra_drop_rate")
        price = f" at {money(rate)} per extra drop" if rate is not None else ""
        billed = f" Billed {money(row['billed_amount'])}." if row.get("billed_amount") is not None else ""
        return f"{drops} drops, {free} included. The contract allows {allowed}{price}.{billed}"
    if rule["rule_id"] == "R-VEH-01":
        billed, actual = facts["billed_vehicle"], facts["actual_vehicle"]
        if rule["passed"]:
            return f"The billed vehicle type ({billed}) matches the shipment record."
        cap = facts.get("capped_to_actual_vehicle_rate")
        if hindi:
            detail = f" इस गाड़ी की अनुबंध दर {money(cap)} है।" if cap is not None else ""
            return f"बिल में {billed} गाड़ी दर्ज है और रिकॉर्ड में {actual}।{detail}"
        detail = f" The recorded vehicle's rate is {money(cap)}." if cap is not None else ""
        return f"The bill lists a {billed} vehicle. The shipment records a {actual} vehicle.{detail}"
    return ""


def match_evidence(row: dict) -> str:
    if not (code := row.get("rate_code")):
        return ""
    score = f" ({row['match_score']:.2f})" if row.get("match_score") is not None else ""
    if row.get("match_query"):
        return f"'{row['match_query']}' matched contract rate {code}{score}."
    if row.get("lr_no"):
        return f"LR {row['lr_no']} matched contract rate {code}{score}."
    return f"Matched contract rate {code}{score}."
