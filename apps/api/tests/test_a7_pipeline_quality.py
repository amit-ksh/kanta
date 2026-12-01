from decimal import Decimal

import pytest

from app.config import REPO_ROOT, Settings, settings
from app.enums import BillStatus
from app.llm.base import Usage
from app.models import RateLine
from app.pipeline.steps import decide, extract, match, reply
from app.pipeline.steps.evidence import preserves_facts
from app.schemas.core import ExtractedLR, MatchCandidate


@pytest.mark.parametrize(("case", "lr", "billed", "tax"), [
    ("case-003-duplicate", "500005", "1500.00", "75.00"),
    ("case-032-duplicate", "500063", "1150.00", "57.50"),
])
def test_pdf_extraction_drops_tax_and_a_second_copy_of_the_charge(monkeypatch, case, lr, billed, tax):
    text = (REPO_ROOT / "data/synthetic/cases" / case / "input/_sidecar/bill.pdf.text.txt"
            ).read_text(encoding="utf8")
    result = extract.BillExtract(lines=[
        {"charge_type": "loading", "description": "Loading", "amount": billed, "lr_no": lr},
        {"charge_type": "other", "description": "GST", "amount": tax, "lr_no": lr},
        {"charge_type": "loading", "description": "Loading", "amount": billed, "lr_no": lr},
    ])
    monkeypatch.setattr(settings, "offline_mode", "0")
    monkeypatch.setattr(extract, "complete_json_with_fallback", lambda *a: (result, Usage(), "test"))
    bill, attempts = extract.structured(text, extract.BillExtract, extract.parse_bill)
    assert [line.amount for line in bill.lines] == [Decimal(billed)]
    assert [note["line"] for note in attempts[0]["notes"]] == [2, 3]


@pytest.mark.parametrize(("total", "expected", "note"), [
    ("600", ["100", "500"], "bill_total_subset"),
    ("650", ["100", "200", "500"], "bill_total_mismatch"),
])
def test_pdf_extraction_reconciles_grounded_lines_with_the_total(monkeypatch, total, expected, note):
    text = f"| Freight | 100 |\n| Loading | 200 |\n| Toll | 500 |\n| **Total** | **₹{total}** |"
    result = extract.BillExtract(lines=[
        {"charge_type": kind, "amount": amount}
        for kind, amount in [("freight", "100"), ("loading", "200"), ("toll", "500")]
    ])
    monkeypatch.setattr(settings, "offline_mode", "0")
    monkeypatch.setattr(extract, "complete_json_with_fallback", lambda *a: (result, Usage(), "test"))
    bill, attempts = extract.structured(text, extract.BillExtract, extract.parse_bill)
    assert [str(line.amount) for line in bill.lines] == expected
    assert note in {item["reason"] for item in attempts[0]["notes"]}


def test_amount_in_the_footer_or_in_another_charge_is_not_grounding(monkeypatch):
    text = "Loading | LR 500005 | ₹1,500.00\nFreight | LR 555005 | ₹20,000\nTotal: ₹21,500"
    result = extract.BillExtract(lines=[
        {"charge_type": "loading", "description": "Loading", "lr_no": "500005", "amount": "1500"},
        {"charge_type": "freight", "description": "Freight", "lr_no": "555005", "amount": "20000"},
        {"charge_type": "other", "description": "Handling", "lr_no": "500005", "amount": "21500"},
        {"charge_type": "toll", "description": "Toll", "lr_no": "500005", "amount": "20000"},
    ])
    monkeypatch.setattr(settings, "offline_mode", "0")
    monkeypatch.setattr(extract, "complete_json_with_fallback", lambda *a: (result, Usage(), "test"))
    bill, _ = extract.structured(text, extract.BillExtract, extract.parse_bill)
    assert [line.charge_type for line in bill.lines] == ["loading", "freight"]


@pytest.mark.parametrize(("source", "draft"), [
    ("Billed ₹6,000.00.", "INR ६००० was billed."),
    ("LR 458821", "LR LR-458821"),
    ("Gate-in 26/11/2026 18:30. 18 h on site.", "Gate-in 2026-11-26 at 18:30. १८ hours on site."),
    ("Matched rate RATE-PNQ-NSK-32FT (1.00).", "Matched rate rate-pnq-nsk-32ft (1)."),
])
def test_decision_references_accept_equivalent_formats(source, draft):
    assert preserves_facts(draft, source)


def test_template_decision_does_not_call_llm(monkeypatch):
    monkeypatch.setattr(settings, "offline_mode", "0")
    monkeypatch.setattr(settings, "decide_engine", Settings(_env_file=None, decide_engine="template").decide_engine)
    monkeypatch.setattr(decide, "complete_json_with_fallback", lambda *a: pytest.fail("LLM was called"))
    result = decide.run({"rule_results": [{
        "line_id": "1", "uncertain": True, "payable_amount": "0", "rules": [],
    }]})
    assert result.output["decisions"][0]["verdict"] == "ASK"


def test_successful_llm_extraction_skips_gliner(monkeypatch):
    monkeypatch.setattr(settings, "offline_mode", "0")
    monkeypatch.setattr(extract, "complete_json_with_fallback",
                        lambda *a: (ExtractedLR(lr_no="500005"), Usage(), "test"))
    monkeypatch.setattr(extract.sie, "extract", lambda *a: pytest.fail("GLiNER2 was called"))
    record, attempts = extract.structured("LR No: 500005", ExtractedLR, extract.parse_lr)
    assert record.lr_no == "500005"
    assert [a["engine"].split(":")[0] for a in attempts] == ["llm"]


def test_exact_printed_lane_alias_resolves_rate_even_if_reranker_scores_it_mid(monkeypatch):
    text = (
        REPO_ROOT / "data/synthetic/cases/case-024-messy-ref/input/_sidecar/lr_photo.jpg.text.txt"
    ).read_text(encoding="utf8")
    rate = RateLine(id="nag-jlg", code="RATE-NAG-JLG-32FT", lane_from="Nagpur", lane_to="Jalgaon",
                    vehicle_type="32ft", aliases=["Nagpur-Jalgn", "नागपुर-जलगाँव"])
    monkeypatch.setattr(settings, "offline_mode", "0")
    monkeypatch.setattr(match, "rank_rates", lambda *a: (
        [MatchCandidate(id=rate.id, label="Nagpur-Jalgaon 32ft", score=0.70)], "sie:rerank",
    ))
    candidates, ship, chosen, _, _, _ = match.score_line(
        None, None, [rate], [], {"charge_type": "freight"},
        {"refs": [{"text": text}], "pods": [], "bill_date": "2026-11-05"}, {},
    )
    assert ship is None
    assert candidates[0].score >= 0.85
    assert chosen is rate


@pytest.mark.parametrize(("hit", "passed"), [("500051 or LR 500052?", True), ("500051 or LR 500053?", False)])
def test_candidate_identifiers_pass_pii_only_when_both_were_offered(monkeypatch, hit, passed):
    monkeypatch.setattr(settings, "offline_mode", "0")
    monkeypatch.setattr(reply.sie, "guard", lambda *a, **kw: {"safe": True})
    monkeypatch.setattr(reply.sie, "pii", lambda *a: [{"label": "bank account number", "text": hit}])
    body = ("Line 1 (Return toll ₹1,150.00): Truck GJ06FT2125 made two trips this week: "
            f"LR {hit} Please tell us the correct LR.")
    message = reply.guard(body, "question", "en", BillStatus.DRAFT, expected=body, foreign=[],
                          sender="", verdicts=[], allow={"500051", "500052", "GJ06FT2125"})
    assert message.guard_passed is passed


@pytest.mark.parametrize(("suffix", "passed"), [("", True), (" 98765432109", False)])
def test_pii_model_mislabels_extra_drop_amount_and_count_span(monkeypatch, suffix, passed):
    monkeypatch.setattr(settings, "offline_mode", "0")
    monkeypatch.setattr(reply.sie, "guard", lambda *a, **kw: {"safe": True})
    body = "Line 2 (₹4,800.00 → ₹2,400.00) - Reduced. 2 drops, 1 included." + suffix
    monkeypatch.setattr(reply.sie, "pii", lambda *a: [{"label": "bank account number", "text": body}])
    audit = reply.AuditResult(lines=[
        reply.AuditLine(line_no=2, charge_type="extra_drop", billed_amount="4800",
                        payable_amount="2400", verdict="REDUCE"),
    ])
    rules = {"2": {"rules": [{"rule_id": "R-DRP-01", "facts": {"drops": 2, "free_drops": 1}}]}}
    message = reply.guard(body, "summary", "en", BillStatus.DRAFT, expected=body, foreign=[],
                          sender="", verdicts=[], allow=reply.allowed_identifiers(audit, rules))
    assert message.guard_passed is passed


@pytest.mark.parametrize(("greeting", "reason"), [
    ("Thank you for sending the documents!", None),
    ("Thank you. We will pay you tomorrow.", "payment_before_approval"),
])
def test_draft_courtesy_does_not_require_relaxing_payment_policy(greeting, reason):
    expected = "Freight bill VAC/2610/0725 audit. Total billed ₹1,150.00."
    reasons = reply.policy_reasons(f"{greeting}\n{expected}", BillStatus.DRAFT, expected)
    assert reason in reasons if reason else reasons == []


def test_docling_continuation_is_not_another_freight_charge(monkeypatch):
    text = (
        "| Charge / shipment reference | Amount (INR) |\n"
        "|-----------------------------|--------------|\n"
        "| Loading | 1,500.00 |\n"
        "| LR No: 500005 &#124; Truck: MH46FT2102 &#124; From: Nashik | |\n"
        "| To: Chhatrapati Sambhajinagar &#124; Vehicle Type: 20ft | |\n"
        "| | 1,500.00 |\n| | 75.00 |\n| | value 1,575.00 |"
    )
    draft = extract.BillExtract(lines=[
        {"charge_type": "loading", "amount": "1500.0"},
        {"charge_type": "freight", "amount": "1500.0", "lr_no": "500005", "vehicle_type": "20ft",
         "truck_no": "MH46FT2102", "lane_from": "Nashik", "lane_to": "Chhatrapati Sambhajinagar"},
        {"charge_type": "other", "amount": "75.0"},
    ])
    monkeypatch.setattr(settings, "offline_mode", "0")
    monkeypatch.setattr(extract, "complete_json_with_fallback", lambda *a: (draft, Usage(), "test"))
    bill, attempts = extract.structured(text, extract.BillExtract, extract.parse_bill)
    assert [(line.charge_type, line.amount) for line in bill.lines] == [("loading", Decimal("1500"))]
    assert [note["line"] for note in attempts[0]["notes"]] == [2, 3]


@pytest.mark.parametrize(("source", "changed"), [
    ("Gate-in 26/11/2026 18:30", "Gate-in on 26/11/2026 and 18:30 at another site"),
    ("18 h on site", "19 hours on site"),
    ("LR 458821", "LR LR-458822"),
    ("Freight billed at ₹6,000.00.", "Freight billed at ₹6,000.00 for LR 123456."),
    ("Freight billed at ₹6,000.00.", "Freight billed at ₹6,000.00 under R-NEW-01."),
])
def test_reference_normalization_keeps_changed_facts_blocked(source, changed):
    assert not preserves_facts(changed, source)


@pytest.mark.parametrize(("fragment", "lr", "amount"), [
    ("| LR No: 500005 | |", "500005", "500005"),
    ("Freight for truck GJ06 FT 2125", None, "2125"),
])
def test_grounding_does_not_read_a_reference_as_a_line_amount(monkeypatch, fragment, lr, amount):
    text = f"Loading | LR 500005 | 1,500.00\n{fragment}"
    draft = extract.BillExtract(lines=[
        {"charge_type": "loading", "amount": "1500", "lr_no": "500005"},
        {"charge_type": "freight", "amount": amount, "lr_no": lr},
    ])
    monkeypatch.setattr(settings, "offline_mode", "0")
    monkeypatch.setattr(extract, "complete_json_with_fallback", lambda *a: (draft, Usage(), "test"))
    bill, _ = extract.structured(text, extract.BillExtract, extract.parse_bill)
    assert [line.amount for line in bill.lines] == [Decimal("1500")]
