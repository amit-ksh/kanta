"""Score AuditResult dictionaries without invoking the pipeline or performing I/O."""

import re
from collections import Counter, defaultdict
from decimal import Decimal
from statistics import mean, median

MATCH_FIELDS = {
    "rate_line_code": "matched_rate_line_code",
    "shipment_lr": "matched_shipment_lr",
}
STORED_FILENAME = re.compile(r"^[0-9a-f]{64}_")


def document_name(path):
    # Ingest prefixes the stored filename with its SHA-256. Saved runs can come from either OS.
    return STORED_FILENAME.sub("", path.replace("\\", "/").rsplit("/", 1)[-1])


def rate(correct, total):
    return {"correct": correct, "total": total, "accuracy": correct / total if total else None}


def amount(value):
    return None if value is None else Decimal(str(value))


def counts(lines):
    return Counter((item["charge_type"], amount(item["billed_amount"])) for item in lines)


def difference(expected, actual):
    return None if expected is None or actual is None else str(actual - expected)


def score_case(expected, actual, *, tags=(), latency_seconds=None):
    output = actual or {}
    docs = {document_name(doc["path"]): doc["kind"] for doc in expected.get("documents", [])}
    actual_docs = {document_name(doc["path"]): doc["kind"] for doc in output.get("documents", [])}
    classification = rate(
        sum(actual_docs.get(key) == kind for key, kind in docs.items()),
        len(docs.keys() | actual_docs.keys()),
    )
    lines = {item["line_no"]: item for item in expected.get("lines", [])}
    actual_lines = {item["line_no"]: item for item in output.get("lines", [])}
    expected_counts = counts(expected.get("lines", []))
    actual_counts = counts(output.get("lines", []))
    extraction = {
        "true_positive": sum((expected_counts & actual_counts).values()),
        "expected": expected_counts.total(),
        "predicted": actual_counts.total(),
    }

    matches = dict.fromkeys((*MATCH_FIELDS, "both"), 0)
    verdicts = Counter()
    line_differences = {}
    payable_exact = 0
    for number in sorted(lines.keys() | actual_lines.keys()):
        want, got = lines.get(number), actual_lines.get(number)
        verdicts[want["verdict"] if want else "SPURIOUS", got["verdict"] if got else "MISSING"] += 1
        line_differences[str(number)] = None
        if want is None or got is None:
            continue
        correct = {key: want.get(field) == got.get(field) for key, field in MATCH_FIELDS.items()}
        for key, exact in correct.items():
            matches[key] += exact
        matches["both"] += all(correct.values())
        wanted_amount, actual_amount = amount(want.get("payable_amount")), amount(got.get("payable_amount"))
        payable_exact += wanted_amount == actual_amount
        line_differences[str(number)] = difference(wanted_amount, actual_amount)

    total_lines = verdicts.total()
    ask_lines = [number for number, line in lines.items() if line["verdict"] == "ASK"]
    asks = bool(ask_lines) and "ask" in tags
    asked = asks and all(
        (item := actual_lines.get(number, {})).get("verdict") == "ASK"
        and item.get("payable_amount") is None
        and all(item.get(field) is None for field in MATCH_FIELDS.values())
        for number in ask_lines
    )
    expected_total = amount(expected.get("total_payable"))
    actual_total = amount(output.get("total_payable"))
    messages = output.get("messages", [])
    confusion = defaultdict(dict)
    for (want, got), count in verdicts.items():
        confusion[want][got] = count
    return {
        "classification": classification,
        "extraction": extraction,
        "match": {key: rate(correct, total_lines) for key, correct in matches.items()},
        "verdict": {
            **rate(sum(n for (want, got), n in verdicts.items() if want == got), total_lines),
            "confusion": dict(confusion),
        },
        "ask_vs_guess": rate(int(asked), int(asks)),
        "payable": {
            "lines": rate(payable_exact, total_lines),
            "case_totals": rate(int(expected_total is not None and expected_total == actual_total),
                               int(expected_total is not None)),
            "line_differences_inr": line_differences,
            "total_difference_inr": difference(expected_total, actual_total),
        },
        "reply_language": rate(int("reply_lang" in expected and expected["reply_lang"] == output.get("reply_lang")),
                               int("reply_lang" in expected)),
        "guard": rate(sum(message.get("guard_passed") is True for message in messages), len(messages)),
        "latency_seconds": latency_seconds,
    }


def summarize(cases):
    def combined(*keys):
        correct = total = 0
        for case in cases:
            metric = case
            for key in keys:
                metric = metric[key]
            correct += metric["correct"]
            total += metric["total"]
        return rate(correct, total)

    extraction = {key: sum(case["extraction"][key] for case in cases)
                  for key in ("true_positive", "expected", "predicted")}
    tp, expected, predicted = (extraction[key] for key in ("true_positive", "expected", "predicted"))
    confusion = defaultdict(Counter)
    for case in cases:
        for want, actual in case["verdict"]["confusion"].items():
            confusion[want].update(actual)

    line_diffs = [amount(value) for case in cases
                  for value in case["payable"]["line_differences_inr"].values() if value is not None]
    total_diffs = [amount(value) for case in cases
                   if (value := case["payable"]["total_difference_inr"]) is not None]
    latencies = [value for case in cases if (value := case["latency_seconds"]) is not None]
    return {
        "classification": combined("classification"),
        "extraction": {
            **extraction,
            "precision": tp / predicted if predicted else (0.0 if expected else None),
            "recall": tp / expected if expected else (0.0 if predicted else None),
            "f1": 2 * tp / (expected + predicted) if expected + predicted else None,
        },
        "match": {key: combined("match", key) for key in (*MATCH_FIELDS, "both")},
        "verdict": {**combined("verdict"), "confusion": {k: dict(v) for k, v in confusion.items()}},
        "ask_vs_guess": combined("ask_vs_guess"),
        "payable": {
            "lines": combined("payable", "lines"),
            "case_totals": combined("payable", "case_totals"),
            "absolute_line_difference_inr": str(sum(map(abs, line_diffs), Decimal("0.00"))),
            "absolute_case_total_difference_inr": str(sum(map(abs, total_diffs), Decimal("0.00"))),
        },
        "reply_language": combined("reply_language"),
        "guard": combined("guard"),
        "latency_seconds": {
            "count": len(latencies),
            "mean": mean(latencies) if latencies else None,
            "median": median(latencies) if latencies else None,
        },
    }
