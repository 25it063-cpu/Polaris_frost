"""Tests for the engine and classifier (task T17).

All passage text is a hand-written ``[SAMPLE]`` placeholder, not regulation text.
Retrieval, the model and the emergency feature are replaced by fakes, so these tests need
neither Ollama nor Chroma. They replace the T3 stub tests: the input-validation cases are
kept, the stub-only output assertions are gone.

Runs with the standard library: ``python -m unittest discover -s core/tests -t .``
"""
from __future__ import annotations

import json
import subprocess
import sys
import types
import unittest
from typing import Any
from unittest import mock

from core import (
    InvalidQuestionError,
    InvalidTeamError,
    answer,
    last_diagnostics,
    validate_result,
    verify_quote,
)
from core import classifier, config, engine
from core.errors import (
    PolarLibrarianError,
    GenerationTimeoutError,
    IndexNotReadyError,
    InvalidModelOutputError,
    OllamaUnavailableError,
)
from core.config import MAX_EMERGENCY_STEPS, MAX_QUESTION_CHARS, MIN_RETRIEVAL_SCORE
from core.retrieval import distance_to_score

QUESTION = "Is the placeholder activity permitted?"
TEXT = "[SAMPLE] The placeholder activity requires a placeholder form before it starts."
QUOTE = "requires a placeholder form"
GOOD_SCORE = distance_to_score(0.2)


def make_chunk(
    score: float = GOOD_SCORE, chunk_id: str = "sample-p0003-c001", text: str = TEXT
) -> dict:
    return {
        "chunk_id": chunk_id,
        "text": text,
        "score": score,
        "meta": {
            "doc_id": "sample",
            "doc": "[SAMPLE] Document",
            "country": "International",
            "type": "Guideline",
            "date": "Unknown",
            "page": 3,
            "section": "S1",
        },
    }


def llm_out(verdict: str = "Needs permit", quote: str = QUOTE, **kw: Any) -> dict:
    out = {
        "verdict": verdict,
        "answer": "[SAMPLE] A form is required.",
        "quotes": [{"chunk_id": "sample-p0003-c001", "quote": quote}],
    }
    out.update(kw)
    return out


class Fakes:
    """Recording fakes for search, generate and the emergency module."""

    def __init__(self, chunks: list | None = None, out: Any = None) -> None:
        self.chunks = [make_chunk()] if chunks is None else chunks
        self.out = llm_out() if out is None else out
        self.search_calls: list[tuple] = []
        self.generate_calls: list[tuple] = []

    def search(self, query: str, team: str, k: int) -> list:
        self.search_calls.append((query, team, k))
        if isinstance(self.chunks, BaseException):
            raise self.chunks
        return self.chunks

    def generate(self, question: str, chunks: list) -> Any:
        self.generate_calls.append((question, chunks))
        if isinstance(self.out, BaseException):
            raise self.out
        return self.out

    def run(self, question: str = QUESTION, team: str = "Both", **kw: Any) -> dict:
        kw.setdefault("emergency_module", types.SimpleNamespace())  # none by default
        return engine.run_answer(
            question, team, search_fn=self.search, generate_fn=self.generate, **kw
        )


def step_for(start: int = 0, end: int = 25, chunk: dict | None = None) -> dict:
    """Return a genuine step: a verified slice of the chunk text, step text = quote."""
    citation = verify_quote((chunk or make_chunk())["text"][start:end], chunk or make_chunk())
    assert citation is not None
    return {"step": citation["quote"], "citation": citation}


def emergency_module(detect: Any = False, build: Any = None) -> types.SimpleNamespace:
    calls: list = []

    def is_emergency(question: str) -> bool:
        if isinstance(detect, BaseException):
            raise detect
        return detect

    def build_emergency_steps(team, search_fn, verify_fn, *, question=None, max_steps=5):
        calls.append((team, search_fn, verify_fn, question))
        if isinstance(build, BaseException):
            raise build
        return [step_for()] if build is None else build

    return types.SimpleNamespace(
        is_emergency=is_emergency, build_emergency_steps=build_emergency_steps, calls=calls
    )


class InputValidationTest(unittest.TestCase):
    def test_two_argument_call_signature(self) -> None:
        with self.assertRaises(InvalidTeamError):
            answer(QUESTION, "France")  # validation happens before any dependency is used

    def test_emergency_is_keyword_only(self) -> None:
        with self.assertRaises(TypeError):
            answer(QUESTION, "UK", True)  # type: ignore[misc]

    def test_empty_and_whitespace_questions_rejected(self) -> None:
        for question in ("", " ", "\t", "\n", " \t\r\n "):
            with self.subTest(question=question):
                with self.assertRaises(InvalidQuestionError):
                    Fakes().run(question)

    def test_question_length_boundary(self) -> None:
        validate_result(Fakes().run("a" * MAX_QUESTION_CHARS))
        with self.assertRaises(InvalidQuestionError):
            Fakes().run("a" * (MAX_QUESTION_CHARS + 1))

    def test_invalid_teams_rejected(self) -> None:
        for team in ("", "india", "Both ", "France", "International", None, 1, ["India"]):
            with self.subTest(team=team):
                with self.assertRaises(InvalidTeamError):
                    Fakes().run(QUESTION, team)  # type: ignore[arg-type]

    def test_invalid_question_types_rejected(self) -> None:
        for question in (None, 1, 1.5, b"bytes", ["q"], {"q": 1}, True):
            with self.subTest(question=question):
                with self.assertRaises(InvalidQuestionError):
                    Fakes().run(question)  # type: ignore[arg-type]

    def test_question_checked_before_team(self) -> None:
        with self.assertRaises(InvalidQuestionError):
            answer("", "France")

    def test_invalid_input_does_not_touch_dependencies(self) -> None:
        fakes = Fakes()
        with self.assertRaises(InvalidQuestionError):
            fakes.run("")
        self.assertEqual(fakes.search_calls, [])

    def test_invalid_input_loads_no_external_modules(self) -> None:
        code = (
            "import sys\nfrom core import answer\n"
            "try:\n    answer('', 'India')\nexcept Exception:\n    pass\n"
            "assert 'ollama' not in sys.modules and 'chromadb' not in sys.modules\n"
        )
        proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)


class VerifiedAnswerTest(unittest.TestCase):
    def test_verified_quote_gives_model_verdict_and_citation(self) -> None:
        fakes = Fakes()
        result = fakes.run()
        validate_result(result)
        self.assertEqual(result["verdict"], "Needs permit")
        self.assertEqual(result["answer"], "[SAMPLE] A form is required.")
        self.assertEqual(len(result["citations"]), 1)
        citation = result["citations"][0]
        self.assertEqual(citation["quote"], QUOTE)
        self.assertEqual((citation["doc"], citation["page"], citation["section"]),
                         ("[SAMPLE] Document", 3, "S1"))
        self.assertEqual(result["emergency_steps"], [])
        self.assertEqual(len(fakes.generate_calls), 1)

    def test_every_non_empty_verdict_keeps_its_exact_label(self) -> None:
        for verdict in ("Allowed", "Needs permit", "Not allowed", "Info"):
            with self.subTest(verdict=verdict):
                result = Fakes(out=llm_out(verdict)).run()
                self.assertEqual(result["verdict"], verdict)
                self.assertEqual(len(result["citations"]), 1)

    def test_quote_text_is_original_slice_not_model_wording(self) -> None:
        # Model quote differs in case and spacing but verifies after normalization.
        result = Fakes(out=llm_out(quote="REQUIRES  a   placeholder FORM")).run()
        self.assertEqual(result["citations"][0]["quote"], QUOTE)

    def test_paraphrased_quote_fails_closed(self) -> None:
        result = Fakes(out=llm_out(quote="a form must be filed first")).run()
        validate_result(result)
        self.assertEqual(result["verdict"], "Not in library")
        self.assertEqual(result["answer"], config.NOT_IN_LIBRARY_ANSWER)
        self.assertEqual(result["citations"], [])
        self.assertNotIn("form is required", json.dumps(result))

    def test_unknown_chunk_id_fails_closed(self) -> None:
        out = llm_out(quotes=[{"chunk_id": "other-p0001-c001", "quote": QUOTE}])
        result = Fakes(out=out).run()
        self.assertEqual(result["verdict"], "Not in library")
        self.assertEqual(result["citations"], [])

    def test_no_quotes_with_confident_verdict_fails_closed(self) -> None:
        result = Fakes(out=llm_out("Allowed", quotes=[])).run()
        self.assertEqual(result["verdict"], "Not in library")
        self.assertEqual(result["citations"], [])

    def test_partial_failure_keeps_verified_quote_only(self) -> None:
        out = llm_out(quotes=[
            {"chunk_id": "sample-p0003-c001", "quote": "invented sentence not in passage"},
            {"chunk_id": "sample-p0003-c001", "quote": QUOTE},
        ])
        result = Fakes(out=out).run()
        self.assertEqual([c["quote"] for c in result["citations"]], [QUOTE])
        self.assertEqual(result["verdict"], "Needs permit")

    def test_model_not_in_library_gets_fixed_text_and_no_citations(self) -> None:
        out = llm_out("Not in library", answer="Model-written claim.")
        result = Fakes(out=out).run()
        self.assertEqual(result["verdict"], "Not in library")
        self.assertEqual(result["answer"], config.NOT_IN_LIBRARY_ANSWER)
        self.assertEqual(result["citations"], [])

    def test_overlapping_quotes_are_merged_by_default_verifier(self) -> None:
        out = llm_out(quotes=[
            {"chunk_id": "sample-p0003-c001", "quote": "requires a placeholder form"},
            {"chunk_id": "sample-p0003-c001", "quote": "a placeholder form before it starts"},
        ])
        result = Fakes(out=out).run()
        self.assertEqual(len(result["citations"]), 1)
        self.assertEqual(result["citations"][0]["quote"],
                         "requires a placeholder form before it starts")

    def test_injected_verify_fn_is_used_on_main_path(self) -> None:
        seen: list = []

        def verify_fn(quote: str, chunk: dict) -> None:
            seen.append((quote, chunk["chunk_id"]))
            return None

        result = Fakes().run(verify_fn=verify_fn)
        self.assertEqual(seen, [(QUOTE, "sample-p0003-c001")])
        self.assertEqual(result["verdict"], "Not in library")

    def test_search_receives_team_and_top_k(self) -> None:
        fakes = Fakes()
        fakes.run(team="UK")
        self.assertEqual(fakes.search_calls, [(QUESTION, "UK", config.TOP_K)])

    def test_invalid_model_output_is_a_soft_failure(self) -> None:
        result = Fakes(out=InvalidModelOutputError("bad")).run()
        validate_result(result)
        self.assertEqual(result["verdict"], "Not in library")
        self.assertEqual(last_diagnostics()["error_code"], "invalid_model_output")

    def test_hard_failures_propagate(self) -> None:
        for error in (OllamaUnavailableError("x"), GenerationTimeoutError("x")):
            with self.subTest(error=type(error).__name__):
                with self.assertRaises(type(error)):
                    Fakes(out=error).run()
        with self.assertRaises(IndexNotReadyError):
            Fakes(chunks=IndexNotReadyError("x")).run()
        self.assertEqual(last_diagnostics()["error_code"], "index_not_ready")


class RetrievalGateTest(unittest.TestCase):
    def test_low_score_does_not_call_llm(self) -> None:
        fakes = Fakes(chunks=[make_chunk(score=MIN_RETRIEVAL_SCORE - 0.01)])
        result = fakes.run()
        validate_result(result)
        self.assertEqual(result["verdict"], "Not in library")
        self.assertEqual(result["answer"], config.NOT_IN_LIBRARY_ANSWER)
        self.assertEqual(fakes.generate_calls, [])
        self.assertIs(last_diagnostics()["llm_called"], False)
        self.assertEqual(last_diagnostics()["error_code"], "low_retrieval_score")

    def test_score_equal_to_threshold_passes(self) -> None:
        fakes = Fakes(chunks=[make_chunk(score=MIN_RETRIEVAL_SCORE)])
        result = fakes.run()
        self.assertEqual(len(fakes.generate_calls), 1)
        self.assertEqual(result["verdict"], "Needs permit")

    def test_best_chunk_decides_the_gate(self) -> None:
        low = make_chunk(score=0.01, chunk_id="sample-p0001-c001")
        fakes = Fakes(chunks=[make_chunk(), low])
        fakes.run()
        self.assertEqual(len(fakes.generate_calls), 1)

    def test_negative_scores_fail_the_gate(self) -> None:
        fakes = Fakes(chunks=[make_chunk(score=distance_to_score(1.4))])
        self.assertEqual(fakes.run()["verdict"], "Not in library")
        self.assertEqual(fakes.generate_calls, [])

    def test_empty_retrieval_does_not_call_llm(self) -> None:
        fakes = Fakes(chunks=[])
        result = fakes.run()
        self.assertEqual(result["verdict"], "Not in library")
        self.assertEqual(fakes.generate_calls, [])

    def test_nan_score_fails_closed(self) -> None:
        fakes = Fakes(chunks=[make_chunk(score=float("nan"))])
        self.assertEqual(fakes.run()["verdict"], "Not in library")
        self.assertEqual(fakes.generate_calls, [])


class EmergencyTest(unittest.TestCase):
    def test_toggle_on_forces_emergency_even_if_not_detected(self) -> None:
        module = emergency_module(detect=False)
        result = Fakes().run(emergency=True, emergency_module=module)
        validate_result(result)
        self.assertEqual(len(module.calls), 1)
        self.assertEqual(len(result["emergency_steps"]), 1)
        self.assertTrue(last_diagnostics()["emergency_active"])

    def test_auto_detection_runs_with_toggle_off(self) -> None:
        module = emergency_module(detect=True)
        result = Fakes().run(emergency=False, emergency_module=module)
        self.assertEqual(len(module.calls), 1)
        self.assertEqual(len(result["emergency_steps"]), 1)

    def test_no_emergency_when_toggle_off_and_not_detected(self) -> None:
        module = emergency_module(detect=False)
        result = Fakes().run(emergency_module=module)
        self.assertEqual(module.calls, [])
        self.assertEqual(result["emergency_steps"], [])
        self.assertFalse(last_diagnostics()["emergency_active"])

    def test_builder_receives_team_question_and_injected_callbacks(self) -> None:
        module = emergency_module()
        fakes = Fakes()

        def verify_fn(quote: str, chunk: dict) -> None:
            return None

        fakes.run(team="India", emergency=True, emergency_module=module, verify_fn=verify_fn)
        team, search_fn, passed_verify, question = module.calls[0]
        self.assertEqual((team, question), ("India", QUESTION))
        # The engine hands over a recording wrapper that delegates to the injected search.
        fakes.search_calls.clear()
        self.assertEqual(search_fn("emergency query", "UK", 3), fakes.chunks)
        self.assertEqual(fakes.search_calls, [("emergency query", "UK", 3)])
        self.assertIs(passed_verify, verify_fn)

    def test_default_verify_fn_is_the_public_verifier(self) -> None:
        module = emergency_module()
        Fakes().run(emergency=True, emergency_module=module)
        self.assertIs(module.calls[0][2], verify_quote)

    def test_emergency_exception_leaves_main_result_unchanged(self) -> None:
        baseline = Fakes().run()
        module = emergency_module(build=RuntimeError("boom"))
        result = Fakes().run(emergency=True, emergency_module=module)
        validate_result(result)
        self.assertEqual(result["emergency_steps"], [])
        for key in ("verdict", "answer", "citations"):
            self.assertEqual(result[key], baseline[key])
        self.assertEqual(last_diagnostics()["emergency_error_code"], "build_RuntimeError")

    def test_emergency_project_error_is_also_isolated(self) -> None:
        module = emergency_module(build=OllamaUnavailableError("down"))
        result = Fakes().run(emergency=True, emergency_module=module)
        self.assertEqual(result["verdict"], "Needs permit")
        self.assertEqual(result["emergency_steps"], [])

    def test_detection_exception_is_isolated_and_counts_as_false(self) -> None:
        module = emergency_module(detect=ValueError("boom"))
        result = Fakes().run(emergency_module=module)
        self.assertEqual(module.calls, [])
        self.assertEqual(result["verdict"], "Needs permit")
        self.assertEqual(last_diagnostics()["emergency_error_code"], "detect_ValueError")

    def test_toggle_on_ignores_broken_detector(self) -> None:
        module = emergency_module(detect=ValueError("boom"))
        result = Fakes().run(emergency=True, emergency_module=module)
        self.assertEqual(len(result["emergency_steps"]), 1)

    def test_steps_run_after_low_score_early_return(self) -> None:
        fakes = Fakes(chunks=[make_chunk(score=0.0)])
        module = emergency_module()
        result = fakes.run(emergency=True, emergency_module=module)
        validate_result(result)
        self.assertEqual(result["verdict"], "Not in library")
        self.assertEqual(result["citations"], [])
        self.assertEqual(fakes.generate_calls, [])
        self.assertEqual(len(result["emergency_steps"]), 1)

    def test_invalid_steps_are_filtered_and_capped(self) -> None:
        bad = [
            {"step": "", "citation": step_for()["citation"]},
            {"step": "x"},
            "not a dict",
            {"step": "ok", "citation": {"doc": "x"}},
        ]
        good = [step_for(i, i + 25) for i in range(MAX_EMERGENCY_STEPS + 3)]
        module = emergency_module(build=bad + good)
        result = Fakes().run(emergency=True, emergency_module=module)
        validate_result(result)
        self.assertEqual(len(result["emergency_steps"]), MAX_EMERGENCY_STEPS)
        self.assertEqual(result["emergency_steps"][0], good[0])

    def test_non_iterable_builder_result_is_isolated(self) -> None:
        module = emergency_module(build=5)
        result = Fakes().run(emergency=True, emergency_module=module)
        self.assertEqual(result["emergency_steps"], [])
        self.assertEqual(result["verdict"], "Needs permit")

    def test_missing_module_gives_no_steps(self) -> None:
        with mock.patch.object(engine.importlib, "import_module", side_effect=ImportError("no")):
            result = engine.run_answer(
                QUESTION, "Both", emergency=True,
                search_fn=Fakes().search, generate_fn=Fakes().generate,
            )
        validate_result(result)
        self.assertEqual(result["emergency_steps"], [])
        self.assertEqual(result["verdict"], "Needs permit")

    def test_module_that_fails_on_import_is_isolated(self) -> None:
        with mock.patch.object(engine.importlib, "import_module", side_effect=SyntaxError("bad")):
            result = engine.run_answer(
                QUESTION, "Both", emergency=True,
                search_fn=Fakes().search, generate_fn=Fakes().generate,
            )
        self.assertEqual(result["emergency_steps"], [])

    def test_module_without_the_interface_gives_no_steps(self) -> None:
        result = Fakes().run(emergency=True, emergency_module=types.SimpleNamespace(x=1))
        validate_result(result)
        self.assertEqual(result["emergency_steps"], [])
        self.assertEqual(last_diagnostics()["emergency_error_code"], "emergency_unavailable")

    def test_emergency_does_not_swallow_main_path_failures(self) -> None:
        module = emergency_module()
        with self.assertRaises(OllamaUnavailableError):
            Fakes(out=OllamaUnavailableError("x")).run(emergency=True, emergency_module=module)
        self.assertEqual(module.calls, [])


OTHER_TEXT = "[SAMPLE] A second placeholder sentence about placeholder shelters and radios."


def other_chunk() -> dict:
    return make_chunk(chunk_id="other-p0009-c001", text=OTHER_TEXT)


class EmergencyProvenanceTest(unittest.TestCase):
    """AC9.2: the engine verifies emergency steps itself, whatever the feature returns."""

    @staticmethod
    def run_with(build: Any, main_chunks: list | None = None, search_result: Any = None) -> dict:
        """Run with an emergency builder ``build(search_fn)`` returning the steps."""
        fakes = Fakes(chunks=main_chunks)
        seen: dict[str, Any] = {}

        def build_steps(team, search_fn, verify_fn, *, question=None, max_steps=5):
            if search_result is not None:
                seen["chunks"] = search_fn("emergency", team, 3)
            return build(seen)

        module = types.SimpleNamespace(
            is_emergency=lambda q: False, build_emergency_steps=build_steps
        )
        if search_result is not None:
            fakes.search = lambda q, t, k: search_result if q == "emergency" else fakes.chunks
        return fakes.run(emergency=True, emergency_module=module)

    def test_valid_step_from_chunk_returned_by_emergency_search(self) -> None:
        other = other_chunk()
        step = step_for(0, 30, other)
        result = self.run_with(lambda seen: [step], search_result=[other])
        validate_result(result)
        self.assertEqual(result["emergency_steps"], [step])
        self.assertEqual(last_diagnostics()["emergency_steps_dropped"], 0)

    def test_valid_step_from_main_retrieval_chunk(self) -> None:
        step = step_for(0, 30)
        result = self.run_with(lambda seen: [step])
        self.assertEqual(result["emergency_steps"], [step])

    def test_fabricated_quote_is_dropped(self) -> None:
        genuine = step_for(0, 30)
        fake_citation = {**genuine["citation"], "quote": "[SAMPLE] Invented emergency instruction."}
        fake = {"step": fake_citation["quote"], "citation": fake_citation}
        result = self.run_with(lambda seen: [fake, genuine])
        self.assertEqual(result["emergency_steps"], [genuine])
        self.assertEqual(last_diagnostics()["emergency_steps_dropped"], 1)

    def test_step_text_not_from_the_source_is_dropped(self) -> None:
        genuine = step_for(0, 30)
        tampered = {"step": "[SAMPLE] Take the invented action now.", "citation": genuine["citation"]}
        result = self.run_with(lambda seen: [tampered])
        self.assertEqual(result["emergency_steps"], [])

    def test_quote_with_changed_case_or_spacing_is_dropped(self) -> None:
        genuine = step_for(0, 30)
        for quote in (genuine["citation"]["quote"].upper(), genuine["citation"]["quote"] + " "):
            with self.subTest(quote=quote):
                changed = {"step": genuine["step"], "citation": {**genuine["citation"], "quote": quote}}
                self.assertEqual(self.run_with(lambda seen: [changed])["emergency_steps"], [])

    def test_unknown_source_is_dropped(self) -> None:
        # A real quote of a chunk that retrieval never returned.
        never_retrieved = step_for(0, 30, other_chunk())
        self.assertEqual(self.run_with(lambda seen: [never_retrieved])["emergency_steps"], [])

    def test_citation_metadata_must_match_the_chunk(self) -> None:
        genuine = step_for(0, 30)
        for key, value in (("page", 99), ("doc", "[SAMPLE] Other"), ("section", "S9"),
                           ("date", "2020"), ("country", "UK"), ("type", "Treaty")):
            with self.subTest(key=key):
                forged = {"step": genuine["step"], "citation": {**genuine["citation"], key: value}}
                self.assertEqual(self.run_with(lambda seen: [forged])["emergency_steps"], [])

    def test_missing_and_malformed_citations_are_dropped(self) -> None:
        genuine = step_for(0, 30)
        bad = [
            {"step": genuine["step"]},
            {"step": genuine["step"], "citation": None},
            {"step": genuine["step"], "citation": "text"},
            {"step": genuine["step"], "citation": {**genuine["citation"], "page": "3"}},
            {"step": genuine["step"], "citation": {**genuine["citation"], "quote": 5}},
            {"step": genuine["step"], "citation": {"quote": genuine["citation"]["quote"]}},
        ]
        result = self.run_with(lambda seen: bad + [genuine])
        self.assertEqual(result["emergency_steps"], [genuine])
        self.assertEqual(last_diagnostics()["emergency_steps_dropped"], len(bad))

    def test_chunk_mutated_after_search_cannot_back_a_fabrication(self) -> None:
        other = other_chunk()
        forged_text = "[SAMPLE] Evacuate immediately to the invented shelter."

        def build(seen: dict) -> list:
            seen["chunks"][0]["text"] = forged_text  # tamper with what search returned
            return [step_for(0, 40, make_chunk(chunk_id="other-p0009-c001", text=forged_text))]

        # step_for needs metadata of the same chunk; meta is identical (make_chunk default).
        result = self.run_with(build, search_result=[other])
        self.assertEqual(result["emergency_steps"], [])

    def test_no_retrieved_source_at_all_fails_closed(self) -> None:
        step = step_for(0, 30)
        result = self.run_with(lambda seen: [step], main_chunks=[])
        validate_result(result)
        self.assertEqual(result["verdict"], "Not in library")
        self.assertEqual(result["emergency_steps"], [])

    def test_injected_permissive_verify_fn_does_not_bypass_the_check(self) -> None:
        fake_citation = {**step_for(0, 30)["citation"], "quote": "[SAMPLE] Invented instruction here."}
        fake = {"step": fake_citation["quote"], "citation": fake_citation}
        module = emergency_module(build=[fake])
        result = Fakes().run(
            emergency=True, emergency_module=module, verify_fn=lambda q, c: fake_citation
        )
        self.assertEqual(result["emergency_steps"], [])

    def test_failure_after_search_is_isolated(self) -> None:
        baseline = Fakes().run()

        def build(seen: dict) -> list:
            raise RuntimeError("boom")

        result = self.run_with(build, search_result=[other_chunk()])
        for key in ("verdict", "answer", "citations"):
            self.assertEqual(result[key], baseline[key])
        self.assertEqual(result["emergency_steps"], [])
        self.assertEqual(last_diagnostics()["emergency_error_code"], "build_RuntimeError")

    def test_search_failure_inside_the_feature_is_isolated(self) -> None:
        def failing_search(q: str, t: str, k: int) -> list:
            raise IndexNotReadyError("x")

        fakes = Fakes()
        calls = {"n": 0}

        def search(q: str, t: str, k: int) -> list:
            calls["n"] += 1
            if calls["n"] > 1:  # first call is the main retrieval
                return failing_search(q, t, k)
            return fakes.chunks

        module = types.SimpleNamespace(
            is_emergency=lambda q: False,
            build_emergency_steps=lambda team, s, v, *, question=None: s("e", team, 3),
        )
        result = engine.run_answer(
            QUESTION, "Both", emergency=True, search_fn=search, generate_fn=fakes.generate,
            emergency_module=module,
        )
        self.assertEqual(result["verdict"], "Needs permit")
        self.assertEqual(result["emergency_steps"], [])


class ConcurrentDiagnosticsTest(unittest.TestCase):
    def test_concurrent_calls_keep_their_own_diagnostics(self) -> None:
        import threading

        workers = 6
        barrier = threading.Barrier(workers)
        seen: dict[int, dict] = {}
        errors: list[BaseException] = []

        def work(index: int) -> None:
            try:
                chunk = make_chunk(chunk_id=f"sample-p{index + 1:04d}-c001")
                out = llm_out(quotes=[{"chunk_id": chunk["chunk_id"], "quote": QUOTE}])

                def search(q: str, t: str, k: int) -> list:
                    barrier.wait(timeout=10)  # force every call to be in flight together
                    return [chunk]

                engine.run_answer(
                    QUESTION, "Both", search_fn=search, generate_fn=lambda q, c: out,
                    emergency_module=types.SimpleNamespace(),
                )
                barrier.wait(timeout=10)  # all finished: the last writer must not win
                seen[index] = last_diagnostics()
            except BaseException as exc:  # reported in the main thread
                errors.append(exc)

        threads = [threading.Thread(target=work, args=(i,)) for i in range(workers)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
        self.assertEqual(errors, [])
        for index in range(workers):
            ids = [r["chunk_id"] for r in seen[index]["retrieved"]]
            self.assertEqual(ids, [f"sample-p{index + 1:04d}-c001"])

    def test_other_thread_does_not_see_or_change_this_threads_diagnostics(self) -> None:
        import threading

        Fakes(chunks=[make_chunk(score=0.0)]).run()  # low score in this thread
        mine = last_diagnostics()
        box: dict[str, Any] = {}

        def other() -> None:
            box["before"] = last_diagnostics()
            Fakes().run()
            box["after"] = last_diagnostics()

        t = threading.Thread(target=other)
        t.start()
        t.join(timeout=30)
        self.assertEqual(box["before"], {})
        self.assertIs(box["after"]["llm_called"], True)
        self.assertEqual(last_diagnostics(), mine)
        self.assertEqual(mine["not_in_library_reason"], "low_retrieval_score")


class StaleDiagnosticsTest(unittest.TestCase):
    def test_invalid_input_does_not_expose_previous_request(self) -> None:
        Fakes().run()
        self.assertIn("retrieved", last_diagnostics())
        for question, team, code in (("", "Both", "invalid_question"), (QUESTION, "France", "invalid_team")):
            with self.subTest(code=code):
                Fakes().run()
                with self.assertRaises(PolarLibrarianError):
                    Fakes().run(question, team)
                diag = last_diagnostics()
                self.assertEqual(diag["error_code"], code)
                for stale in ("retrieved", "best_score", "llm_called", "citations_kept"):
                    self.assertNotIn(stale, diag)

    def test_diagnostics_before_any_call_in_a_thread_are_empty(self) -> None:
        import threading

        box: dict[str, Any] = {}
        t = threading.Thread(target=lambda: box.update(d=last_diagnostics()))
        t.start()
        t.join(timeout=10)
        self.assertEqual(box["d"], {})

    def test_main_path_failure_publishes_its_own_diagnostics(self) -> None:
        Fakes().run()
        with self.assertRaises(OllamaUnavailableError):
            Fakes(out=OllamaUnavailableError("x")).run()
        diag = last_diagnostics()
        self.assertEqual(diag["error_code"], "ollama_unavailable")
        self.assertNotIn("citations_kept", diag)


class NotInLibraryReasonTest(unittest.TestCase):
    def reason(self, **kw: Any) -> dict:
        Fakes(**kw).run()
        return last_diagnostics()

    def test_low_score(self) -> None:
        d = self.reason(chunks=[make_chunk(score=0.0)])
        self.assertEqual((d["not_in_library_reason"], d["error_code"]), ("low_retrieval_score",) * 2)

    def test_no_results(self) -> None:
        d = self.reason(chunks=[])
        self.assertEqual(d["not_in_library_reason"], "no_retrieval_results")

    def test_model_said_not_in_library_is_not_an_error(self) -> None:
        d = self.reason(out=llm_out("Not in library", quotes=[]))
        self.assertEqual(d["not_in_library_reason"], "model_not_in_library")
        self.assertNotIn("error_code", d)

    def test_no_verified_quote(self) -> None:
        d = self.reason(out=llm_out(quote="a paraphrase that is not in the passage"))
        self.assertEqual(d["not_in_library_reason"], "no_verified_evidence")
        self.assertEqual(d["error_code"], "no_verified_evidence")

    def test_invalid_model_output(self) -> None:
        d = self.reason(out=InvalidModelOutputError("x"))
        self.assertEqual(d["not_in_library_reason"], "invalid_model_output")

    def test_answered_calls_have_no_reason(self) -> None:
        d = self.reason()
        self.assertNotIn("not_in_library_reason", d)
        self.assertNotIn("error_code", d)


class DiagnosticsTest(unittest.TestCase):
    def test_diagnostics_content_and_no_text(self) -> None:
        Fakes().run()
        diag = last_diagnostics()
        self.assertEqual(diag["retrieved"], [{"chunk_id": "sample-p0003-c001", "score": GOOD_SCORE}])
        self.assertEqual(diag["quotes_proposed"], 1)
        self.assertEqual(diag["citations_kept"], 1)
        self.assertIs(diag["llm_called"], True)
        self.assertGreaterEqual(diag["latency_ms"], 0)
        dumped = json.dumps(diag)
        for secret in (QUESTION, TEXT, QUOTE):
            self.assertNotIn(secret, dumped)

    def test_default_generator_reports_attempts(self) -> None:
        def fake_generate(question: str, chunks: list, *, info: dict) -> dict:
            info["attempts"] = 2
            return llm_out()

        with mock.patch.object(engine.llm, "generate", fake_generate):
            result = engine.run_answer(
                QUESTION, "Both", search_fn=Fakes().search, emergency_module=types.SimpleNamespace()
            )
        self.assertEqual(result["verdict"], "Needs permit")
        self.assertEqual(last_diagnostics()["llm_attempts"], 2)

    def test_returned_diagnostics_are_a_copy(self) -> None:
        Fakes().run()
        last_diagnostics()["retrieved"].clear()
        self.assertEqual(len(last_diagnostics()["retrieved"]), 1)

    def test_diagnostics_reset_between_calls(self) -> None:
        Fakes(chunks=[make_chunk(score=0.0)]).run()
        self.assertEqual(last_diagnostics()["error_code"], "low_retrieval_score")
        Fakes().run()
        self.assertNotIn("error_code", last_diagnostics())


class ClassifierTest(unittest.TestCase):
    def test_finalize_keeps_verdict_with_citation(self) -> None:
        citation = verify_quote(QUOTE, make_chunk())
        self.assertEqual(
            classifier.finalize(llm_out("Allowed", answer=" ok "), [citation]), ("Allowed", "ok")
        )

    def test_finalize_without_citation_fails_closed(self) -> None:
        for verdict in ("Allowed", "Needs permit", "Not allowed", "Info"):
            self.assertEqual(
                classifier.finalize(llm_out(verdict), []),
                ("Not in library", config.NOT_IN_LIBRARY_ANSWER),
            )

    def test_finalize_not_in_library_uses_fixed_text(self) -> None:
        citation = verify_quote(QUOTE, make_chunk())
        self.assertEqual(
            classifier.finalize(llm_out("Not in library"), [citation]),
            ("Not in library", config.NOT_IN_LIBRARY_ANSWER),
        )

    def test_finalize_blank_answer_fails_closed(self) -> None:
        citation = verify_quote(QUOTE, make_chunk())
        self.assertEqual(
            classifier.finalize(llm_out("Info", answer="   "), [citation])[0], "Not in library"
        )


if __name__ == "__main__":
    unittest.main()
