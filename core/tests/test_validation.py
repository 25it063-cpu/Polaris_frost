"""Contract tests for core.types, core.errors, core.config and core.validation.

All text below is clearly marked [SAMPLE]. It is placeholder text, not regulation.
Runs with the standard library: ``python -m unittest discover -s core/tests -t .``
"""

from __future__ import annotations

import copy
import importlib
import os
import unittest
from typing import Any, Callable

from core import (
    COUNTRIES,
    TEAMS,
    VERDICTS,
    InvalidQuestionError,
    PolarLibrarianError,
    ResultContractError,
    validate_result,
)
from core import config
from core.errors import ALL_ERRORS


def sample_citation(**overrides: Any) -> dict:
    citation = {
        "doc": "[SAMPLE] Document",
        "country": "International",
        "type": "Guideline",
        "date": "Unknown",
        "page": 1,
        "section": "",
        "quote": "[SAMPLE] placeholder quotation text",
    }
    citation.update(overrides)
    return citation


def sample_result(verdict: str = "Info", **overrides: Any) -> dict:
    result = {
        "verdict": verdict,
        "answer": "[SAMPLE] placeholder explanation",
        "citations": [] if verdict == "Not in library" else [sample_citation()],
        "emergency_steps": [],
    }
    result.update(overrides)
    return result


class ValidResultsTest(unittest.TestCase):
    def test_every_verdict_with_correct_evidence_is_valid(self) -> None:
        for verdict in VERDICTS:
            with self.subTest(verdict=verdict):
                validate_result(sample_result(verdict))

    def test_every_country_is_valid(self) -> None:
        for country in COUNTRIES:
            with self.subTest(country=country):
                validate_result(sample_result(citations=[sample_citation(country=country)]))

    def test_empty_section_is_valid(self) -> None:
        validate_result(sample_result(citations=[sample_citation(section="")]))

    def test_emergency_steps_valid_with_not_in_library(self) -> None:
        step = {"step": "[SAMPLE] step text", "citation": sample_citation()}
        validate_result(sample_result("Not in library", emergency_steps=[step]))

    def test_emergency_steps_valid_with_other_verdict(self) -> None:
        step = {"step": "[SAMPLE] step text", "citation": sample_citation()}
        validate_result(sample_result("Allowed", emergency_steps=[step]))

    def test_max_sizes_accepted(self) -> None:
        cites = [sample_citation() for _ in range(config.MAX_CITATIONS)]
        step = {"step": "[SAMPLE] s", "citation": sample_citation()}
        steps = [copy.deepcopy(step) for _ in range(config.MAX_EMERGENCY_STEPS)]
        validate_result(sample_result("Info", citations=cites, emergency_steps=steps))

    def test_quote_at_max_length_accepted(self) -> None:
        quote = "x" * config.MAX_QUOTE_CHARS
        validate_result(sample_result(citations=[sample_citation(quote=quote)]))


def _drop(key: str) -> Callable[[dict], None]:
    return lambda r: r.pop(key)


def _set(key: str, value: Any) -> Callable[[dict], None]:
    return lambda r: r.__setitem__(key, value)


def _cite(**kw: Any) -> Callable[[dict], None]:
    return lambda r: r["citations"][0].update(kw)


def _drop_cite_key(key: str) -> Callable[[dict], None]:
    return lambda r: r["citations"][0].pop(key)


def _step(value: Any) -> Callable[[dict], None]:
    return lambda r: r.__setitem__("emergency_steps", [value])


GOOD_STEP = {"step": "[SAMPLE] s", "citation": sample_citation()}

# (description, mutation applied to a valid "Info" result)
MALFORMED: list[tuple[str, Callable[[dict], None]]] = [
    ("missing verdict", _drop("verdict")),
    ("missing answer", _drop("answer")),
    ("missing citations", _drop("citations")),
    ("missing emergency_steps", _drop("emergency_steps")),
    ("extra top-level key", _set("debug", True)),
    ("unknown verdict", _set("verdict", "Maybe")),
    ("verdict wrong case", _set("verdict", "allowed")),
    ("verdict not a string", _set("verdict", 3)),
    ("answer not a string", _set("answer", None)),
    ("answer empty", _set("answer", "")),
    ("answer whitespace", _set("answer", "   \n")),
    ("citations not a list", _set("citations", "none")),
    ("too many citations", _set("citations", [sample_citation()] * (config.MAX_CITATIONS + 1))),
    ("citation not a dict", _set("citations", ["text"])),
    ("citation missing doc", _drop_cite_key("doc")),
    ("citation missing quote", _drop_cite_key("quote")),
    ("citation extra key", _cite(score=0.9)),
    ("citation empty doc", _cite(doc="")),
    ("citation empty type", _cite(type=" ")),
    ("citation empty date", _cite(date="")),
    ("citation empty quote", _cite(quote="")),
    ("citation whitespace quote", _cite(quote="  ")),
    ("citation section not str", _cite(section=None)),
    ("citation unknown country", _cite(country="France")),
    ("citation country 'Both'", _cite(country="Both")),
    ("citation page zero", _cite(page=0)),
    ("citation page negative", _cite(page=-2)),
    ("citation page string", _cite(page="3")),
    ("citation page float", _cite(page=2.0)),
    ("citation page bool", _cite(page=True)),
    ("citation quote too long", _cite(quote="x" * (config.MAX_QUOTE_CHARS + 1))),
    ("emergency_steps not a list", _set("emergency_steps", {})),
    ("too many emergency steps", _set("emergency_steps", [GOOD_STEP] * (config.MAX_EMERGENCY_STEPS + 1))),
    ("step is a string", _step("wash hands")),
    ("step missing citation", _step({"step": "[SAMPLE] s"})),
    ("step missing text", _step({"citation": sample_citation()})),
    ("step extra key", _step({**GOOD_STEP, "order": 1})),
    ("step empty text", _step({"step": "", "citation": sample_citation()})),
    ("step citation invalid", _step({"step": "[SAMPLE] s", "citation": sample_citation(page=0)})),
    ("non-Info verdict without citations", lambda r: (r.__setitem__("verdict", "Allowed"), r.__setitem__("citations", []))),
]


class MalformedResultsTest(unittest.TestCase):
    def test_at_least_25_malformed_cases(self) -> None:
        self.assertGreaterEqual(len(MALFORMED), 25)

    def test_each_malformed_result_is_rejected(self) -> None:
        for description, mutate in MALFORMED:
            with self.subTest(case=description):
                result = sample_result("Info")
                mutate(result)
                with self.assertRaises(ResultContractError):
                    validate_result(result)

    def test_not_in_library_with_citations_rejected(self) -> None:
        result = sample_result("Not in library", citations=[sample_citation()])
        with self.assertRaises(ResultContractError):
            validate_result(result)

    def test_each_evidence_verdict_without_citations_rejected(self) -> None:
        for verdict in VERDICTS:
            if verdict == "Not in library":
                continue
            with self.subTest(verdict=verdict):
                with self.assertRaises(ResultContractError):
                    validate_result(sample_result(verdict, citations=[]))

    def test_non_dict_inputs_rejected(self) -> None:
        for value in (None, [], "result", 5, ("a",)):
            with self.subTest(value=value):
                with self.assertRaises(ResultContractError):
                    validate_result(value)

    def test_error_message_names_failing_path(self) -> None:
        result = sample_result()
        result["citations"][0]["page"] = 0
        with self.assertRaises(ResultContractError) as ctx:
            validate_result(result)
        self.assertIn("result.citations[0].page", str(ctx.exception))

    def test_validation_does_not_mutate_input(self) -> None:
        result = sample_result()
        snapshot = copy.deepcopy(result)
        validate_result(result)
        self.assertEqual(result, snapshot)


class ErrorsTest(unittest.TestCase):
    def test_codes_are_unique_and_messages_present(self) -> None:
        codes = [e.code for e in ALL_ERRORS]
        self.assertEqual(len(codes), len(set(codes)))
        for error_cls in ALL_ERRORS:
            err = error_cls()
            self.assertIsInstance(err, PolarLibrarianError)
            self.assertTrue(err.user_message)
            self.assertNotIn("Traceback", err.user_message)

    def test_custom_user_message_and_detail(self) -> None:
        err = InvalidQuestionError("empty after strip", user_message="Type a question.")
        self.assertEqual(err.user_message, "Type a question.")
        self.assertEqual(err.detail, "empty after strip")


class ConfigTest(unittest.TestCase):
    def test_team_filter_matches_decisions_a1_a2(self) -> None:
        self.assertEqual(set(config.TEAM_COUNTRIES), set(TEAMS))
        self.assertEqual(set(config.TEAM_COUNTRIES["India"]), {"India", "International"})
        self.assertEqual(set(config.TEAM_COUNTRIES["UK"]), {"UK", "International"})
        self.assertEqual(set(config.TEAM_COUNTRIES["Both"]), {"India", "UK", "International"})

    def test_enums_are_exact(self) -> None:
        self.assertEqual(
            VERDICTS, ("Allowed", "Needs permit", "Not allowed", "Info", "Not in library")
        )
        self.assertEqual(TEAMS, ("India", "UK", "Both"))
        self.assertEqual(COUNTRIES, ("India", "UK", "International"))

    def test_default_model_names_are_configuration(self) -> None:
        self.assertTrue(config.LLM_MODEL)
        self.assertTrue(config.EMBED_MODEL)

    def test_non_loopback_ollama_host_rejected(self) -> None:
        for host in ("http://example.com:11434", "https://10.0.0.5:11434", "8.8.8.8:11434"):
            with self.subTest(host=host):
                with self.assertRaises(ValueError):
                    config._loopback_host(host)

    def test_loopback_hosts_accepted(self) -> None:
        for host in ("http://localhost:11434", "http://127.0.0.1:11434"):
            with self.subTest(host=host):
                self.assertEqual(config._loopback_host(host), host)

    def test_schemeless_host_is_normalized_to_http(self) -> None:
        cases = {
            "localhost:11434": "http://localhost:11434",
            "127.0.0.1:11434": "http://127.0.0.1:11434",
            "[::1]:11434": "http://[::1]:11434",
        }
        for host, expected in cases.items():
            with self.subTest(host=host):
                self.assertEqual(config._loopback_host(host), expected)

    def test_explicit_scheme_is_preserved(self) -> None:
        for host in ("http://localhost:11434", "https://localhost:11434"):
            with self.subTest(host=host):
                self.assertEqual(config._loopback_host(host), host)

    def test_schemeless_malformed_hosts_still_rejected(self) -> None:
        for host in ("example.com:11434", "user@localhost:11434", "localhost:abc", "localhost:0"):
            with self.subTest(host=host):
                with self.assertRaises(ValueError):
                    config._loopback_host(host)

    def test_env_override_with_remote_host_fails_at_import(self) -> None:
        old = os.environ.get("POLAR_OLLAMA_HOST")
        os.environ["POLAR_OLLAMA_HOST"] = "http://example.com:11434"
        try:
            with self.assertRaises(ValueError):
                importlib.reload(config)
        finally:
            if old is None:
                del os.environ["POLAR_OLLAMA_HOST"]
            else:
                os.environ["POLAR_OLLAMA_HOST"] = old
            importlib.reload(config)

    def test_malformed_or_unsafe_ollama_hosts_rejected(self) -> None:
        bad = (
            "", "   ", " http://localhost:11434", "ftp://localhost:11434",
            "file://localhost", "ws://localhost:11434",
            "http://user@localhost:11434", "http://user:pw@localhost:11434",
            "http://:pw@localhost:11434",
            "http://localhost:abc", "http://localhost:0", "http://localhost:65536",
            "http://localhost:-1", "http://localhost:",
            "http://", "http://[::1", "http://local host:11434",
            "http://localhost:11434/api", "http://localhost:11434?x=1",
            "http://localhost:11434#frag",
            "http://localhost.example.com:11434", "http://0.0.0.0:11434",
        )
        for host in bad:
            with self.subTest(host=host):
                with self.assertRaises(ValueError):
                    config._loopback_host(host)

    def test_more_loopback_hosts_accepted(self) -> None:
        for host in (
            "https://localhost:11434", "http://LOCALHOST:11434", "http://[::1]:11434",
            "http://127.0.0.2:11434", "http://localhost", "http://localhost:11434/",
            "http://localhost:65535",
        ):
            with self.subTest(host=host):
                self.assertEqual(config._loopback_host(host), host)

    def _reload_with_env(self, name: str, value: str) -> None:
        old = os.environ.get(name)
        os.environ[name] = value
        try:
            importlib.reload(config)
        finally:
            if old is None:
                del os.environ[name]
            else:
                os.environ[name] = old
            importlib.reload(config)

    def test_invalid_generation_timeout_rejected(self) -> None:
        for value in ("0", "-1", "-0.5", "nan", "inf", "-inf", "abc", ""):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    self._reload_with_env("POLAR_GENERATION_TIMEOUT_S", value)

    def test_valid_generation_timeout_accepted(self) -> None:
        self.assertEqual(config._positive_finite_seconds("POLAR_UNSET_TIMEOUT_FOR_TEST", "2.5"), 2.5)
        self.assertGreater(config.GENERATION_TIMEOUT_S, 0)

    def test_empty_model_tags_rejected(self) -> None:
        for name in ("POLAR_LLM_MODEL", "POLAR_EMBED_MODEL"):
            for value in ("", "   ", "\t\n"):
                with self.subTest(name=name, value=value):
                    with self.assertRaises(ValueError):
                        self._reload_with_env(name, value)

    def test_model_tag_env_override_accepted(self) -> None:
        old = os.environ.get("POLAR_LLM_MODEL")
        os.environ["POLAR_LLM_MODEL"] = "custom:1b"
        try:
            importlib.reload(config)
            self.assertEqual(config.LLM_MODEL, "custom:1b")
        finally:
            if old is None:
                del os.environ["POLAR_LLM_MODEL"]
            else:
                os.environ["POLAR_LLM_MODEL"] = old
            importlib.reload(config)

    def test_limits_are_consistent(self) -> None:
        self.assertLess(config.MIN_QUOTE_CHARS, config.MAX_QUOTE_CHARS)
        self.assertGreater(config.MAX_CITATIONS, 0)
        self.assertGreater(config.MAX_EMERGENCY_STEPS, 0)


if __name__ == "__main__":
    unittest.main()
