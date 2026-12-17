"""Tests for the deterministic stub ``answer()`` (task T3).

Runs with the standard library: ``python -m unittest discover -s core/tests -t .``
"""

from __future__ import annotations

import json
import sys
import unittest

from core import InvalidQuestionError, InvalidTeamError, answer, validate_result
from core.config import MAX_QUESTION_CHARS


class AnswerStubTest(unittest.TestCase):
    QUESTION = "Can I fly a drone near the station?"

    def test_two_argument_call_works(self) -> None:
        validate_result(answer(self.QUESTION, "India"))

    def test_emergency_false_and_true_work(self) -> None:
        for flag in (False, True):
            with self.subTest(emergency=flag):
                validate_result(answer(self.QUESTION, "UK", emergency=flag))

    def test_emergency_is_keyword_only(self) -> None:
        with self.assertRaises(TypeError):
            answer(self.QUESTION, "UK", True)  # type: ignore[misc]

    def test_result_content(self) -> None:
        for team in ("India", "UK", "Both"):
            for flag in (False, True):
                with self.subTest(team=team, emergency=flag):
                    result = answer(self.QUESTION, team, emergency=flag)
                    self.assertEqual(result["verdict"], "Not in library")
                    self.assertEqual(
                        result["answer"], "[SAMPLE] Stub engine: no real retrieval was performed."
                    )
                    self.assertEqual(result["citations"], [])
                    self.assertEqual(result["emergency_steps"], [])
                    self.assertEqual(
                        set(result), {"verdict", "answer", "citations", "emergency_steps"}
                    )
                    validate_result(result)

    def test_repeated_calls_are_identical(self) -> None:
        first = answer(self.QUESTION, "Both")
        second = answer(self.QUESTION, "Both")
        self.assertEqual(first, second)
        self.assertEqual(json.dumps(first, sort_keys=True), json.dumps(second, sort_keys=True))

    def test_results_do_not_share_mutable_state(self) -> None:
        first = answer(self.QUESTION, "India")
        first["citations"].append({})  # type: ignore[arg-type]
        self.assertEqual(answer(self.QUESTION, "India")["citations"], [])

    def test_empty_and_whitespace_questions_rejected(self) -> None:
        for question in ("", " ", "   ", "\t", "\n", " \t\r\n "):
            with self.subTest(question=question):
                with self.assertRaises(InvalidQuestionError):
                    answer(question, "India")

    def test_question_length_boundary(self) -> None:
        validate_result(answer("a" * MAX_QUESTION_CHARS, "India"))
        with self.assertRaises(InvalidQuestionError):
            answer("a" * (MAX_QUESTION_CHARS + 1), "India")

    def test_invalid_teams_rejected(self) -> None:
        for team in ("", "india", "INDIA", "Both ", "France", "International", None, 1, ["India"]):
            with self.subTest(team=team):
                with self.assertRaises(InvalidTeamError):
                    answer(self.QUESTION, team)  # type: ignore[arg-type]

    def test_invalid_question_types_rejected(self) -> None:
        for question in (None, 1, 1.5, b"bytes", ["q"], {"q": 1}, True):
            with self.subTest(question=question):
                with self.assertRaises(InvalidQuestionError):
                    answer(question, "India")  # type: ignore[arg-type]

    def test_question_checked_before_team(self) -> None:
        with self.assertRaises(InvalidQuestionError):
            answer("", "France")

    def test_no_external_service_modules_loaded(self) -> None:
        # Importing and calling the stub must not pull in Ollama or ChromaDB.
        answer(self.QUESTION, "India")
        for name in ("ollama", "chromadb"):
            self.assertNotIn(name, sys.modules)


if __name__ == "__main__":
    unittest.main()
