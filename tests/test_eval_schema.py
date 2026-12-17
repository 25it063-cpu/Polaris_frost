"""Structural checks for the evaluation dataset; no Ollama or PDFs required."""
from __future__ import annotations
import json
from pathlib import Path

DATA = Path(__file__).with_name("eval_questions.json")


def test_exactly_25_unique_cases_and_required_fields():
    cases = json.loads(DATA.read_text(encoding="utf-8"))
    assert len(cases) == 25
    assert len({case["id"] for case in cases}) == 25
    required = {"id", "question", "team", "expected_verdict", "expected_doc_id", "expected_page"}
    assert all(required.issubset(case) for case in cases)


def test_team_filters_are_valid():
    cases = json.loads(DATA.read_text(encoding="utf-8"))
    assert {case["team"] for case in cases} == {"India", "UK", "Both"}


def test_at_least_five_out_of_library_cases_are_prelabelled():
    cases = json.loads(DATA.read_text(encoding="utf-8"))
    outside = [c for c in cases if c["expected_verdict"] == "Not in library"]
    assert len(outside) >= 5


def test_source_backed_cases_are_not_falsely_labelled():
    cases = json.loads(DATA.read_text(encoding="utf-8"))
    pending = [c for c in cases if c["label_status"] == "pending_human_source_review"]
    assert len(pending) >= 1
    assert all(c["expected_verdict"] is None for c in pending)
