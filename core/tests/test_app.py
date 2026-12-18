"""Tests for ``app.py`` wiring (task T22) using Streamlit's headless ``AppTest``.

``core.answer`` is replaced by a fake, so no Ollama or Chroma is used. The teammate modules
``ui.layout``, ``ui.verdict_card``, ``features.qr`` and ``features.emergency`` are hidden
from ``app.py`` in most tests, which exercises its built-in fallbacks and keeps the tests
independent of the teammates' progress. All text is ``[SAMPLE]`` placeholder text.

Runs with the standard library: ``python -m unittest discover -s core/tests -t .``
"""
from __future__ import annotations

import importlib
import os
import unittest
from pathlib import Path
from typing import Any, Callable
from unittest import mock

from streamlit.testing.v1 import AppTest

import core
from core import config, validate_result
from core.errors import InvalidQuestionError, OllamaUnavailableError

APP = str(Path(__file__).resolve().parents[2] / "app.py")
HIDDEN = {"ui.layout", "ui.verdict_card", "features.qr", "features.emergency"}
_real_import = importlib.import_module


def _import(name: str, package: Any = None) -> Any:
    if name in HIDDEN:
        raise ImportError(f"hidden for test: {name}")
    return _real_import(name, package)


CITATION = {
    "doc": "[SAMPLE] Document",
    "country": "International",
    "type": "Guideline",
    "date": "Unknown",
    "page": 7,
    "section": "S2",
    "quote": "[SAMPLE] requires a placeholder form",
}


def sample_result(verdict: str = "Needs permit", steps: list | None = None) -> dict:
    citations = [] if verdict == "Not in library" else [dict(CITATION)]
    return {
        "verdict": verdict,
        "answer": config.NOT_IN_LIBRARY_ANSWER
        if verdict == "Not in library"
        else "[SAMPLE] A form is required.",
        "citations": citations,
        "emergency_steps": steps or [],
    }


class AppTestCase(unittest.TestCase):
    def setUp(self) -> None:
        patches = [
            mock.patch.dict(os.environ, {"POLAR_SKIP_WARMUP": "1"}),
            mock.patch("importlib.import_module", side_effect=_import),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def run_app(self, fake: Callable[..., Any], question: str = "[SAMPLE] question?") -> AppTest:
        with mock.patch.object(core, "answer", fake):
            at = AppTest.from_file(APP, default_timeout=30).run()
            at.text_area[0].set_value(question)
            at.button[0].click().run()
        return at

    @staticmethod
    def texts(at: AppTest) -> str:
        parts = []
        for kind in ("markdown", "success", "warning", "error", "info", "caption", "text"):
            parts.extend(el.value for el in getattr(at, kind))
        return "\n".join(str(p) for p in parts)


class RenderTest(AppTestCase):
    def test_initial_page_has_no_exception_and_a_prompt(self) -> None:
        at = AppTest.from_file(APP, default_timeout=30).run()
        self.assertFalse(at.exception)
        self.assertIn("Ask a question", self.texts(at))
        self.assertEqual(list(at.sidebar.selectbox[0].options), ["India", "UK", "Both"])

    def test_verdict_card_shows_verdict_answer_and_citation(self) -> None:
        at = self.run_app(lambda q, t, *, emergency=False: sample_result())
        self.assertFalse(at.exception)
        text = self.texts(at)
        self.assertIn("NEEDS PERMIT", text)
        self.assertIn("[SAMPLE] A form is required.", text)
        self.assertIn("[SAMPLE] requires a placeholder form", text)
        self.assertIn("page 7", text)
        self.assertIn("Verify against the cited source before acting", text)

    def test_each_verdict_has_its_own_label(self) -> None:
        for verdict, label in [
            ("Allowed", "ALLOWED"),
            ("Needs permit", "NEEDS PERMIT"),
            ("Not allowed", "NOT ALLOWED"),
            ("Info", "INFO"),
            ("Not in library", "NOT IN LIBRARY"),
        ]:
            with self.subTest(verdict=verdict):
                at = self.run_app(lambda q, t, *, emergency=False, v=verdict: sample_result(v))
                self.assertFalse(at.exception)
                self.assertIn(f"**{label}**", self.texts(at))

    def test_result_is_not_modified_by_the_ui(self) -> None:
        result = sample_result()
        snapshot = {**result, "citations": [dict(c) for c in result["citations"]]}
        self.run_app(lambda q, t, *, emergency=False: result)
        self.assertEqual(result, snapshot)
        validate_result(result)


class ArgumentTest(AppTestCase):
    def test_team_and_toggle_are_passed_to_answer(self) -> None:
        calls: list = []

        def fake(q: str, t: str, *, emergency: bool = False) -> dict:
            calls.append((q, t, emergency))
            return sample_result()

        with mock.patch.object(core, "answer", fake):
            at = AppTest.from_file(APP, default_timeout=30).run()
            at.sidebar.selectbox[0].select("UK")
            at.sidebar.toggle[0].set_value(True)
            at.text_area[0].set_value("[SAMPLE] question?")
            at.button[0].click().run()
        self.assertEqual(calls, [("[SAMPLE] question?", "UK", True)])

    def test_default_toggle_is_off(self) -> None:
        calls: list = []

        def fake(q: str, t: str, *, emergency: bool = False) -> dict:
            calls.append(emergency)
            return sample_result()

        self.run_app(fake)
        self.assertEqual(calls, [False])


class EmergencyDisplayTest(AppTestCase):
    def test_active_without_steps_says_so_plainly(self) -> None:
        def fake(q: str, t: str, *, emergency: bool = False) -> dict:
            return sample_result("Not in library")

        with mock.patch.object(core, "answer", fake):
            at = AppTest.from_file(APP, default_timeout=30).run()
            at.sidebar.toggle[0].set_value(True)
            at.text_area[0].set_value("[SAMPLE] q")
            at.button[0].click().run()
        text = self.texts(at)
        self.assertIn("No verified emergency passage was found", text)
        self.assertIn("does not replace calling emergency services", text)

    def test_steps_are_shown_with_their_source(self) -> None:
        step = {"step": "[SAMPLE] Do the placeholder thing.", "citation": dict(CITATION)}

        def fake(q: str, t: str, *, emergency: bool = False) -> dict:
            return sample_result(steps=[step])

        with mock.patch.object(core, "answer", fake):
            at = AppTest.from_file(APP, default_timeout=30).run()
            at.sidebar.toggle[0].set_value(True)
            at.text_area[0].set_value("[SAMPLE] q")
            at.button[0].click().run()
        text = self.texts(at)
        self.assertIn("[SAMPLE] Do the placeholder thing.", text)
        self.assertNotIn("No verified emergency passage", text)

    def test_inactive_mode_shows_no_emergency_block(self) -> None:
        at = self.run_app(lambda q, t, *, emergency=False: sample_result())
        self.assertNotIn("Emergency steps", self.texts(at) + "".join(h.value for h in at.subheader))


class ErrorDisplayTest(AppTestCase):
    def test_project_errors_show_the_user_message_only(self) -> None:
        for error in (InvalidQuestionError("detail-secret"), OllamaUnavailableError("detail-secret")):
            with self.subTest(error=type(error).__name__):

                def fake(q: str, t: str, *, emergency: bool = False, error: Any = error) -> dict:
                    raise error

                at = self.run_app(fake)
                self.assertFalse(at.exception)
                self.assertEqual([e.value for e in at.error], [error.user_message])
                self.assertNotIn("detail-secret", self.texts(at))

    def test_unexpected_error_shows_generic_message_without_traceback(self) -> None:
        def fake(q: str, t: str, *, emergency: bool = False) -> dict:
            raise RuntimeError("internal-secret")

        at = self.run_app(fake)
        self.assertFalse(at.exception)
        self.assertEqual(len(at.error), 1)
        self.assertNotIn("internal-secret", self.texts(at))
        self.assertNotIn("Traceback", self.texts(at))

    def test_empty_question_reaches_the_engine_and_shows_message(self) -> None:
        at = self.run_app(core.engine.answer, question="")
        self.assertFalse(at.exception)
        self.assertEqual([e.value for e in at.error], [InvalidQuestionError().user_message])


MALICIOUS = [
    "![pixel](http://evil.example/pixel.png)",
    "[click me](http://evil.example/login)",
    "<img src='http://evil.example/x.png'>",
    "<script src=http://evil.example/x.js></script>",
    "[ref]: http://evil.example/ref\n![img][ref]",
    "<https://evil.example/auto>",
]
TEXT_LIKE_KINDS = (
    "markdown", "caption", "success", "warning", "error", "info",
    "subheader", "header", "title", "code", "latex",
)


class MarkdownSafetyTest(AppTestCase):
    """Untrusted text (model answer, PDF metadata, quotes) must never be parsed as Markdown."""

    def values(self, at: AppTest, kinds: tuple[str, ...]) -> str:
        return "\n".join(str(el.value) for kind in kinds for el in getattr(at, kind))

    def hostile_result(self, attack: str) -> dict:
        citation = {
            **CITATION,
            "doc": f"[SAMPLE] Doc {attack}",
            "section": f"S {attack}",
            "date": f"2020 {attack}",
            "quote": f"[SAMPLE] quote {attack}",
        }
        step = {"step": f"[SAMPLE] step {attack}", "citation": citation}
        return {
            "verdict": "Info",
            "answer": f"[SAMPLE] answer {attack}",
            "citations": [citation],
            "emergency_steps": [step],
        }

    def run_hostile(self, attack: str) -> AppTest:
        result = self.hostile_result(attack)
        with mock.patch.object(core, "answer", lambda q, t, *, emergency=False: result):
            at = AppTest.from_file(APP, default_timeout=30).run()
            at.sidebar.toggle[0].set_value(True)  # show the emergency block too
            at.text_area[0].set_value("[SAMPLE] q")
            at.button[0].click().run()
        return at

    def test_hostile_markdown_is_shown_only_as_plain_text(self) -> None:
        for attack in MALICIOUS:
            with self.subTest(attack=attack[:30]):
                at = self.run_hostile(attack)
                self.assertFalse(at.exception)
                markdownish = self.values(at, TEXT_LIKE_KINDS)
                self.assertNotIn("evil.example", markdownish)
                self.assertNotIn("![", markdownish)
                plain = self.values(at, ("text",))
                for field in ("answer", "Doc", "quote", "step"):
                    self.assertIn(f"{field} {attack}".split("\n")[0], plain)
                self.assertGreaterEqual(plain.count("evil.example"), 4)  # shown literally

    def test_hostile_text_is_unchanged_so_the_user_sees_what_the_source_says(self) -> None:
        attack = MALICIOUS[0]
        at = self.run_hostile(attack)
        self.assertIn(f"[SAMPLE] answer {attack}", [t.value for t in at.text])

    def test_app_never_enables_raw_html(self) -> None:
        import ast

        tree = ast.parse(Path(APP).read_text(encoding="utf-8"))
        flagged = [
            node.lineno
            for node in ast.walk(tree)
            if isinstance(node, ast.keyword) and node.arg == "unsafe_allow_html"
        ]
        self.assertEqual(flagged, [])
        self.assertNotIn("unsafe_allow_html", Path(APP).read_text(encoding="utf-8"))

    def test_untrusted_fields_are_never_passed_to_markdown_capable_calls(self) -> None:
        # Static check: markdown-capable calls in app.py may only take literals or names of
        # module-level constants, never result/citation data.
        import ast

        source = Path(APP).read_text(encoding="utf-8")
        tree = ast.parse(source)
        risky = {"markdown", "write", "caption", "success", "warning", "error", "info",
                 "subheader", "header", "title"}
        offenders = []
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
                continue
            if node.func.attr not in risky:
                continue
            if node.func.attr in {"success", "warning", "error", "info"} and not node.args:
                continue
            for arg in node.args[:1]:
                text = ast.get_source_segment(source, arg) or ""
                if "result[" in text or "citation[" in text or "step[" in text or "answer" in text:
                    offenders.append((node.lineno, text))
        self.assertEqual(offenders, [])


class WarmUpTest(unittest.TestCase):
    """Warm-up: visible, retried after failure, never repeated after success."""

    def setUp(self) -> None:
        from streamlit import cache_resource

        env = {k: v for k, v in os.environ.items() if k != "POLAR_SKIP_WARMUP"}
        patches = [
            mock.patch.dict(os.environ, env, clear=True),
            mock.patch("importlib.import_module", side_effect=_import),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        cache_resource.clear()
        self.addCleanup(cache_resource.clear)
        self.offset = 0.0
        real = __import__("time").monotonic
        clock = mock.patch("time.monotonic", lambda: real() + self.offset)
        clock.start()
        self.addCleanup(clock.stop)

    @staticmethod
    def load() -> AppTest:
        return AppTest.from_file(APP, default_timeout=30).run()

    def test_failure_is_not_cached_forever_and_retry_button_recovers(self) -> None:
        warm = mock.Mock(side_effect=[OllamaUnavailableError("x"), None])
        with mock.patch("core.llm.warm_up", warm):
            at = self.load()
            self.assertEqual([w.value for w in at.warning], [OllamaUnavailableError().user_message])
            self.assertEqual(warm.call_count, 1)
            at.sidebar.button[0].click().run()
            self.assertEqual(warm.call_count, 2)
            self.assertEqual(list(at.warning), [])
            self.assertEqual(len(at.sidebar.button), 0)

    def test_failed_warm_up_is_retried_automatically_after_the_wait(self) -> None:
        warm = mock.Mock(side_effect=[OllamaUnavailableError("x"), None])
        with mock.patch("core.llm.warm_up", warm):
            at = self.load()
            at.run()  # immediate rerun: inside the wait, must not hit Ollama again
            self.assertEqual(warm.call_count, 1)
            self.assertEqual(len(at.warning), 1)
            self.offset = 31.0  # past WARMUP_RETRY_S
            at.run()
            self.assertEqual(warm.call_count, 2)
            self.assertEqual(list(at.warning), [])

    def test_success_is_not_repeated_on_reruns_or_new_sessions(self) -> None:
        warm = mock.Mock(return_value=None)
        with mock.patch("core.llm.warm_up", warm):
            at = self.load()
            at.run()
            at.text_area[0].set_value("[SAMPLE] q")
            at.run()
            self.load()
        self.assertEqual(warm.call_count, 1)

    def test_spinner_is_visible_while_the_model_loads(self) -> None:
        events: list[str] = []

        class Spinner:
            def __init__(self, text: str, *a: Any, **k: Any) -> None:
                events.append(f"spinner:{text}")

            def __enter__(self) -> None:
                events.append("enter")

            def __exit__(self, *exc: Any) -> None:
                events.append("exit")

        warm = mock.Mock(side_effect=lambda: events.append("warm"))
        with mock.patch("core.llm.warm_up", warm), mock.patch("streamlit.spinner", Spinner):
            self.load()
        self.assertEqual(events[1:], ["enter", "warm", "exit"])
        self.assertIn("Loading the local model", events[0])

    def test_unexpected_warm_up_crash_is_a_warning_not_a_crash(self) -> None:
        with mock.patch("core.llm.warm_up", side_effect=RuntimeError("internal-secret")):
            at = self.load()
        self.assertFalse(at.exception)
        self.assertEqual([w.value for w in at.warning], ["Something went wrong while preparing the answer. Please try again."])

    def test_warm_up_uses_only_the_local_model_call(self) -> None:
        # warm_up is the single outbound call and goes through core.llm (loopback only).
        import inspect

        from core import llm

        self.assertIn("client.generate", inspect.getsource(llm.warm_up))
        self.assertNotIn("http", inspect.getsource(llm.warm_up))

    def test_skip_flag_disables_warm_up(self) -> None:
        warm = mock.Mock()
        with mock.patch.dict(os.environ, {"POLAR_SKIP_WARMUP": "1"}), mock.patch("core.llm.warm_up", warm):
            self.load()
        warm.assert_not_called()


class FailSoftTest(AppTestCase):
    def test_qr_failure_does_not_break_the_card(self) -> None:
        with mock.patch("features.qr_share.make_qr_bytes", side_effect=RuntimeError("qr")):
            at = self.run_app(lambda q, t, *, emergency=False: sample_result())
        self.assertFalse(at.exception)
        self.assertIn("NEEDS PERMIT", self.texts(at))

    def test_qr_png_is_rendered_when_available(self) -> None:
        import io

        from PIL import Image

        buffer = io.BytesIO()
        Image.new("RGB", (8, 8), "white").save(buffer, format="PNG")
        with mock.patch("features.qr_share.make_qr_bytes", return_value=buffer.getvalue()):
            at = self.run_app(lambda q, t, *, emergency=False: sample_result())
        self.assertFalse(at.exception)
        self.assertEqual(len(at.get("image")), 1)
        self.assertEqual(len(at.get("download_button")), 1)

    def test_unreadable_qr_bytes_do_not_break_the_card(self) -> None:
        with mock.patch("features.qr_share.make_qr_bytes", return_value=b"\x89PNG\r\n\x1a\n00"):
            at = self.run_app(lambda q, t, *, emergency=False: sample_result())
        self.assertFalse(at.exception)
        self.assertIn("NEEDS PERMIT", self.texts(at))

    def test_broken_teammate_modules_fall_back(self) -> None:
        def broken(name: str, package: Any = None) -> Any:
            if name in HIDDEN:
                raise SyntaxError("broken teammate module")
            return _real_import(name, package)

        with mock.patch("importlib.import_module", side_effect=broken):
            at = self.run_app(lambda q, t, *, emergency=False: sample_result())
        self.assertFalse(at.exception)
        self.assertIn("NEEDS PERMIT", self.texts(at))

    def test_warm_up_failure_is_a_warning_not_a_crash(self) -> None:
        env = {k: v for k, v in os.environ.items() if k != "POLAR_SKIP_WARMUP"}
        with mock.patch.dict(os.environ, env, clear=True):
            with mock.patch("core.llm.warm_up", side_effect=OllamaUnavailableError("x")):
                from streamlit import cache_resource

                cache_resource.clear()
                at = AppTest.from_file(APP, default_timeout=30).run()
                cache_resource.clear()
        self.assertFalse(at.exception)
        self.assertEqual([w.value for w in at.warning], [OllamaUnavailableError().user_message])


if __name__ == "__main__":
    unittest.main()
