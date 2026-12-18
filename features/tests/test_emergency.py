"""Unit tests for ``features.emergency``."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any
import unittest
from unittest import mock

from features import emergency


def _make_chunk(
    chunk_id: str,
    text: str,
    *,
    score: float = 0.85,
    doc: str = "[SAMPLE] Polar Safety Manual",
    page: int = 12,
    section: str = "4.1 Emergency",
) -> dict[str, Any]:
    return {
        "chunk_id": chunk_id,
        "text": text,
        "score": score,
        "meta": {
            "doc_id": "sample-safety",
            "doc": doc,
            "country": "International",
            "type": "Procedure",
            "date": "2024-01-01",
            "page": page,
            "section": section,
        },
    }


def _fake_verify(quote: str, chunk: dict[str, Any]) -> dict[str, Any] | None:
    """Fake VerifyFn enforcing substring match and 20..600 char bounds."""
    if not isinstance(quote, str):
        return None
    cleaned = " ".join(quote.split())
    if not 20 <= len(cleaned) <= 600:
        return None
    text = chunk["text"]
    if quote not in text:
        return None
    meta = chunk["meta"]
    return {
        "doc": meta["doc"],
        "country": meta["country"],
        "type": meta["type"],
        "date": meta["date"],
        "page": meta["page"],
        "section": meta["section"],
        "quote": quote,
    }


class IsEmergencyTest(unittest.TestCase):
    def test_detects_emergency_questions(self) -> None:
        prompts = [
            "[SAMPLE] Emergency evacuation procedure for a fuel spill?",
            "[SAMPLE] Team member has severe frostbite and hypothermia.",
            "[SAMPLE] Fire reported inside the generator room!",
            "[SAMPLE] Mayday distress call after crevasse fall.",
            "[SAMPLE] Immediate medevac rules for an injured researcher.",
        ]
        for question in prompts:
            with self.subTest(question=question):
                self.assertTrue(emergency.is_emergency(question))

    def test_ignores_routine_and_empty_questions(self) -> None:
        prompts = [
            "[SAMPLE] Do we need a permit to collect snow samples?",
            "[SAMPLE] Can UK teams operate drones near coastal colonies?",
            "[SAMPLE] What are the annual waste logbook filing dates?",
            "",
            "   ",
        ]
        for question in prompts:
            with self.subTest(question=question):
                self.assertFalse(emergency.is_emergency(question))
        self.assertFalse(emergency.is_emergency(None))  # type: ignore[arg-type]


class BuildEmergencyStepsTest(unittest.TestCase):
    def test_builds_verified_steps_with_injected_callbacks(self) -> None:
        chunk = _make_chunk(
            "c1",
            (
                "1. [SAMPLE] Move all personnel upwind of the spill area immediately.\n"
                "2. [SAMPLE] Notify the station safety officer on VHF channel 16.\n"
                "3. [SAMPLE] Isolate the fuel valve if safe to approach."
            ),
        )
        search_calls: list[tuple[str, str, int]] = []
        verify_calls: list[tuple[str, str]] = []

        def search_fn(query: str, team: str, k: int) -> list[dict[str, Any]]:
            search_calls.append((query, team, k))
            return [chunk]

        def verify_fn(quote: str, target_chunk: dict[str, Any]) -> dict[str, Any] | None:
            verify_calls.append((quote, target_chunk["chunk_id"]))
            return _fake_verify(quote, target_chunk)

        steps = emergency.build_emergency_steps(
            "India",
            search_fn,
            verify_fn,
            question="[SAMPLE] Fuel spill near storage tank",
            max_steps=5,
        )

        self.assertEqual(len(search_calls), 1)
        self.assertEqual(search_calls[0][1], "India")
        self.assertIn("Fuel spill near storage tank", search_calls[0][0])
        self.assertGreater(len(verify_calls), 0)
        self.assertEqual(len(steps), 3)
        for item in steps:
            self.assertEqual(set(item.keys()), {"step", "citation"})
            self.assertEqual(item["step"], item["citation"]["quote"])
            self.assertIn(item["step"], chunk["text"])

    def test_respects_max_steps_and_deduplicates(self) -> None:
        line_a = "[SAMPLE] Contact the station safety officer on emergency radio immediately."
        line_b = "[SAMPLE] Assemble all field personnel at the designated muster point."
        line_c = "[SAMPLE] Record GPS coordinates and wind conditions in the station log."
        chunks = [
            _make_chunk("c1", f"{line_a}\n{line_b}", score=0.9),
            _make_chunk("c2", f"{line_a}\n{line_c}", score=0.8),
        ]

        steps = emergency.build_emergency_steps(
            "Both",
            lambda q, t, k: chunks,
            _fake_verify,
            question="[SAMPLE] Evacuation required",
            max_steps=2,
        )

        self.assertEqual(len(steps), 2)
        texts = [s["step"] for s in steps]
        self.assertEqual(len(set(texts)), 2)

    def test_filters_out_unverified_candidates(self) -> None:
        chunk = _make_chunk(
            "c1",
            (
                "[SAMPLE] Unverified sentence that mock verifier rejects.\n"
                "[SAMPLE] Verified emergency action: evacuate the ice shelf immediately."
            ),
        )

        def selective_verify(quote: str, target_chunk: dict[str, Any]) -> dict[str, Any] | None:
            if "Verified emergency action" not in quote:
                return None
            return _fake_verify(quote, target_chunk)

        steps = emergency.build_emergency_steps(
            "UK",
            lambda q, t, k: [chunk],
            selective_verify,
            question=None,
            max_steps=5,
        )

        self.assertEqual(len(steps), 1)
        self.assertIn("Verified emergency action", steps[0]["step"])

    def test_handles_empty_search_and_zero_max_steps(self) -> None:
        called = False

        def search_fn(query: str, team: str, k: int) -> list[dict[str, Any]]:
            nonlocal called
            called = True
            return []

        self.assertEqual(
            emergency.build_emergency_steps("Both", search_fn, _fake_verify, max_steps=0),
            [],
        )
        self.assertFalse(called)
        self.assertEqual(
            emergency.build_emergency_steps("Both", search_fn, _fake_verify, max_steps=5),
            [],
        )
        self.assertTrue(called)


class RenderEmergencyModeTest(unittest.TestCase):
    def test_renders_callout_steps_and_citation(self) -> None:
        fake_st = mock.MagicMock()
        result = {
            "emergency_steps": [
                {"step": "[SAMPLE] Evacuate upwind immediately."},
                {"step": "[SAMPLE] Alert station safety officer."},
            ],
            "citations": [
                {"doc": "[SAMPLE] Safety Manual", "page": 9, "section": "2.4 Spills"}
            ],
        }
        with mock.patch.object(emergency, "st", fake_st):
            emergency.render_emergency_mode(result)

        fake_st.markdown.assert_called_once()
        html_body = fake_st.markdown.call_args.args[0]
        self.assertTrue(fake_st.markdown.call_args.kwargs.get("unsafe_allow_html"))
        self.assertIn("#D95D1E", html_body)
        self.assertIn("#0F233A", html_body)
        self.assertIn("<ol", html_body)
        self.assertIn("[SAMPLE] Evacuate upwind immediately.", html_body)
        fake_st.caption.assert_called_once_with(
            "Source: [SAMPLE] Safety Manual | p. 9 | Section: 2.4 Spills"
        )

    def test_renders_fallback_when_no_steps(self) -> None:
        fake_st = mock.MagicMock()
        with mock.patch.object(emergency, "st", fake_st):
            emergency.render_emergency_mode({"emergency_steps": [], "citations": []})

        html_body = fake_st.markdown.call_args.args[0]
        self.assertIn("safety officer", html_body.lower())
        fake_st.caption.assert_called_once()


class NoCoreImportsTest(unittest.TestCase):
    def test_emergency_does_not_import_core(self) -> None:
        source = Path(emergency.__file__).read_text(encoding="utf-8")
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertFalse(
                        alias.name == "core" or alias.name.startswith("core."),
                        f"Unexpected core import: {alias.name}",
                    )
            elif isinstance(node, ast.ImportFrom) and node.module:
                self.assertFalse(
                    node.module == "core" or node.module.startswith("core."),
                    f"Unexpected core import: {node.module}",
                )


if __name__ == "__main__":
    unittest.main()
