
import json
import logging
import re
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
from app.pipeline.steps.evidence import money, preserves_facts, rule_evidence
from app.schemas.audit import AuditLine, AuditMessage, AuditResult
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
COURTESIES = {
    "hello", "hello,", "thank you", "thank you.", "thank you!", "नमस्ते", "नमस्ते।",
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


def guard(
    body: str, kind, lang, status: BillStatus, *, expected: str,
    foreign: list[str], sender: str, verdicts: list[Verdict], recipient_gstin: str = "",
) -> AuditMessage:
    reasons = policy_reasons(body, status, expected, foreign=foreign, sender=sender,
                             verdicts=verdicts, recipient_gstin=recipient_gstin)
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
                if label == "phone number" and (
                    sender and re.sub(r"\D", "", value)[-10:] == re.sub(r"\D", "", sender)[-10:]
                ):
                    continue
                if label == "gstin" and value.upper() == recipient_gstin.upper():
                    continue
                if label in {"phone number", "gstin", "bank account number"}:
                    reasons.append("sie_pii_identifier")
                    break
        except Exception:
            log.warning("SIE PII extraction unavailable")
            reasons.append("sie_pii_unavailable")
    return AuditMessage(lang=lang, body=body, kind=kind, guard_passed=not reasons, guard_reasons=reasons)


def templates(audit: AuditResult, rows: dict[str, dict]) -> list[tuple[str, str]]:
    hindi = audit.reply_lang == "hi"
    billed, payable = money(audit.total_billed), money(audit.total_payable)
    if hindi:
        bill = f"बिल {audit.bill_no}" if audit.bill_no else "माल ढुलाई बिल"
        summary = [f"{bill} की जाँच। कुल बिल राशि {billed}।"]
        approval = f"प्रस्तावित देय राशि {payable} मंज़ूरी के लिए भेजी गई है।"
        pending = f"अभी तय देय राशि {payable} है। जानकारी मिलने पर जाँच पूरी करके देय राशि मंज़ूरी के लिए भेजेंगे।"
        labels = {
            Verdict.REDUCE: "राशि कम की गई है।", Verdict.DISPUTE: "इस मद पर आपत्ति दर्ज है।",
            Verdict.HOLD: "राशि रोक पर है।", Verdict.ASK: "जानकारी चाहिए।",
        }
        closing = "कोई सवाल हो तो इसी नंबर पर जवाब दें।"
    else:
        bill = f"Freight bill {audit.bill_no}" if audit.bill_no else "Freight bill"
        summary = [f"{bill} audit. Total billed {billed}."]
        approval = f"Proposed payable {payable} sent for approval."
        pending = f"Proposed payable so far is {payable}. Once we have the details below, we can finish the audit and send the payable amount for approval."
        labels = {
            Verdict.REDUCE: "Reduced.", Verdict.DISPUTE: "Disputed.",
            Verdict.HOLD: "On hold.", Verdict.ASK: "Information needed.",
        }
        closing = "If you have any questions, please reply to this number."
    if audit.lines:
        summary.append(pending if all(line.verdict == Verdict.ASK for line in audit.lines) else approval)
    else:
        summary.append("कृपया मदों वाला बिल भेजें।" if hindi else "Please send an itemised bill for audit.")

    questions = []
    for line in audit.lines:
        if line.verdict == Verdict.APPROVE:
            continue
        row = rows[str(line.line_no)]
        driving = [rule for rule in row["rules"] if rule["rule_id"] in line.rule_ids]
        reasons = [rule_evidence(rule, row, hindi=hindi) for rule in driving]
        number = f"मद {line.line_no}" if hindi else f"Line {line.line_no}"
        amount = money(line.billed_amount)
        if line.verdict == Verdict.ASK:
            if row["uncertain"]:
                reasons.insert(0, "सही खेप या अनुबंध दर की पुष्टि नहीं हो पाई।" if hindi else
                               "We could not confirm the shipment or contract rate.")
                question = ("कृपया एलआर नंबर या संबंधित दस्तावेज़ भेजें।" if hindi else
                            "Please send the LR number or the supporting document.")
            else:
                question = ("कृपया इस्तेमाल की गई गाड़ी का प्रकार दिखाने वाला दस्तावेज़ भेजें।" if hindi else
                            "Please send a document confirming the vehicle type used.")
            label = "सवाल" if hindi else "Question"
            questions.append(("question", f"{label} ({number}): {question}"))
        if line.verdict == Verdict.REDUCE and line.payable_amount is not None:
            amount += f" → {money(line.payable_amount)}"
        summary.append(" ".join(filter(None, [
            f"{number} ({amount}) - {labels[line.verdict]}", *reasons,
        ])))
    summary.append(closing)
    return [("summary", "\n".join(summary)), *questions]

def approval_message(audit: AuditResult, foreign: list[str], sender: str) -> AuditMessage:
    lang = audit.reply_lang
    if lang == "hi":
        body = f"आपके माल ढुलाई बिल के लिए ₹{audit.total_payable:.2f} का भुगतान स्वीकृत है।"
    else:
        body = f"Payment of INR {audit.total_payable:.2f} for your freight bill is approved."
    return guard(body, "summary", lang, BillStatus.APPROVED, expected=body, foreign=foreign,
                 sender=sender, verdicts=[line.verdict for line in audit.lines])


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
        and (transporter.phone or "").lstrip("+") == sender else ""
    )
    langs = ctx["source_langs"]
    reply_lang = ("hi" if {"hi", "mixed"} & set(langs) else "en") if langs else (
        "hi" if transporter and transporter.preferred_lang == "hi" else "en"
    )
    audit = AuditResult(
        bill_no=ctx["bill_no"], transporter_name=transporter.name if transporter else None,
        reply_lang=reply_lang, documents=ctx["classified"], lines=lines,
        total_billed=sum((line.billed_amount for line in lines), Decimal("0.00")),
        total_payable=sum((line.payable_amount for line in lines if line.payable_amount is not None),
                          Decimal("0.00")),
        open_questions=sum(line.verdict == Verdict.ASK for line in lines),
        run_id=ctx["run_id"],
    )
    drafts = templates(audit, rules)
    expected_bodies = [body for _, body in drafts]
    bodies = expected_bodies
    usage = model = translation_model = None
    reply_errors = {}
    draft_models = [None] * len(drafts)
    verdicts = [line.verdict for line in lines]
    if not settings.offline:
        try:
            response, usage, used = complete_json_with_fallback(
                "Write one outbound transporter message for each supplied draft. Preserve each "
                "message's factual lines verbatim, in order. You can add a greeting or thank-you "
                "on its own line in the same language. Never add amounts or promises.",
                json.dumps(expected_bodies, ensure_ascii=False), Drafts,
                settings.llm_reply_model, settings.llm_fallback_model,
            )
            if len(response.bodies) == len(bodies):
                bodies = expected_bodies.copy()
                for i, (body, expected) in enumerate(zip(response.bodies, expected_bodies, strict=True)):
                    failures = policy_reasons(
                        body, BillStatus.DRAFT, expected, foreign=foreign,
                        sender=sender, verdicts=verdicts, recipient_gstin=own_gstin,
                    )
                    if not preserves_facts(body, expected):
                        failures.append("unverified_references")
                    if failures:
                        reply_errors[f"draft_{i + 1}"] = failures
                    else:
                        bodies[i], draft_models[i], model = body, used, used
            else:
                reply_errors["draft"] = "reply model returned a different number of messages"
        except Exception as exc:
            reply_errors["draft"] = model_error(exc)
        if reply_lang == "hi":
            try:
                greeting = sie.translate("Hello", "hi")
                if greeting in {"नमस्ते", "नमस्ते,", "नमस्ते।", "नमस्कार", "नमस्कार,", "नमस्कार।"}:
                    if not any(line.strip().casefold() in COURTESIES
                               for line in bodies[0].splitlines()):
                        bodies = [f"{greeting}\n{bodies[0]}", *bodies[1:]]
                        translation_model = settings.sie_translate_model
            except Exception as exc:
                reply_errors["translate"] = model_error(exc)
    audit.messages = [
        guard(body, kind, reply_lang, BillStatus.DRAFT, expected=expected, foreign=foreign,
              sender=sender, verdicts=verdicts, recipient_gstin=own_gstin)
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
        "translation_model": translation_model, "reply_errors": reply_errors,
        "draft_models": draft_models,
        "reply_usage": asdict(usage) if usage else None,
    }, engine, model)
