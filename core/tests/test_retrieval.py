"""Tests for retrieval (task T7).

All chunk text is clearly marked [SAMPLE]. It is placeholder text, not regulation.
Runs with the standard library: ``python -m unittest discover -s core/tests -t .``

Two kinds of test live here:

* Fake-collection tests run in this process. They never import ``chromadb`` or
  ``ollama`` (other core tests assert those modules stay unloaded).
* Real-Chroma tests (``RealChromaTest``) use an actual Chroma collection in a
  temporary directory with fixed vectors. They run in a child Python process so
  that importing ``chromadb`` cannot leak into this process. One wrapper test
  starts that child and fails if it fails or runs too few tests.

Nothing here starts Ollama or validates a real Ollama server. The Ollama error
mapping is exercised against a fake ``ollama`` module only.
"""

from __future__ import annotations

import gc
import importlib.util
import math
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from typing import Any, Optional
from unittest import mock

from core import config
from core import retrieval
from core.errors import (
    IndexNotReadyError,
    InvalidQuestionError,
    InvalidTeamError,
    OllamaUnavailableError,
)
from core.retrieval import distance_to_score, passes_threshold, search

REAL_ENV = "POLAR_RETRIEVAL_REAL_CHROMA"
IN_CHILD = os.environ.get(REAL_ENV) == "1"
MIN_REAL_TESTS = 10

EXPECTED_FILTERS = {
    "India": ["India", "International"],
    "UK": ["UK", "International"],
    "Both": ["India", "UK", "International"],
}


def _meta(country: str, doc_id: str = "doc-sample", page: int = 1) -> dict[str, Any]:
    return {
        "doc_id": doc_id,
        "doc": "[SAMPLE] Placeholder Guide",
        "country": country,
        "type": "Guide",
        "date": "2000-01-01",
        "page": page,
        "section": "",
    }


def _embed(query: str) -> list[float]:
    return [1.0, 0.0, 0.0]


class FakeCollection:
    """Chroma-like collection. ``query`` records its arguments and honours ``where``."""

    def __init__(
        self,
        rows: list[tuple[str, str, float]] = (),  # type: ignore[assignment]
        *,
        metadata: Any = "default",
        count: Optional[int] = None,
        raw: Any = None,
        ignore_where: bool = False,
        query_error: Optional[BaseException] = None,
        count_error: Optional[BaseException] = None,
    ) -> None:
        self.rows = list(rows)
        self.metadata = (
            {"hnsw:space": "cosine", "embed_model": config.EMBED_MODEL}
            if metadata == "default"
            else metadata
        )
        self._count = len(self.rows) if count is None else count
        self.raw = raw
        self.ignore_where = ignore_where
        self.query_error = query_error
        self.count_error = count_error
        self.calls: list[dict[str, Any]] = []

    def count(self) -> int:
        if self.count_error:
            raise self.count_error
        return self._count

    def query(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if self.query_error:
            raise self.query_error
        if self.raw is not None:
            return self.raw
        allowed = kwargs["where"]["country"]["$in"]
        rows = [r for r in self.rows if self.ignore_where or r[1] in allowed]
        rows = rows[: kwargs["n_results"]]
        return {
            "ids": [[r[0] for r in rows]],
            "documents": [[f"[SAMPLE] text of {r[0]}" for r in rows]],
            "metadatas": [[_meta(r[1], doc_id=f"doc-{r[0]}") for r in rows]],
            "distances": [[r[2] for r in rows]],
        }


ROWS = [
    ("c-uk", "UK", 0.5),
    ("c-india", "India", 0.2),
    ("c-intl", "International", 0.35),
]


class FilterAndShapeTest(unittest.TestCase):
    def test_country_filter_is_exact_for_each_team(self) -> None:
        for team, countries in EXPECTED_FILTERS.items():
            with self.subTest(team=team):
                coll = FakeCollection(ROWS)
                search("sample question", team, collection=coll, embed_fn=_embed)  # type: ignore[arg-type]
                self.assertEqual(coll.calls[0]["where"], {"country": {"$in": countries}})

    def test_filtered_rows_are_returned_per_team(self) -> None:
        expected = {
            "India": {"c-india", "c-intl"},
            "UK": {"c-uk", "c-intl"},
            "Both": {"c-uk", "c-india", "c-intl"},
        }
        for team, ids in expected.items():
            with self.subTest(team=team):
                result = search("q", team, collection=FakeCollection(ROWS), embed_fn=_embed)  # type: ignore[arg-type]
                self.assertEqual({c["chunk_id"] for c in result}, ids)

    def test_chunk_outside_filter_is_dropped_even_if_collection_ignores_where(self) -> None:
        coll = FakeCollection(ROWS, ignore_where=True)
        with self.assertLogs(retrieval._LOG, level="WARNING") as logs:
            result = search("q", "UK", collection=coll, embed_fn=_embed)
        self.assertEqual({c["chunk_id"] for c in result}, {"c-uk", "c-intl"})
        self.assertEqual(len(logs.records), 1)
        self.assertNotIn("sample", logs.output[0].lower())

    def test_query_arguments(self) -> None:
        coll = FakeCollection(ROWS)
        seen: list[str] = []

        def embed(query: str) -> list[float]:
            seen.append(query)
            return [0.5, 0.25, 0.0]

        search("sample question", "Both", 2, collection=coll, embed_fn=embed)
        call = coll.calls[0]
        self.assertEqual(seen, ["sample question"])
        self.assertEqual(call["query_embeddings"], [[0.5, 0.25, 0.0]])
        self.assertEqual(call["n_results"], 2)
        self.assertEqual(
            sorted(call["include"]), sorted(["documents", "metadatas", "distances"])
        )

    def test_default_k_and_n_results_never_exceed_count(self) -> None:
        many = [(f"c{i}", "India", 0.1 + i / 100) for i in range(10)]
        coll = FakeCollection(many)
        search("q", "India", collection=coll, embed_fn=_embed)
        self.assertEqual(coll.calls[0]["n_results"], config.TOP_K)
        small = FakeCollection(ROWS)
        search("q", "Both", 50, collection=small, embed_fn=_embed)
        self.assertEqual(small.calls[0]["n_results"], len(ROWS))

    def test_record_shape(self) -> None:
        result = search("q", "Both", collection=FakeCollection(ROWS), embed_fn=_embed)
        for chunk in result:
            self.assertEqual(set(chunk), {"chunk_id", "text", "score", "meta"})
            self.assertEqual(
                set(chunk["meta"]),
                {"doc_id", "doc", "country", "type", "date", "page", "section"},
            )
            self.assertEqual(chunk["meta"]["doc_id"], f"doc-{chunk['chunk_id']}")
            self.assertEqual(chunk["text"], f"[SAMPLE] text of {chunk['chunk_id']}")
            self.assertIsInstance(chunk["score"], float)

    def test_extra_metadata_keys_are_not_passed_on(self) -> None:
        raw = FakeCollection(ROWS[:1]).query(where={"country": {"$in": ["UK"]}}, n_results=1)
        raw["metadatas"][0][0]["extra"] = "x"
        coll = FakeCollection(ROWS[:1], raw=raw)
        chunk = search("q", "UK", collection=coll, embed_fn=_embed)[0]
        self.assertNotIn("extra", chunk["meta"])


class ScoreTest(unittest.TestCase):
    def test_distance_to_score(self) -> None:
        self.assertEqual(distance_to_score(0.0), 1.0)
        self.assertEqual(distance_to_score(1.0), 0.0)
        self.assertEqual(distance_to_score(0.25), 0.75)
        self.assertEqual(distance_to_score(1.5), -0.5)
        self.assertEqual(distance_to_score(2.0), -1.0)

    def test_results_sorted_by_descending_score(self) -> None:
        result = search("q", "Both", collection=FakeCollection(ROWS), embed_fn=_embed)
        scores = [c["score"] for c in result]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertEqual([c["chunk_id"] for c in result], ["c-india", "c-intl", "c-uk"])

    def test_equal_scores_are_ordered_by_chunk_id(self) -> None:
        rows = [("b", "India", 0.5), ("a", "India", 0.5), ("c", "India", 0.4)]
        result = search("q", "India", collection=FakeCollection(rows), embed_fn=_embed)
        self.assertEqual([c["chunk_id"] for c in result], ["c", "a", "b"])

    def test_scores_come_from_distance_to_score_only(self) -> None:
        with mock.patch.object(retrieval, "distance_to_score", side_effect=lambda d: 100.0 + d):
            result = search("q", "Both", collection=FakeCollection(ROWS), embed_fn=_embed)
        by_id = {c["chunk_id"]: c["score"] for c in result}
        self.assertEqual(by_id, {"c-uk": 100.5, "c-india": 100.2, "c-intl": 100.35})

    def test_no_distance_leaves_the_module(self) -> None:
        result = search("q", "Both", collection=FakeCollection(ROWS), embed_fn=_embed)
        for chunk in result:
            self.assertNotIn("distance", chunk)
            self.assertNotIn("distance", chunk["meta"])

    def test_distance_above_one_gives_negative_score_that_fails_the_gate(self) -> None:
        rows = [("far", "India", 1.25)]
        result = search("q", "India", collection=FakeCollection(rows), embed_fn=_embed)
        self.assertEqual(len(result), 1)
        self.assertLess(result[0]["score"], 0)
        self.assertEqual(result[0]["score"], -0.25)
        self.assertFalse(passes_threshold(result[0]["score"]))


class ThresholdTest(unittest.TestCase):
    def test_equality_passes(self) -> None:
        self.assertTrue(passes_threshold(config.MIN_RETRIEVAL_SCORE))
        with mock.patch.object(retrieval, "MIN_RETRIEVAL_SCORE", 0.75):
            exact = distance_to_score(0.25)
            self.assertEqual(exact, 0.75)
            self.assertTrue(passes_threshold(exact))

    def test_below_threshold_fails(self) -> None:
        with mock.patch.object(retrieval, "MIN_RETRIEVAL_SCORE", 0.75):
            self.assertFalse(passes_threshold(0.7499999))
            self.assertFalse(passes_threshold(0.0))
            self.assertFalse(passes_threshold(-1.0))

    def test_above_threshold_passes(self) -> None:
        self.assertTrue(passes_threshold(1.0))
        self.assertTrue(passes_threshold(config.MIN_RETRIEVAL_SCORE + 0.01))

    def test_nan_never_passes(self) -> None:
        self.assertFalse(passes_threshold(math.nan))


class InputValidationTest(unittest.TestCase):
    def test_invalid_team_raises_before_any_work(self) -> None:
        for team in ("", "india", "INDIA", "France", "International", None, 1, ["India"]):
            with self.subTest(team=team):
                coll = FakeCollection(ROWS)
                calls: list[str] = []
                with self.assertRaises(InvalidTeamError):
                    search("q", team, collection=coll, embed_fn=lambda q: calls.append(q) or [1.0])  # type: ignore[arg-type]
                self.assertEqual(coll.calls, [])
                self.assertEqual(calls, [])

    def test_invalid_query_raises(self) -> None:
        for query in ("", "   ", "\n", None, 5, b"q", ["q"]):
            with self.subTest(query=query):
                with self.assertRaises(InvalidQuestionError):
                    search(query, "India", collection=FakeCollection(ROWS), embed_fn=_embed)  # type: ignore[arg-type]

    def test_invalid_k_raises(self) -> None:
        for k in (0, -1, 1.5, "6", None, True):
            with self.subTest(k=k):
                with self.assertRaises(ValueError):
                    search("q", "India", k, collection=FakeCollection(ROWS), embed_fn=_embed)  # type: ignore[arg-type]


class IndexNotReadyTest(unittest.TestCase):
    def _assert_not_ready(self, coll: FakeCollection) -> None:
        calls: list[str] = []
        with self.assertRaises(IndexNotReadyError):
            search("q", "Both", collection=coll, embed_fn=lambda q: calls.append(q) or [1.0])  # type: ignore[arg-type]
        self.assertEqual(coll.calls, [])
        self.assertEqual(calls, [], "the embedder must not run for an unusable index")

    def test_empty_collection(self) -> None:
        self._assert_not_ready(FakeCollection([], count=0))

    def test_missing_or_unusable_embed_model_metadata(self) -> None:
        for metadata in (None, {}, {"hnsw:space": "cosine"}, {"embed_model": ""},
                         {"embed_model": 5}, {"embed_model": None}, "not a dict"):
            with self.subTest(metadata=metadata):
                self._assert_not_ready(FakeCollection(ROWS, metadata=metadata))

    def test_embed_model_mismatch(self) -> None:
        other = config.EMBED_MODEL + "-other"
        with self.assertRaises(IndexNotReadyError) as ctx:
            search("q", "Both", collection=FakeCollection(ROWS, metadata={"embed_model": other}),
                   embed_fn=_embed)
        self.assertIn(other, str(ctx.exception))
        self.assertIn(config.EMBED_MODEL, str(ctx.exception))

    def test_storage_errors_become_index_not_ready(self) -> None:
        err = sqlite3.DatabaseError("sample failure")
        with self.assertRaises(IndexNotReadyError):
            search("q", "Both", collection=FakeCollection(ROWS, count_error=err), embed_fn=_embed)
        with self.assertRaises(IndexNotReadyError):
            search("q", "Both", collection=FakeCollection(ROWS, query_error=err), embed_fn=_embed)
        with self.assertRaises(IndexNotReadyError):
            search("q", "Both", collection=FakeCollection(ROWS, query_error=ValueError("dim")),
                   embed_fn=_embed)

    def test_malformed_results_fail_closed(self) -> None:
        def raw(**changes: Any) -> dict[str, Any]:
            base = {
                "ids": [["a"]],
                "documents": [["[SAMPLE] text"]],
                "metadatas": [[_meta("India")]],
                "distances": [[0.2]],
            }
            base.update(changes)
            return base

        def with_meta(**changes: Any) -> dict[str, Any]:
            meta = _meta("India")
            meta.update(changes)
            return raw(metadatas=[[meta]])

        missing_key = _meta("India")
        del missing_key["doc_id"]
        cases = {
            "not a dict": "garbage",
            "missing distances": {k: v for k, v in raw().items() if k != "distances"},
            "empty outer list": raw(ids=[]),
            "length mismatch": raw(ids=[["a", "b"]]),
            "nan distance": raw(distances=[[math.nan]]),
            "inf distance": raw(distances=[[math.inf]]),
            "bool distance": raw(distances=[[True]]),
            "string distance": raw(distances=[["0.2"]]),
            "none text": raw(documents=[[None]]),
            "empty id": raw(ids=[[""]]),
            "meta none": raw(metadatas=[[None]]),
            "meta missing key": raw(metadatas=[[missing_key]]),
            "bad country": with_meta(country="France"),
            "page zero": with_meta(page=0),
            "page bool": with_meta(page=True),
            "page string": with_meta(page="3"),
            "empty doc": with_meta(doc=""),
            "section none": with_meta(section=None),
        }
        for name, payload in cases.items():
            with self.subTest(case=name):
                coll = FakeCollection(ROWS, raw=payload)
                with self.assertRaises(IndexNotReadyError):
                    search("q", "India", collection=coll, embed_fn=_embed)

    def test_missing_index_directory_is_not_created(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "no-such-index"
            with mock.patch.object(retrieval, "CHROMA_DIR", missing):
                with self.assertRaises(IndexNotReadyError):
                    search("q", "India", embed_fn=_embed)
            self.assertFalse(missing.exists())

    def test_chromadb_not_installed_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(retrieval, "CHROMA_DIR", Path(tmp)):
                with mock.patch.dict(sys.modules, {"chromadb": None}):
                    with self.assertRaises(IndexNotReadyError) as ctx:
                        search("q", "India", embed_fn=_embed)
        self.assertIn("chromadb", str(ctx.exception))


class EmbeddingTest(unittest.TestCase):
    def test_unusable_embeddings_are_rejected(self) -> None:
        for vector in ([], None, "abc", [math.nan], [math.inf], [True], ["x"], 5, b"\x01"):
            with self.subTest(vector=vector):
                coll = FakeCollection(ROWS)
                with self.assertRaises(OllamaUnavailableError):
                    search("q", "Both", collection=coll, embed_fn=lambda q, v=vector: v)  # type: ignore[arg-type,misc]
                self.assertEqual(coll.calls, [])

    def test_injected_embedder_error_propagates(self) -> None:
        def boom(query: str) -> list[float]:
            raise OllamaUnavailableError("sample failure")

        with self.assertRaises(OllamaUnavailableError):
            search("q", "Both", collection=FakeCollection(ROWS), embed_fn=boom)

    def test_integer_and_tuple_embeddings_are_accepted(self) -> None:
        coll = FakeCollection(ROWS)
        search("q", "Both", collection=coll, embed_fn=lambda q: (1, 0, 0))
        self.assertEqual(coll.calls[0]["query_embeddings"], [[1.0, 0.0, 0.0]])


def _fake_ollama(
    *,
    response: Any = None,
    error: Optional[BaseException] = None,
    status_code: Optional[int] = None,
) -> tuple[types.ModuleType, list[dict[str, Any]]]:
    """Return a fake ``ollama`` module and the list that records its calls.

    ``status_code`` makes ``embed`` raise the module's own ``ResponseError``.
    """
    calls: list[dict[str, Any]] = []

    class ResponseError(Exception):
        def __init__(self, error: str, status_code: int = -1) -> None:
            super().__init__(error)
            self.status_code = status_code

    class Client:
        def __init__(self, **kwargs: Any) -> None:
            calls.append({"client": kwargs})

        def embed(self, **kwargs: Any) -> Any:
            calls.append({"embed": kwargs})
            if status_code is not None:
                raise ResponseError("sample failure", status_code)
            if error is not None:
                raise error
            return {"embeddings": [[0.25, 0.5]]} if response is None else response

    module = types.ModuleType("ollama")
    module.ResponseError = ResponseError  # type: ignore[attr-defined]
    module.Client = Client  # type: ignore[attr-defined]
    return module, calls


class OllamaMappingTest(unittest.TestCase):
    """Exercises the error mapping against a FAKE ollama module, not a real server."""

    def _embed_with(self, module: Optional[types.ModuleType]) -> list[float]:
        with mock.patch.dict(sys.modules, {"ollama": module}):
            return retrieval._ollama_embed("sample query")

    def test_success_uses_configured_host_and_model(self) -> None:
        module, calls = _fake_ollama()
        self.assertEqual(self._embed_with(module), [0.25, 0.5])
        self.assertEqual(calls[0]["client"]["host"], config.OLLAMA_HOST)
        self.assertEqual(
            calls[1]["embed"],
            {
                "model": config.EMBED_MODEL,
                "input": "sample query",
                "keep_alive": config.EMBED_KEEP_ALIVE,
            },
        )
        self.assertEqual(config.EMBED_KEEP_ALIVE, 0.0)  # default: unload after each query

    def test_search_uses_ollama_when_no_embedder_is_injected(self) -> None:
        module, _ = _fake_ollama()
        coll = FakeCollection(ROWS)
        with mock.patch.dict(sys.modules, {"ollama": module}):
            search("q", "Both", collection=coll)
        self.assertEqual(coll.calls[0]["query_embeddings"], [[0.25, 0.5]])

    def test_model_not_found_names_the_model(self) -> None:
        module, _ = _fake_ollama(status_code=404)
        with self.assertRaises(OllamaUnavailableError) as ctx:
            self._embed_with(module)
        self.assertIn(config.EMBED_MODEL, str(ctx.exception))

    def test_other_response_errors_are_mapped(self) -> None:
        for status in (400, 500, 503):
            with self.subTest(status=status):
                module, _ = _fake_ollama(status_code=status)
                with self.assertRaises(OllamaUnavailableError):
                    self._embed_with(module)

    def test_connection_errors_are_mapped(self) -> None:
        for error in (ConnectionError("refused"), TimeoutError("slow"), OSError("down")):
            with self.subTest(error=type(error).__name__):
                module, _ = _fake_ollama(error=error)
                with self.assertRaises(OllamaUnavailableError) as ctx:
                    self._embed_with(module)
                self.assertIn(config.OLLAMA_HOST, str(ctx.exception))

    def test_httpx_errors_are_mapped(self) -> None:
        try:
            import httpx
        except ImportError:
            self.skipTest("httpx is not installed")
        module, _ = _fake_ollama(error=httpx.ConnectError("refused"))
        with self.assertRaises(OllamaUnavailableError):
            self._embed_with(module)

    def test_unexpected_response_is_mapped(self) -> None:
        for response in ({}, {"embeddings": []}, {"embeddings": None}, [1, 2]):
            with self.subTest(response=response):
                module, _ = _fake_ollama(response=response)
                with self.assertRaises(OllamaUnavailableError):
                    self._embed_with(module)

    def test_missing_ollama_package_is_mapped(self) -> None:
        with self.assertRaises(OllamaUnavailableError) as ctx:
            self._embed_with(None)
        self.assertIn("ollama", str(ctx.exception))


class ModuleImportTest(unittest.TestCase):
    def test_importing_retrieval_does_not_import_chromadb_or_ollama(self) -> None:
        code = (
            "import sys, core.retrieval\n"
            "bad = [m for m in ('chromadb', 'ollama') if m in sys.modules]\n"
            "sys.exit(1 if bad else 0)\n"
        )
        proc = subprocess.run(
            [sys.executable, "-c", code], cwd=config.PROJECT_ROOT, capture_output=True, text=True
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_retrieval_is_not_part_of_the_public_api(self) -> None:
        import core

        self.assertNotIn("search", core.__all__)
        self.assertNotIn("distance_to_score", core.__all__)


# ====================================================================== real Chroma
if IN_CHILD:
    import chromadb

    # (chunk_id, country, vector, cosine similarity to the fixed query vector)
    _QUERY_VECTOR = [1.0, 0.0, 0.0]
    _CHUNKS = [
        ("india-a", "India", [1.0, 0.0, 0.0], 1.0),
        ("india-b", "India", [0.8, 0.6, 0.0], 0.8),
        ("uk-a", "UK", [0.2, math.sqrt(0.96), 0.0], 0.2),
        ("uk-b", "UK", [0.6, 0.8, 0.0], 0.6),
        ("intl-a", "International", [0.9, math.sqrt(0.19), 0.0], 0.9),
        ("intl-b", "International", [0.1, 0.0, math.sqrt(0.99)], 0.1),
    ]
    # All similarities differ, so Chroma's order never depends on how it breaks ties.

    def _fixed_embed(query: str) -> list[float]:
        return list(_QUERY_VECTOR)

    def _build_collection(
        path: Path, *, metadata: Optional[dict[str, Any]] = None, with_chunks: bool = True
    ) -> Any:
        client = retrieval._make_client(path)
        meta = {"hnsw:space": "cosine", "embed_model": config.EMBED_MODEL}
        coll = client.create_collection(
            config.COLLECTION_NAME, metadata=meta if metadata is None else metadata
        )
        if with_chunks:
            coll.add(
                ids=[c[0] for c in _CHUNKS],
                embeddings=[c[2] for c in _CHUNKS],
                documents=[f"[SAMPLE] text of {c[0]}" for c in _CHUNKS],
                metadatas=[_meta(c[1], doc_id=f"doc-{c[0]}") for c in _CHUNKS],
            )
        return coll

    class RealChromaTest(unittest.TestCase):
        """Real Chroma collection, cosine space, fixed vectors, injected embedder."""

        @classmethod
        def setUpClass(cls) -> None:
            cls._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
            cls.root = Path(cls._tmp.name)
            cls.path = cls.root / "index"
            cls.path.mkdir()
            cls.collection = _build_collection(cls.path)
            cls.addClassCleanup(cls._release)

        @classmethod
        def _release(cls) -> None:
            cls.collection = None
            gc.collect()
            chromadb.api.client.SharedSystemClient.clear_system_cache()
            cls._tmp.cleanup()

        def _search(self, team: str, k: int = 10) -> list[Any]:
            return search("[SAMPLE] question", team, k, collection=self.collection,
                          embed_fn=_fixed_embed)  # type: ignore[arg-type]

        def test_uk_never_receives_india_only_chunks(self) -> None:
            result = self._search("UK")
            self.assertEqual({c["meta"]["country"] for c in result}, {"UK", "International"})
            self.assertFalse([c for c in result if c["chunk_id"].startswith("india")])
            self.assertEqual({c["chunk_id"] for c in result},
                             {"uk-a", "uk-b", "intl-a", "intl-b"})

        def test_india_never_receives_uk_only_chunks(self) -> None:
            result = self._search("India")
            self.assertEqual({c["meta"]["country"] for c in result}, {"India", "International"})
            self.assertFalse([c for c in result if c["chunk_id"].startswith("uk")])
            self.assertEqual({c["chunk_id"] for c in result},
                             {"india-a", "india-b", "intl-a", "intl-b"})

        def test_international_is_returned_for_every_team(self) -> None:
            for team in ("India", "UK", "Both"):
                with self.subTest(team=team):
                    countries = {c["meta"]["country"] for c in self._search(team)}
                    self.assertIn("International", countries)

        def test_both_returns_all_three_categories_and_every_chunk(self) -> None:
            result = self._search("Both")
            self.assertEqual({c["meta"]["country"] for c in result},
                             {"India", "UK", "International"})
            self.assertEqual({c["chunk_id"] for c in result}, {c[0] for c in _CHUNKS})

        def test_chroma_applies_the_filter_itself(self) -> None:
            """Query Chroma directly so the post-filter in ``search`` cannot hide a bad filter."""
            for team, countries in EXPECTED_FILTERS.items():
                with self.subTest(team=team):
                    raw = self.collection.query(
                        query_embeddings=[_QUERY_VECTOR], n_results=len(_CHUNKS),
                        where=retrieval._country_filter(team), include=["metadatas"],  # type: ignore[arg-type]
                    )
                    found = {m["country"] for m in raw["metadatas"][0]}
                    self.assertTrue(found)
                    self.assertTrue(found <= set(countries))
                    self.assertEqual(found, set(countries))

        def test_scores_follow_the_cosine_convention_and_are_sorted(self) -> None:
            result = self._search("Both")
            expected = {c[0]: distance_to_score(1.0 - c[3]) for c in _CHUNKS}
            for chunk in result:
                self.assertAlmostEqual(chunk["score"], expected[chunk["chunk_id"]], places=5)
            scores = [c["score"] for c in result]
            self.assertEqual(scores, sorted(scores, reverse=True))
            self.assertEqual([c["chunk_id"] for c in result],
                             ["india-a", "intl-a", "india-b", "uk-b", "uk-a", "intl-b"])

        def test_record_shape_and_text(self) -> None:
            for chunk in self._search("Both"):
                self.assertEqual(set(chunk), {"chunk_id", "text", "score", "meta"})
                self.assertEqual(chunk["meta"]["doc_id"], f"doc-{chunk['chunk_id']}")
                self.assertEqual(chunk["text"], f"[SAMPLE] text of {chunk['chunk_id']}")
                self.assertIsInstance(chunk["meta"]["page"], int)

        def test_k_limits_results_within_the_filter(self) -> None:
            result = self._search("UK", k=2)
            self.assertEqual([c["chunk_id"] for c in result], ["intl-a", "uk-b"])

        def test_search_opens_the_configured_directory(self) -> None:
            with mock.patch.object(retrieval, "CHROMA_DIR", self.path):
                result = search("[SAMPLE] question", "UK", 3, embed_fn=_fixed_embed)
            self.assertEqual([c["chunk_id"] for c in result], ["intl-a", "uk-b", "uk-a"])

        def test_client_telemetry_is_disabled(self) -> None:
            client = retrieval._make_client(self.path)
            self.assertIs(client.get_settings().anonymized_telemetry, False)

        def test_embed_model_mismatch_fails_closed(self) -> None:
            path = self.root / "other-model"
            path.mkdir()
            _build_collection(path, metadata={"hnsw:space": "cosine", "embed_model": "other:1b"})
            with mock.patch.object(retrieval, "CHROMA_DIR", path):
                with self.assertRaises(IndexNotReadyError):
                    search("[SAMPLE] question", "Both", embed_fn=_fixed_embed)

        def test_missing_embed_model_metadata_fails_closed(self) -> None:
            path = self.root / "no-model"
            path.mkdir()
            _build_collection(path, metadata={"hnsw:space": "cosine"})
            with mock.patch.object(retrieval, "CHROMA_DIR", path):
                with self.assertRaises(IndexNotReadyError):
                    search("[SAMPLE] question", "Both", embed_fn=_fixed_embed)

        def test_empty_collection_fails_closed(self) -> None:
            path = self.root / "empty"
            path.mkdir()
            _build_collection(path, with_chunks=False)
            with mock.patch.object(retrieval, "CHROMA_DIR", path):
                with self.assertRaises(IndexNotReadyError):
                    search("[SAMPLE] question", "Both", embed_fn=_fixed_embed)

        def test_directory_without_the_collection_fails_closed(self) -> None:
            path = self.root / "no-collection"
            path.mkdir()
            with mock.patch.object(retrieval, "CHROMA_DIR", path):
                with self.assertRaises(IndexNotReadyError):
                    search("[SAMPLE] question", "Both", embed_fn=_fixed_embed)

        def test_wrong_embedding_dimension_fails_closed(self) -> None:
            with self.assertRaises(IndexNotReadyError):
                search("[SAMPLE] question", "Both", collection=self.collection,
                       embed_fn=lambda q: [1.0, 0.0])  # type: ignore[arg-type]

else:

    @unittest.skipUnless(
        importlib.util.find_spec("chromadb") is not None, "chromadb is not installed"
    )
    class RealChromaIsolatedRunTest(unittest.TestCase):
        """Run ``RealChromaTest`` in a child interpreter and require it to pass."""

        def test_real_chroma_suite_passes_in_a_child_process(self) -> None:
            proc = subprocess.run(
                [sys.executable, "-m", "unittest", "-v",
                 "core.tests.test_retrieval.RealChromaTest"],
                cwd=config.PROJECT_ROOT,
                env={**os.environ, REAL_ENV: "1"},
                capture_output=True,
                text=True,
                timeout=600,
            )
            output = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 0, output)
            ran = re.search(r"Ran (\d+) tests?", output)
            self.assertIsNotNone(ran, output)
            self.assertGreaterEqual(int(ran.group(1)), MIN_REAL_TESTS, output)  # type: ignore[union-attr]
            self.assertNotIn("skipped", output)


if __name__ == "__main__":
    unittest.main()
