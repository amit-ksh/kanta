from eval.scoring import score_case, summarize


def line(number, charge, billed, payable, verdict="APPROVE", lr=None, rate=None):
    return {
        "line_no": number, "charge_type": charge, "billed_amount": billed,
        "payable_amount": payable, "verdict": verdict, "matched_shipment_lr": lr,
        "matched_rate_line_code": rate,
    }


def test_extraction_counts_repeated_lines_and_ignores_order():
    expected = {"lines": [line(1, "freight", "200.00", "200"),
                          line(2, "freight", "200", "200"), line(3, "toll", "100", None, "ASK")]}
    actual = {"lines": [line(9, "toll", "100.0", None, "ASK"),
                        line(10, "freight", "200", "200"), line(11, "loading", "100", "100")]}
    extraction = summarize([score_case(expected, actual)])["extraction"]
    assert extraction == {
        "true_positive": 2, "expected": 3, "predicted": 3,
        "precision": 2 / 3, "recall": 2 / 3, "f1": 2 / 3,
    }


def test_classification_uses_filename_across_different_roots_and_counts_missing_and_extra():
    expected = {"documents": [{"path": "input/bill.pdf", "kind": "bill_pdf"},
                              {"path": "input/pod.jpg", "kind": "pod_photo"}]}
    actual = {"documents": [{"path": rf"D:\cases\{'f' * 64}_bill.pdf", "kind": "bill_pdf"},
                            {"path": "upload/chat.txt", "kind": "chat_text"}]}
    metrics = summarize([score_case(expected, actual)])
    assert metrics["classification"] == {"correct": 1, "total": 3, "accuracy": 1 / 3}


def test_ask_requires_the_target_line_and_no_committed_match():
    expected = {"lines": [line(1, "toll", "100", None, "ASK"),
                          line(2, "freight", "200", "200", lr="12", rate="RATE-12")]}
    good = score_case(expected, expected, tags=["ask"])
    wrong = {"lines": [line(1, "toll", "100", "100", "ASK", lr="12"),
                       line(2, "freight", "200", None, "ASK")]}
    metrics = summarize([good, score_case(expected, wrong, tags=["ask"])])
    assert metrics["ask_vs_guess"] == {"correct": 1, "total": 2, "accuracy": 0.5}
    assert metrics["match"]["shipment_lr"]["correct"] == 2
    assert metrics["match"]["rate_line_code"]["correct"] == 3


def test_missing_and_spurious_lines_affect_verdict_match_and_payable():
    expected = {"lines": [line(1, "toll", "10", None, "ASK")], "total_payable": "0"}
    actual = {"lines": [line(2, "loading", "10", "0", "HOLD")], "total_payable": "0.00"}
    metrics = summarize([score_case(expected, actual)])
    assert metrics["verdict"]["confusion"] == {"ASK": {"MISSING": 1}, "SPURIOUS": {"HOLD": 1}}
    assert metrics["match"]["both"]["accuracy"] == 0
    assert metrics["payable"]["lines"]["accuracy"] == 0
    assert metrics["payable"]["case_totals"]["accuracy"] == 1


def test_payable_distinguishes_null_from_zero_and_reports_decimal_differences():
    expected = {"lines": [line(1, "toll", "10", None, "ASK"),
                          line(2, "freight", "10", "9.99")], "total_payable": "9.99"}
    actual = {"lines": [line(1, "toll", "10", "0", "HOLD"),
                        line(2, "freight", "10", "10")], "total_payable": "10.00"}
    case = score_case(expected, actual)
    assert case["payable"]["line_differences_inr"] == {"1": None, "2": "0.01"}
    assert case["payable"]["total_difference_inr"] == "0.01"
    assert summarize([case])["payable"]["absolute_line_difference_inr"] == "0.01"


def test_reply_guard_and_latency_include_only_applicable_observations():
    expected = {"reply_lang": "hi", "lines": [line(1, "toll", "10", None, "ASK")]}
    actual = {"reply_lang": "en", "messages": [{"guard_passed": True}, {"guard_passed": False}]}
    measured = score_case(expected, actual, latency_seconds=0.12)
    unavailable = score_case(expected, None)
    metrics = summarize([measured, unavailable])
    assert metrics["reply_language"] == {"correct": 0, "total": 2, "accuracy": 0}
    assert metrics["guard"] == {"correct": 1, "total": 2, "accuracy": 0.5}
    assert metrics["latency_seconds"] == {"count": 1, "mean": 0.12, "median": 0.12, "p95": 0.12}
    assert metrics["verdict"]["accuracy"] == 0


def test_empty_observations_have_no_rates():
    metrics = summarize([])
    assert metrics["guard"]["accuracy"] is None
    assert metrics["latency_seconds"]["mean"] is None
