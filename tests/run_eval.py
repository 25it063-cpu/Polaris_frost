"""Run the 25-question Polar Librarian evaluation against the public core API."""
from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

QUESTIONS = ROOT / "tests" / "eval_questions.json"
RESULTS_JSON = ROOT / "docs" / "eval_results.json"
RESULTS_MD = ROOT / "docs" / "eval_results.md"


def load_questions() -> list[dict[str, Any]]:
    """Load and validate the fixed 25-question evaluation set."""
    data = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    if not isinstance(data, list) or len(data) != 25:
        raise ValueError("eval_questions.json must contain exactly 25 cases")
    required = {"id", "question", "team", "expected_verdict", "expected_doc_id", "expected_page"}
    ids = set()
    for item in data:
        if not required.issubset(item):
            raise ValueError(f"Missing fields in case: {item.get('id', '<unknown>')}")
        if item["id"] in ids:
            raise ValueError(f"Duplicate case id: {item['id']}")
        ids.add(item["id"])
        if item["team"] not in {"India", "UK", "Both"}:
            raise ValueError(f"Invalid team filter in {item['id']}")
    return data


def citation_is_valid(citation: dict[str, Any]) -> bool:
    """Check the minimum citation contract without reaching into core internals."""
    return bool(
        citation.get("doc_id")
        and citation.get("page")
        and citation.get("quote")
        and len(str(citation.get("quote", "")).strip()) >= 20
    )


def run() -> int:
    """Execute labelled cases and write machine-readable and Markdown reports."""
    cases = load_questions()
    labelled = [case for case in cases if case["expected_verdict"]]
    pending = [case for case in cases if not case["expected_verdict"]]
    if not labelled:
        raise SystemExit("No labelled cases. Human-review source passages before evaluation.")

    try:
        from core import answer
    except ImportError as exc:
        raise SystemExit(
            "Could not import core.answer. Complete the Member 1 engine integration first."
        ) from exc

    rows = []
    latencies = []
    for case in labelled:
        started = time.perf_counter()
        try:
            result = answer(case["question"], case["team"])
            elapsed = time.perf_counter() - started
            latencies.append(elapsed)
            citations = result.get("citations", [])
            valid = [c for c in citations if citation_is_valid(c)]
            hallucinated = len(citations) - len(valid)
            rows.append({
                "id": case["id"],
                "expected_verdict": case["expected_verdict"],
                "actual_verdict": result.get("verdict"),
                "expected_doc_id": case.get("expected_doc_id"),
                "expected_page": case.get("expected_page"),
                "citations": citations,
                "valid_citations": len(valid),
                "hallucinated_citations": hallucinated,
                "latency_seconds": round(elapsed, 4),
                "correct": result.get("verdict") == case["expected_verdict"],
                "error": None,
            })
        except Exception as exc:  # report an individual failure; continue the suite
            elapsed = time.perf_counter() - started
            latencies.append(elapsed)
            rows.append({
                "id": case["id"], "expected_verdict": case["expected_verdict"],
                "actual_verdict": None, "expected_doc_id": case.get("expected_doc_id"),
                "expected_page": case.get("expected_page"), "citations": [],
                "valid_citations": 0, "hallucinated_citations": 0,
                "latency_seconds": round(elapsed, 4), "correct": False,
                "error": f"{type(exc).__name__}: {exc}",
            })

    total = len(rows)
    correct = sum(row["correct"] for row in rows)
    citation_total = sum(len(row["citations"]) for row in rows)
    valid_total = sum(row["valid_citations"] for row in rows)
    hallucinated_total = sum(row["hallucinated_citations"] for row in rows)
    expected_nil = [r for r in rows if r["expected_verdict"] == "Not in library"]
    actual_nil = [r for r in rows if r["actual_verdict"] == "Not in library"]
    nil_tp = sum(r["correct"] for r in expected_nil)
    nil_precision = nil_tp / len(actual_nil) if actual_nil else 0.0
    nil_recall = nil_tp / len(expected_nil) if expected_nil else 0.0
    sorted_latency = sorted(latencies)
    p50 = statistics.median(sorted_latency) if sorted_latency else 0.0
    p95 = sorted_latency[min(len(sorted_latency)-1, int(0.95 * (len(sorted_latency)-1)))] if sorted_latency else 0.0

    report = {
        "status": "measured_labelled_subset",
        "labelled_cases": total,
        "pending_human_labels": len(pending),
        "verdict_accuracy": correct / total if total else 0.0,
        "citation_validity_rate": valid_total / citation_total if citation_total else None,
        "hallucinated_citation_count": hallucinated_total,
        "not_in_library_precision": nil_precision if expected_nil else None,
        "not_in_library_recall": nil_recall if expected_nil else None,
        "latency_p50_seconds": p50,
        "latency_p95_seconds": p95,
        "pass_thresholds": {"hallucinated_citations": 0, "verdict_accuracy_target": 0.70},
        "rows": rows,
    }
    RESULTS_JSON.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_JSON.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# Evaluation results", "",
        f"- Labelled cases executed: **{total}**",
        f"- Pending human source labels: **{len(pending)}**",
        f"- Verdict accuracy: **{report['verdict_accuracy']:.1%}**",
        f"- Citation validity rate: **{report['citation_validity_rate'] if report['citation_validity_rate'] is not None else 'N/A'}**",
        f"- Hallucinated citation count: **{hallucinated_total}**",
        f"- Not in library precision / recall: **{nil_precision:.1%} / {nil_recall:.1%}**" if expected_nil else "- Not in library precision / recall: N/A",
        f"- Latency p50 / p95: **{p50:.2f}s / {p95:.2f}s**", "",
        "| ID | Expected | Actual | Correct | Latency | Error |",
        "|---|---|---|---:|---:|---|",
    ]
    for row in rows:
        lines.append(f"| {row['id']} | {row['expected_verdict']} | {row['actual_verdict']} | {'yes' if row['correct'] else 'no'} | {row['latency_seconds']:.2f}s | {row['error'] or ''} |")
    lines += ["", "Do not treat pending cases as passed. See `tests/eval_questions.json` and label each source-backed case only after a human reads the cited PDF page."]
    RESULTS_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Executed {total} labelled cases; {len(pending)} labels remain pending.")
    print(f"Verdict accuracy: {correct}/{total}; hallucinated citations: {hallucinated_total}")
    return 1 if hallucinated_total else 0


if __name__ == "__main__":
    raise SystemExit(run())
