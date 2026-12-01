from decimal import Decimal

import pytest

from app.config import settings
from app.enums import BillStatus, Verdict
from app.llm.base import Usage
from app.pipeline.steps import decide, extract, reply, rules
from app.pipeline.steps.evidence import preserves_facts
from app.schemas.audit import AuditLine, AuditResult


@pytest.mark.parametrize(("line", "extra", "verdict", "rule_id", "facts"), [
    ({"charge_type": "freight", "billed_amount": "20000"}, {},
     Verdict.REDUCE, "R-RATE-01", ["₹20,000.00", "₹18,400.00"]),
    ({"charge_type": "freight", "billed_amount": "18400", "vehicle_type": "32ft"}, {},
     Verdict.APPROVE, "R-RATE-01", ["₹18,400.00"]),
    ({"charge_type": "detention", "billed_amount": "6000"}, {},
     Verdict.HOLD, "R-DET-01", ["26/11/2026 18:30", "27/11/2026 12:30", "18 h", "24 h"]),
    ({"charge_type": "detention", "billed_amount": "6000"}, {"shipments": {}},
     Verdict.HOLD, "R-DET-01", ["gate-in or unloading time is missing"]),
    ({"charge_type": "extra_drop", "billed_amount": "2500"}, {},
     Verdict.REDUCE, "R-DRP-01", ["2 drops", "1 included", "₹2,500.00", "₹1,500.00 per extra drop"]),
    ({"charge_type": "loading", "billed_amount": "1200"},
     {"previously_billed": [("458821", "loading")]},
     Verdict.DISPUTE, "R-DUP-02", ["LR 458821 loading", "already billed"]),
    ({"charge_type": "freight", "billed_amount": "18400", "vehicle_type": "40ft"}, {},
     Verdict.ASK, "R-VEH-01", ["40ft", "32ft", "confirming the vehicle type"]),
])
def test_rule_explanations_and_ids(line, extra, verdict, rule_id, facts):
    ctx = {
        "lines": [{"line_id": "1", "lr_no": "458821", **line}],
        "shipments": {"458821": {
            "gate_in_at": "2026-11-26T13:00:00+00:00", "unloaded_at": "2026-11-27T07:00:00+00:00",
            "drops": 2, "vehicle_type": "32ft",
        }},
        "rate": {
            "base_rate": "18400", "free_hours": 24, "detention_per_day": "3000",
            "free_drops": 1, "extra_drop_rate": "1500",
        },
        **extra,
    }
    row, = rules.run(ctx).output["rule_results"]
    result = decide.rule_decision(row)
    assert result.verdict == verdict
    assert result.rule_ids == [rule_id]
    assert all(fact in result.explanation for fact in facts)
    assert row["rules"][0]["rule_id"] == "R-DUP-02"
    assert row["rules"][0]["passed"] == (verdict != Verdict.DISPUTE)


def test_prior_bill_and_match_explanation():
    row = {
        "line_id": "1", "lr_no": "458821", "charge_type": "loading", "rate_code": "RATE-PNQ-NSK-32FT",
        "match_query": "Pune-Nsk 32ft", "match_score": 0.91, "uncertain": False, "payable_amount": "0",
        "rules": [{"rule_id": "R-DUP-02", "passed": False, "facts": {
            "previous_bill": "SRR/2611/0449", "previous_amount": "1200",
        }}],
    }
    explanation = decide.rule_decision(row).explanation
    assert "LR 458821 loading (₹1,200.00) was already billed on SRR/2611/0449" in explanation
    assert "'Pune-Nsk 32ft' matched contract rate RATE-PNQ-NSK-32FT (0.91)" in explanation


@pytest.mark.parametrize(("original", "changed"), [
    ("₹6,000.00", "₹16,000.00"),
    ("LR 458821", "LR 45882"),
    ("LR ABC", "LR DEF"),
    ("RATE-PNQ-NSK-32FT", "RATE-PNQ-NSK-40FT"),
    ("26/11/2026 18:30", "26/11/2026 18:31"),
    ("Bill SRR/2611/0457", "Bill SRR/2611/0458"),
    ("24 h", "₹24"),
    ("₹6000", "₹-6000"),
])
def test_fact_validation_rejects_new_or_changed_references(original, changed):
    assert preserves_facts(f"The record shows {original}.", original)
    assert not preserves_facts(f"The record shows {changed}.", original)


@pytest.mark.parametrize("amount", ["₹18,400.00", "₹19,400.00"])
def test_decision_falls_back_when_llm_changes_amount(monkeypatch, amount):
    row = {
        "line_id": "1", "uncertain": False, "payable_amount": "18400.00",
        "rules": [{"rule_id": "R-RATE-01", "passed": False, "facts": {
            "billed": "20000", "contract_rate": "18400",
        }}],
    }
    expected = decide.rule_decision(row)

    def draft(system, user, schema, *_):
        assert expected.explanation in user
        assert "R-RATE-01" not in user
        return schema(lines=[{
            "line_id": "1", "verdict": "REDUCE", "confidence": 1,
            "explanation": f"The contract sets a rate of {amount} for the ₹20,000.00 freight charge.",
        }]), Usage(), "test"

    monkeypatch.setattr(settings, "offline_mode", "0")
    monkeypatch.setattr(settings, "decide_engine", "llm")
    monkeypatch.setattr(decide, "complete_json_with_fallback", draft)
    result = decide.run({"rule_results": [row]}).output
    if amount == "₹18,400.00":
        assert result["rejected_decisions"] == []
        assert result["decisions"][0]["explanation"].startswith("The contract sets")
    else:
        assert result["rejected_decisions"] == ["1"]
        assert result["decisions"][0]["explanation"] == expected.explanation


@pytest.mark.parametrize(("lang", "approval", "reason", "question_label"), [
    ("en", "sent for approval", "within the 24 h free time", "Question"),
    ("hi", "मंज़ूरी के लिए भेजी गई", "24 घंटे तक रुकने पर", "सवाल"),
])
def test_reply_templates_cover_decided_and_open_lines(lang, approval, reason, question_label):
    detention = {"rule_id": "R-DET-01", "passed": False,
                 "facts": {"hours_at_site": "18.00", "free_hours": 24, "allowed": "0.00"}}
    rows = {
        "1": {"rules": [detention], "uncertain": False},
        "2": {"rules": [], "uncertain": True},
    }
    audit = AuditResult(
        bill_no="SRR/2611/0457", reply_lang=lang,
        total_billed=Decimal("26400"), total_payable=Decimal("18400"),
        lines=[
            AuditLine(line_no=1, charge_type="detention", billed_amount=Decimal("6000"),
                      verdict=Verdict.HOLD, rule_ids=["R-DET-01"]),
            AuditLine(line_no=2, charge_type="toll", billed_amount=Decimal("2000"),
                      verdict=Verdict.ASK),
            AuditLine(line_no=3, charge_type="freight", billed_amount=Decimal("18400"),
                      verdict=Verdict.APPROVE),
        ],
    )
    (_, summary), (kind, question) = reply.templates(audit, rows)
    assert all(value in summary for value in ("SRR/2611/0457", "₹26,400.00", "₹18,400.00",
                                              "₹6,000.00", "₹2,000.00", approval, reason))
    assert not reply.PAYMENT.search(summary)
    assert not reply.policy_reasons(summary, BillStatus.DRAFT, summary)
    assert kind == "question" and question.startswith(question_label)
    assert "Line 3" not in summary and "मद 3" not in summary


def test_voice_prefers_exact_word_span_and_falls_back_to_segment_or_duration():
    voice = {
        "duration": 12.5,
        "segments": [{"start": 1, "end": 8, "text": "LR 458 821 was on the record"}],
        "words": [{"start": 2, "end": 3, "word": "458"}, {"start": 3, "end": 4, "word": "821"}],
    }
    assert extract.voice_range(voice, "458821") == (2, 4)
    assert extract.voice_range(voice, "record") == (1, 8)
    assert extract.voice_range({"duration": 12.5}, "458821") == (0, 12.5)
