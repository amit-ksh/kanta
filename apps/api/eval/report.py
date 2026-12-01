"""Render a Markdown comparison of the JSON run summaries."""

import json
from pathlib import Path

RESULTS = Path(__file__).with_name("results")


def ratio(value):
    return "--" if value is None else f"{value:.1%}"


def metric(summary, *keys):
    try:
        for key in keys:
            summary = summary[key]
    except KeyError:  # run saved before this metric existed
        return "--"
    accuracy = summary["accuracy"]
    return "--" if accuracy is None else f"{ratio(accuracy)} ({summary['correct']}/{summary['total']})"


def comparison(runs):
    metrics = [
        ("Cases with output", lambda run: f"{run['case_count'] - run['failed_cases']}/{run['case_count']}"),
        ("Case pass rate", lambda run: metric(run["summary"], "case_pass")),
        ("Bill number", lambda run: metric(run["summary"], "bill_no")),
        ("Line LR number", lambda run: metric(run["summary"], "lr_no")),
        ("Document classification", lambda run: metric(run["summary"], "classification")),
        ("Extraction precision", lambda run: ratio(run["summary"]["extraction"]["precision"])),
        ("Extraction recall", lambda run: ratio(run["summary"]["extraction"]["recall"])),
        ("Extraction F1", lambda run: ratio(run["summary"]["extraction"]["f1"])),
        ("Rate-line match", lambda run: metric(run["summary"], "match", "rate_line_code")),
        ("Shipment LR match", lambda run: metric(run["summary"], "match", "shipment_lr")),
        ("Both match fields", lambda run: metric(run["summary"], "match", "both")),
        ("Verdict", lambda run: metric(run["summary"], "verdict")),
        ("Ask vs guess", lambda run: metric(run["summary"], "ask_vs_guess")),
        ("Exact line payable", lambda run: metric(run["summary"], "payable", "lines")),
        ("Exact case payable", lambda run: metric(run["summary"], "payable", "case_totals")),
        ("Absolute line payable difference (₹)",
         lambda run: run["summary"]["payable"]["absolute_line_difference_inr"]),
        ("Absolute case payable difference (₹)",
         lambda run: run["summary"]["payable"]["absolute_case_total_difference_inr"]),
        ("Reply language", lambda run: metric(run["summary"], "reply_language")),
        ("Guard pass rate", lambda run: metric(run["summary"], "guard")),
        ("Guard sent / needs review / blocked", lambda run: guard_detail(run)),
        ("LLM output acceptance (decide + reply)", lambda run: telemetry(run, "llm_accept")),
        ("Decision explanation accepted", lambda run: telemetry(run, "decision_accept")),
        ("Reply draft accepted", lambda run: telemetry(run, "reply_accept")),
        ("SIE errors (failed calls, step errors)", lambda run: count(run, "errors")),
        ("Extraction fallbacks", lambda run: count(run, "fallbacks")),
        ("Total SIE calls", lambda run: count(run, "sie_calls")),
        ("Median latency (s)", lambda run: latency(run, "median")),
        ("p95 latency (s)", lambda run: latency(run, "p95")),
        ("Mean latency (s)", lambda run: latency(run, "mean")),
    ]
    lines = [
        "# Freight audit evaluation",
        "",
        "| Metric | " + " | ".join(run["label"] for run in runs) + " |",
        "| --- | " + " | ".join(["---:"] * len(runs)) + " |",
    ]
    lines.extend(f"| {name} | " + " | ".join(value(run) for run in runs) + " |"
                 for name, value in metrics)
    lines.extend([
        "",
        "Payable differences include pairs with two numeric values. Exactness also counts null mismatches.",
        "",
    ])
    for run in runs:
        confusion = run["summary"]["verdict"]["confusion"]
        predicted = sorted({key for row in confusion.values() for key in row})
        if not predicted:
            continue
        lines.extend([
            f"## {run['label']} verdict confusion",
            "",
            "| Expected / predicted | " + " | ".join(predicted) + " |",
            "| --- | " + " | ".join(["---:"] * len(predicted)) + " |",
        ])
        for want, row in sorted(confusion.items()):
            lines.append(f"| {want} | " + " | ".join(str(row.get(key, 0)) for key in predicted) + " |")
        lines.append("")
    notes = Path(__file__).with_name("recommendation.md")
    if notes.is_file():
        lines.extend(["", notes.read_text(encoding="utf-8")])
    return "\n".join(lines)


def telemetry(run, key):
    data = run["summary"].get("telemetry")
    return "--" if not data else metric(data, key)


def count(run, key):
    data = run["summary"].get("telemetry")
    return "--" if not data else str(data[key])


def guard_detail(run):
    data = run["summary"].get("guard_detail")
    return "--" if not data or not data["total"] else (
        f"{data['sent']} / {data['needs_review']} / {data['blocked']} of {data['total']}")


def latency(run, stat):
    value = run["summary"]["latency_seconds"].get(stat)
    return "--" if value is None else f"{value:.3f}"


def main():
    runs = [json.loads(path.read_text(encoding="utf-8")) for path in sorted(RESULTS.glob("*.json"))]
    if not runs:
        raise SystemExit(f"No evaluation runs in {RESULTS}")
    path = RESULTS / "REPORT.md"
    path.write_text(comparison(runs), encoding="utf-8")
    print(f"Wrote {path}")


if __name__ == "__main__":
    main()
