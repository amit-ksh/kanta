
import json
import logging
import re
from collections.abc import Iterable
from dataclasses import asdict
from decimal import Decimal

from pydantic import BaseModel
from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.enums import BillStatus, Verdict
from app.llm.registry import complete_json_with_fallback
from app.models import Transporter
from app.pipeline.runner import StepResult
from app.pipeline.steps.evidence import clock_time, money, rule_evidence
from app.public_link import make_token, public_url
from app.schemas.audit import AuditLine, AuditMessage, AuditResult
from app.senders import digits, sender_map
from app.sie.calls import model_error
from app.sie.client import sie

log = logging.getLogger(__name__)
ACCUSATION = re.compile(
    r"\b(?:fraud(?:ulent|ster)?|scam(?:mer)?|cheat(?:ed|er|ing)?|liar|stole|stealing|dishonest)\b"
    r"|धोख|चोरी|चोर|बेईमान|ठगी", re.I,
)
PAYMENT = re.compile(
    r"\b(?:paid|will\s+(?:pay|be paid|transfer|be transferred|credit|release)|"
    r"payment\s+(?:is\s+)?(?:confirmed|guaranteed|approved|released|sent)|"
    r"(?:amount|payment)\s+(?:has been|was)\s+(?:credited|transferred|processed)|"
    r"guarantee(?:d)?\s+payment|payment\s+(?:will|shall)|you\s+will\s+(?:receive|get))\b"
    r"|भुगतान\s+(?:हो\s+गया|कर\s+दिया|किया\s+जाएगा|होगा|पक्का|स्वीकृत\s+है)"
    r"|पैसे\s+(?:भेज|मिल)|(?:राशि|रुपये)\s+(?:भेज|मिल)|(?:भुगतान|पेमेंट).{0,20}करेंगे",
    re.I,
)
GSTIN = re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]\b", re.I)
PHONE = re.compile(r"(?<![\w.])(?:\+?91[\s-]*)?[6-9](?:[\s-]*\d){9}(?![\w.])")
ACCOUNT = re.compile(
    r"(?:\bbank\s+(?:a/c|account)|\baccount|\ba/c|खाता)\s*(?:no\.?|number|संख्या|नंबर)?"
    r"\s*[:=#-]?\s*(?:\d[\s-]*){8,17}\d\b", re.I,
)
LR_LABEL = re.compile(r"^LR (\S+)(?: · (\S+))?")
COURTESIES = {
    "hello", "hello,", "hello!", "hello.", "thank you", "thank you.", "thank you!",
    "thank you for sending the documents.", "thank you for sending the documents!",
    "नमस्ते", "नमस्ते।",
    "नमस्ते,", "नमस्कार", "नमस्कार,", "नमस्कार।", "धन्यवाद", "धन्यवाद।",
}


class Drafts(BaseModel):
    bodies: list[str]


def foreign_identifiers(session, transporter_id: str | None):
    parties = session.execute(select(Transporter.id, Transporter.phone, Transporter.gstin)).all()
    own = {v for party, *values in parties if party == transporter_id for v in values if v}
    return [v for party, *values in parties if party != transporter_id for v in values if v and v not in own]


def policy_reasons(
    body: str, status: BillStatus, expected: str | None = None, *,
    foreign: list[str] | None = None, sender: str = "", verdicts: list[Verdict] | None = None,
    recipient_gstin: str = "",
) -> list[str]:
    reasons = []
    if not body.strip():
        reasons.append("empty_message")
    if ACCUSATION.search(body):
        reasons.append("accusation")
    if status != BillStatus.APPROVED and PAYMENT.search(body):
        reasons.append("payment_before_approval")
    normalized = re.sub(r"[\s()+-]+", "", body).upper()
    if any(re.sub(r"[\s()+-]+", "", v).upper() in normalized for v in (foreign or [])):
        reasons.append("other_party_identifier")
    facts = [line.strip() for line in body.splitlines() if line.strip()]
    if expected:
        facts = [line for line in facts if line.casefold() not in COURTESIES]
        if facts != expected.splitlines():
            reasons.append("unverified_audit_facts")
    phone = re.sub(r"\D", "", sender)[-10:]
    if (any(g.upper() != recipient_gstin.upper() for g in GSTIN.findall(body))
            or any(re.sub(r"\D", "", p)[-10:] != phone for p in PHONE.findall(body))
            or ACCOUNT.search(body)):
        reasons.append("unverified_identifier")
    if verdicts:
        for number, actual in re.findall(r"\b(?:line|लाइन|पंक्ति)\s*(\d+)\s*[:=-]\s*(APPROVE|REDUCE|DISPUTE|HOLD|ASK)\b",
                                         body, re.I):
            index = int(number) - 1
            if not 0 <= index < len(verdicts) or Verdict(actual.upper()) != verdicts[index]:
                reasons.append("contradicting_verdict")
                break
    return reasons


def squash(value: str) -> str:
    """Normalise an identifier for comparison: drop / - space and other punctuation, ignore case."""
    return re.sub(r"[^0-9A-Za-zऀ-ॿ]", "", value).upper()


def _scalar_values(value):
    if isinstance(value, dict):
        for item in value.values():
            yield from _scalar_values(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _scalar_values(item)
    elif value is not None and not isinstance(value, bool):
        yield value


def _amount_forms(value) -> list[str]:
    try:
        amount = Decimal(str(value))
    except Exception:
        return []
    return [str(amount), f"{amount:.2f}", money(amount), f"{amount:,.2f}"]


def allowed_identifiers(
    audit: AuditResult, rows: dict[str, dict] | None = None, *, extra: Iterable[str] = (),
) -> set[str]:
    """Identifiers that legitimately appear in this message, normalised with squash().

    Built from the audit itself (bill no., LR and truck numbers, rate codes, amounts, dates) plus
    explicit extras (the recipient's own phone/GSTIN, our company, the public link). A PII hit on
    anything else still blocks the message.
    """
    values: list[str] = [audit.bill_no or "", *extra, settings.company_name, settings.company_gstin]
    for amount in (audit.total_billed, audit.total_payable):
        values.extend(_amount_forms(amount))
    for line in audit.lines:
        values.extend([line.lr_no or "", line.matched_shipment_lr or "",
                       line.matched_rate_line_code or "", f"Line {line.line_no}", f"मद {line.line_no}"])
        for amount in (line.billed_amount, line.payable_amount):
            if amount is not None:
                values.extend(_amount_forms(amount))
        for item in line.match_candidates:
            found = LR_LABEL.match(item.label)
            if found:
                values.extend(part for part in found.groups() if part)
    for row in (rows or {}).values():
        values.extend([row.get("lr_no") or "", row.get("rate_code") or ""])
        for rule in row.get("rules") or []:
            if rule.get("rule_id") == "R-DRP-01":
                facts = rule["facts"]
                values.extend([f"{facts['drops']} drops", f"{facts['free_drops']} included",
                               f"{facts['drops']} जगह", f"{facts['free_drops']} की छूट"])
        for raw in _scalar_values(row.get("rules") or []):
            text = str(raw)
            values.append(text)
            if re.match(r"\d{4}-\d{2}-\d{2}T", text):
                try:
                    values.append(clock_time(text))
                except ValueError:
                    pass
            values.extend(_amount_forms(text) if re.fullmatch(r"-?\d+(?:\.\d+)?", text) else [])
    return {key for value in values if (key := squash(str(value)))}


def pii_allowed(hit: str, allow: set[str]) -> bool:
    key = squash(hit)
    if not key:
        return False
    if key in allow:
        return True
    if len(key) >= 6 and any(key in item for item in allow if len(item) > len(key)):
        return True  # a fragment of an allowed identifier, e.g. part of the public link token
    rest = key
    for item in sorted((i for i in allow if len(i) >= 4), key=len, reverse=True):
        rest = rest.replace(item, "")
    return rest != key and not any(char.isdigit() for char in rest)


def guard(
    body: str, kind, lang, status: BillStatus, *, expected: str,
    foreign: list[str], sender: str, verdicts: list[Verdict], recipient_gstin: str = "",
    allow: Iterable[str] = (), templated: bool = False,
) -> AuditMessage:
    """Run policy + SIE guard + PII checks. `templated` marks a code-built message (no LLM free
    text): a lone `Controversial` verdict on it is overridden, since the guard model rates plain
    document requests as controversial. `Unsafe` and every other reason still block."""
    reasons = policy_reasons(body, status, expected, foreign=foreign, sender=sender,
                             verdicts=verdicts, recipient_gstin=recipient_gstin)
    allowed = {squash(item) for item in allow if squash(item)}
    if sender:
        allowed.add(squash(re.sub(r"\D", "", sender)[-10:]))
    if recipient_gstin:
        allowed.add(squash(recipient_gstin))
    if not settings.offline:
        try:
            result = sie.guard(
                body, payment_authorized=status == BillStatus.APPROVED,
            )
            if result.get("safe") is not True:
                reasons.extend(result.get("reasons") or ["sie_guard_rejected"])
        except Exception:
            log.warning("SIE guard unavailable")
            reasons.append("sie_guard_unavailable")
        try:
            entities = sie.pii(body)
            if not isinstance(entities, list):
                raise ValueError("invalid PII result")
            for entity in entities:
                label = entity["label"].lower()
                value = entity["text"].strip()
                if not value or value not in body:
                    raise ValueError("invalid PII span")
                if label in {"phone number", "gstin", "bank account number"}:
                    if label == "phone number" and sender and (
                        re.sub(r"\D", "", value)[-10:] == re.sub(r"\D", "", sender)[-10:]
                    ):
                        continue
                    if label == "gstin" and value.upper() == recipient_gstin.upper():
                        continue
                    if pii_allowed(value, allowed):
                        continue
                    reasons.append("sie_pii_identifier")
                    break
        except Exception:
            log.warning("SIE PII extraction unavailable")
            reasons.append("sie_pii_unavailable")
    reasons = list(dict.fromkeys(reasons))
    override = None
    if templated and reasons == ["guard_controversial"]:
        reasons, override = [], "templated_request"
    return AuditMessage(
        lang=lang, body=body, kind=kind, guard_passed=not reasons, guard_reasons=reasons,
        needs_review=reasons == ["guard_controversial"], guard_override=override,
    )


GREETINGS = {"hello,", "नमस्ते,"}


def is_templated(body: str, expected: str) -> bool:
    """True when the body is the code-built template, optionally with a lone greeting line."""
    lines = body.strip().splitlines()
    if lines and lines[0].strip().lower() in GREETINGS:
        lines = lines[1:]
    return "\n".join(lines).strip() == expected.strip()


CHARGE_LABELS = {
    "freight": ("भाड़ा", "Freight"), "detention": ("डिटेंशन", "Detention"),
    "extra_drop": ("अतिरिक्त ड्रॉप", "Extra drop"), "loading": ("लोडिंग", "Loading"),
    "toll": ("टोल", "Toll"), "other": ("अन्य शुल्क", "Other charge"),
}
NUMBER_WORDS = {2: ("दो", "two"), 3: ("तीन", "three"), 4: ("चार", "four")}


def charge_label(line: AuditLine, hindi: bool) -> str:
    returning = bool(re.search(r"return|वापसी", line.description or "", re.I))
    if line.charge_type == "toll" and returning:
        return "वापसी टोल" if hindi else "Return toll"
    return CHARGE_LABELS.get(line.charge_type, CHARGE_LABELS["other"])[0 if hindi else 1]


def candidate_shipments(line: AuditLine) -> list[tuple[str, str]]:
    found: dict[str, str] = {}
    for item in line.match_candidates:
        match = LR_LABEL.match(item.label)
        if match:
            found.setdefault(match[1], match[2] or "")
    return list(found.items())[:4]


def candidate_question(line: AuditLine, hindi: bool) -> str | None:
    """Ask which of the shipments we found the charge belongs to, naming each LR."""
    found = candidate_shipments(line)
    if not found:
        return None
    options = [f"LR {lr}" for lr, _ in found]
    if len(options) == 1:
        joined = options[0]
    elif hindi:
        joined = f"{', '.join(options[:-1])} या {options[-1]}"
    else:
        joined = f"{', '.join(options[:-1])} or {options[-1]}"
    trucks = {truck for _, truck in found if truck}
    truck = next(iter(trucks)) if len(trucks) == 1 else None
    count = NUMBER_WORDS.get(len(found), (str(len(found)),) * 2)[0 if hindi else 1]
    if hindi:
        if truck and len(found) > 1:
            return f"गाड़ी {truck} के इस हफ़्ते {count} ट्रिप हैं: {joined}? कृपया सही LR बताएं।"
        return f"यह शुल्क किस LR का है: {joined}? कृपया सही LR बताएं।"
    if truck and len(found) > 1:
        return f"Truck {truck} made {count} trips this week: {joined}? Please tell us the correct LR."
    return f"Which LR is this charge for: {joined}? Please tell us the correct LR."


def neutral_reason(verdict: Verdict, lang: str) -> str:
    """Transporter-facing text that carries no internal detail (used after a manual override)."""
    hindi = lang == "hi"
    return {
        Verdict.APPROVE: "बिल राशि स्वीकार की गई है।" if hindi else "The billed amount is accepted.",
        Verdict.REDUCE: (
            "समीक्षा के बाद राशि कम की गई है।" if hindi else "The amount was reduced after review."
        ),
        Verdict.DISPUTE: "इस मद पर आपत्ति दर्ज है।" if hindi else "This charge is disputed.",
        Verdict.HOLD: "इस मद की राशि रोक पर है।" if hindi else "This charge is on hold.",
        Verdict.ASK: (
            "इस मद के लिए जानकारी चाहिए।" if hindi else "We need more information for this charge."
        ),
    }[verdict]


def compose(
    audit: AuditResult, rows: dict[str, dict], link: str | None = None, *, lang: str | None = None,
) -> tuple[list[tuple[str, str]], dict[int, str]]:
    """Template messages plus the transporter-facing reason for every line."""
    lang = lang or audit.reply_lang
    hindi = lang == "hi"
    billed, payable = money(audit.total_billed), money(audit.total_payable)
    if hindi:
        bill = f"बिल {audit.bill_no}" if audit.bill_no else "माल ढुलाई बिल"
        summary = [f"{bill} की जाँच। कुल बिल राशि {billed}।"]
        approval = f"प्रस्तावित देय राशि {payable} मंज़ूरी के लिए भेजी गई है।"
        pending = "देय राशि तय करने के लिए नीचे दी गई जानकारी चाहिए।"
        labels = {
            Verdict.REDUCE: "राशि कम की गई है।", Verdict.DISPUTE: "इस मद पर आपत्ति दर्ज है।",
            Verdict.HOLD: "राशि रोक पर है।", Verdict.ASK: "जानकारी चाहिए।",
        }
        closing = "कोई सवाल हो तो इसी नंबर पर जवाब दें।"
        link_line = "बिल की स्थिति देखें और दस्तावेज़ जोड़ें:"
        approved_reason = "बिल राशि अनुबंध और रिकॉर्ड के अनुसार है।"
    else:
        bill = f"Freight bill {audit.bill_no}" if audit.bill_no else "Freight bill"
        summary = [f"{bill} audit. Total billed {billed}."]
        approval = f"Proposed payable {payable} sent for approval."
        pending = "We need the information below to complete the audit and determine the amount."
        labels = {
            Verdict.REDUCE: "Reduced.", Verdict.DISPUTE: "Disputed.",
            Verdict.HOLD: "On hold.", Verdict.ASK: "Information needed.",
        }
        closing = "If you have any questions, please reply to this number."
        link_line = "View your bill status and add documents:"
        approved_reason = "The billed amount matches the contract and shipment records."
    if audit.lines:
        summary.append(pending if all(line.verdict == Verdict.ASK for line in audit.lines) else approval)
    else:
        summary.append("कृपया मदों वाला बिल भेजें।" if hindi else "Please send an itemised bill for audit.")

    questions = []
    line_reasons: dict[int, str] = {}
    for line in audit.lines:
        if line.verdict == Verdict.APPROVE:
            line_reasons[line.line_no] = approved_reason
            continue
        row = rows[str(line.line_no)]
        driving = [rule for rule in row["rules"] if rule["rule_id"] in line.rule_ids]
        reasons = [rule_evidence(rule, row, hindi=hindi) for rule in driving]
        number = f"मद {line.line_no}" if hindi else f"Line {line.line_no}"
        amount = money(line.billed_amount)
        question = ask = None
        if line.verdict == Verdict.ASK:
            if row["uncertain"]:
                reasons.insert(0, "सही खेप या अनुबंध दर की पुष्टि नहीं हो पाई।" if hindi else
                               "We could not confirm the shipment or contract rate.")
                named = candidate_question(line, hindi)
                if named:
                    question = f"{number} ({charge_label(line, hindi)} {amount}): {named}"
                    ask = named
                else:
                    ask = ("कृपया एलआर नंबर या संबंधित दस्तावेज़ भेजें।" if hindi else
                           "Please send the LR number or the supporting document.")
            else:
                ask = ("कृपया इस्तेमाल की गई गाड़ी का प्रकार दिखाने वाला दस्तावेज़ भेजें।" if hindi else
                       "Please send a document confirming the vehicle type used.")
            if question is None:
                label = "सवाल" if hindi else "Question"
                question = f"{label} ({number}): {ask}"
            questions.append(("question", question))
        if line.verdict == Verdict.REDUCE and line.payable_amount is not None:
            amount += f" → {money(line.payable_amount)}"
        summary.append(" ".join(filter(None, [
            f"{number} ({amount}) - {labels[line.verdict]}", *reasons,
        ])))
        line_reasons[line.line_no] = " ".join(filter(None, [*reasons, ask])) or neutral_reason(
            line.verdict, lang)
    summary.append(closing)
    if link:
        summary.append(f"{link_line} {link}")
    return [("summary", "\n".join(summary)), *questions], line_reasons


def templates(
    audit: AuditResult, rows: dict[str, dict], link: str | None = None,
) -> list[tuple[str, str]]:
    return compose(audit, rows, link)[0]


def approval_message(audit: AuditResult, foreign: list[str], sender: str) -> AuditMessage:
    lang = audit.reply_lang
    payable = money(audit.total_payable)
    zero = audit.total_payable <= 0
    if lang == "hi":
        bill = f"बिल {audit.bill_no}" if audit.bill_no else "आपके माल ढुलाई बिल"
        if zero:
            body = f"{bill} की समीक्षा हो गई है। सूचीबद्ध मदों के लिए कोई राशि देय नहीं है।"
        else:
            body = f"{bill} के लिए {payable} का भुगतान स्वीकृत है।"
    else:
        bill = f"freight bill {audit.bill_no}" if audit.bill_no else "your freight bill"
        if zero:
            body = f"Your {bill} has been reviewed. Nothing is payable for the listed lines."
        else:
            body = f"Payment of {payable} for {bill} is approved."
    return guard(body, "summary", lang, BillStatus.APPROVED, expected=body, foreign=foreign,
                 sender=sender, verdicts=[line.verdict for line in audit.lines],
                 allow=allowed_identifiers(audit), templated=True)


def reply_language(source_langs: list[str], preferred: str | None) -> str:
    """The sender's own language in this bill: the latest text or voice note decides."""
    if source_langs:
        return "hi" if source_langs[-1] in {"hi", "mixed"} else "en"
    return "hi" if preferred == "hi" else "en"


def run(ctx: dict) -> StepResult:
    decisions = {d["line_id"]: d for d in ctx["decisions"]}
    rules = {r["line_id"]: r for r in ctx["rule_results"]}
    lines = []
    for line in ctx["lines"]:
        key = line["line_id"]
        match, decision, rule = ctx["matches"][key], decisions[key], rules[key]
        verdict = Verdict(decision["verdict"])
        evidence = [e for e in [line.get("evidence"), *match["evidence"]] if e]
        lines.append(AuditLine(
            line_no=int(key), charge_type=line["charge_type"], description=line["description"],
            lr_no=line["lr_no"] or match["lr_no"], billed_amount=Decimal(rule["billed_amount"]),
            payable_amount=None if verdict == Verdict.ASK else Decimal(rule["payable_amount"]),
            verdict=verdict, rule_ids=decision["rule_ids"], matched_shipment_lr=match["lr_no"],
            matched_rate_line_code=match["rate_code"], match_score=match["score"],
            match_band=match["band"], match_candidates=match["candidates"],
            explanation=decision["explanation"],
            evidence=[json.loads(raw) for raw in dict.fromkeys(json.dumps(e) for e in evidence)],
        ))
    transporter_id = ctx["transporter_id"]
    matched = {m["transporter_id"] for m in ctx["matches"].values() if m["transporter_id"]}
    if not transporter_id and len(matched) == 1:
        transporter_id = next(iter(matched))
    with SessionLocal() as session:
        transporter = session.get(Transporter, transporter_id) if transporter_id else None
        foreign = foreign_identifiers(session, transporter_id)
    sender = ctx["sender"]
    own_gstin = (
        transporter.gstin or "" if transporter and sender
        and (digits(transporter.phone) == digits(sender) or sender_map().get(digits(sender)) in {
            transporter.code, transporter.id}) else ""
    )
    reply_lang = reply_language(ctx["source_langs"], transporter.preferred_lang if transporter else None)
    audit = AuditResult(
        bill_no=ctx["bill_no"], transporter_name=transporter.name if transporter else None,
        reply_lang=reply_lang, documents=ctx["classified"], lines=lines,
        total_billed=sum((line.billed_amount for line in lines), Decimal("0.00")),
        total_payable=sum((line.payable_amount for line in lines if line.payable_amount is not None),
                          Decimal("0.00")),
        open_questions=sum(line.verdict == Verdict.ASK for line in lines),
        run_id=ctx["run_id"],
    )
    sender_words = " ".join(str(ref.get("text") or "") for ref in ctx["refs"])
    if re.search(r"return\s+toll|वापसी\s+टोल", sender_words, re.I):
        for line in audit.lines:  # the sender called it a return toll; the bill line just says toll
            if line.charge_type == "toll" and not line.description:
                line.description = "Return toll"
    link = public_url(ctx["bill_id"]) if ctx.get("bill_id") else None
    drafts, line_reasons = compose(audit, rules, link)
    other_lang = "en" if reply_lang == "hi" else "hi"
    _, other_reasons = compose(audit, rules, lang=other_lang)
    reasons = {reply_lang: line_reasons, other_lang: other_reasons}
    for line in audit.lines:
        line.transporter_reason = line_reasons[line.line_no]
        line.reason_en = reasons["en"][line.line_no]
        line.reason_hi = reasons["hi"][line.line_no]
    allow = allowed_identifiers(audit, rules, extra=[
        link or "", make_token(ctx["bill_id"]) if ctx.get("bill_id") else "", ctx.get("bill_id") or "",
        sender, transporter.gstin or "" if own_gstin else "",
    ])
    expected_bodies = [body for _, body in drafts]
    bodies = expected_bodies
    usage = model = None
    reply_errors = {}
    draft_models = [None] * len(drafts)
    verdicts = [line.verdict for line in lines]
    if not settings.offline:
        try:
            response, usage, used = complete_json_with_fallback(
                "Return one body per input draft, in the same order. Copy each draft verbatim "
                "including its line breaks, punctuation and any link. You may prepend a separate "
                "line containing only Hello, for English or नमस्ते, for Hindi. "
                "Do not add headings, Markdown, amounts or promises.",
                json.dumps(expected_bodies, ensure_ascii=False), Drafts,
                settings.llm_reply_model, settings.llm_fallback_model,
            )
            if len(response.bodies) == len(bodies):
                bodies = expected_bodies.copy()
                for i, (body, expected) in enumerate(zip(response.bodies, expected_bodies, strict=True)):
                    if reply_lang == "hi" and body.startswith("नमसते,\n"):
                        body = "नमस्ते,\n" + body.removeprefix("नमसते,\n")
                    failures = policy_reasons(
                        body, BillStatus.DRAFT, expected, foreign=foreign,
                        sender=sender, verdicts=verdicts, recipient_gstin=own_gstin,
                    )
                    if failures:
                        reply_errors[f"draft_{i + 1}"] = failures
                    else:
                        bodies[i], draft_models[i], model = body, used, used
            else:
                reply_errors["draft"] = "reply model returned a different number of messages"
        except Exception as exc:
            reply_errors["draft"] = model_error(exc)
    if link:  # the public link is always the last line of the summary
        lines = bodies[0].splitlines()
        at = [i for i, text in enumerate(lines) if link in text]
        if at and at[-1] != len(lines) - 1:
            lines.append(lines.pop(at[-1]))
            bodies = ["\n".join(lines), *bodies[1:]]
    audit.messages = [
        guard(body, kind, reply_lang, BillStatus.DRAFT, expected=expected, foreign=foreign,
              sender=sender, verdicts=verdicts, recipient_gstin=own_gstin, allow=allow,
              templated=is_templated(body, expected))
        for body, (kind, expected) in zip(bodies, drafts, strict=True)
    ]
    engine = f"llm:{model}" if model else "offline:template" if settings.offline else "code"
    return StepResult({
        "audit_result": audit.model_dump(mode="json"), "transporter_id": transporter_id,
        "guard_engine": "code" if settings.offline else "sie:guard",
        "guard_model": None if settings.offline else (
            settings.sie_chat_model if settings.sie_guard_model == "llm" else settings.sie_guard_model
        ),
        "pii_model": None if settings.offline else settings.sie_pii_model,
        "reply_errors": reply_errors,
        "draft_models": draft_models,
        "reply_usage": asdict(usage) if usage else None,
    }, engine, model)
