"""Tests for the quote verifier (task T2).

All text is clearly marked [SAMPLE]. It is placeholder text, not regulation.
Runs with the standard library: ``python -m unittest discover -s core/tests -t .``
"""

from __future__ import annotations

import copy
import sys
import unicodedata
import unittest

import core
from core import verify_quote
from core.config import MAX_CITATIONS, MAX_QUOTE_CHARS, MIN_QUOTE_CHARS
from core.errors import ResultContractError
from core.validation import validate_result
from core.verifier import normalize, verify_quotes

META = {
    "doc_id": "sample-doc",
    "doc": "[SAMPLE] Placeholder Guide",
    "country": "International",
    "type": "Guide",
    "date": "2000-01-01",
    "page": 3,
    "section": "[SAMPLE] Section",
}


def make_chunk(text: str, chunk_id: str = "c1", **meta: object) -> dict:
    return {"chunk_id": chunk_id, "text": text, "score": 0.9, "meta": {**META, **meta}}


PLAIN = "[SAMPLE] Visitors must keep a distance of five metres from the placeholder animals."
QUOTE = "must keep a distance of five metres"


class AcceptTest(unittest.TestCase):
    def test_exact_quote_accepted(self) -> None:
        citation = verify_quote(QUOTE, make_chunk(PLAIN))
        self.assertIsNotNone(citation)
        assert citation is not None
        self.assertEqual(citation["quote"], QUOTE)
        self.assertEqual(citation["doc"], META["doc"])
        self.assertEqual(citation["country"], "International")
        self.assertEqual(citation["page"], 3)
        self.assertEqual(citation["section"], META["section"])
        self.assertNotIn("doc_id", citation)
        self.assertEqual(
            set(citation), {"doc", "country", "type", "date", "page", "section", "quote"}
        )

    def test_citation_passes_validate_result(self) -> None:
        citation = verify_quote(QUOTE, make_chunk(PLAIN))
        validate_result(
            {"verdict": "Info", "answer": "x", "citations": [citation], "emergency_steps": []}
        )

    def test_case_insensitive_match_returns_original_case(self) -> None:
        citation = verify_quote("MUST KEEP A DISTANCE OF FIVE METRES", make_chunk(PLAIN))
        assert citation is not None
        self.assertEqual(citation["quote"], QUOTE)

    def test_quote_with_surrounding_whitespace(self) -> None:
        citation = verify_quote("  \n" + QUOTE + " \t ", make_chunk(PLAIN))
        assert citation is not None
        self.assertEqual(citation["quote"], QUOTE)

    def test_returned_quote_is_exact_source_slice(self) -> None:
        text = "[SAMPLE]  Visitors\u2019 groups  must\n keep   the \u201cmarked path\u201d at all times."
        quote = 'Visitors\' groups must keep the "marked path" at all times'
        citation = verify_quote(quote, make_chunk(text))
        assert citation is not None
        self.assertIn(citation["quote"], text)
        self.assertEqual(
            citation["quote"],
            "Visitors\u2019 groups  must\n keep   the \u201cmarked path\u201d at all times",
        )


class RejectTest(unittest.TestCase):
    def test_paraphrase_rejected(self) -> None:
        for quote in (
            "visitors need to stay five metres away from the animals",
            "must keep a distance of six metres from them",
            "must keep distance five metres",
        ):
            with self.subTest(quote=quote):
                self.assertIsNone(verify_quote(quote, make_chunk(PLAIN)))

    def test_quote_from_other_chunk_rejected(self) -> None:
        other = make_chunk("[SAMPLE] Boats must report their position every morning.", "c2")
        self.assertIsNone(verify_quote(QUOTE, other))

    def test_too_short_rejected(self) -> None:
        short = PLAIN[len("[SAMPLE] ") :][: MIN_QUOTE_CHARS - 1]
        self.assertEqual(len(short), MIN_QUOTE_CHARS - 1)
        self.assertIsNone(verify_quote(short, make_chunk(PLAIN)))
        self.assertIsNone(verify_quote("", make_chunk(PLAIN)))
        self.assertIsNone(verify_quote("   ", make_chunk(PLAIN)))

    def test_min_length_boundary_accepted(self) -> None:
        exact = PLAIN[len("[SAMPLE] ") :][:MIN_QUOTE_CHARS]
        self.assertEqual(len(exact), MIN_QUOTE_CHARS)
        self.assertIsNotNone(verify_quote(exact, make_chunk(PLAIN)))

    def test_length_is_measured_after_normalization(self) -> None:
        padded = "must   keep" + " " * 50  # 11 normalized characters
        self.assertIsNone(verify_quote(padded, make_chunk(PLAIN)))

    def test_too_long_rejected(self) -> None:
        text = "[SAMPLE] " + ("alpha beta gamma delta " * 40)
        long_quote = text[len("[SAMPLE] ") :][: MAX_QUOTE_CHARS + 1].strip()
        self.assertGreater(len(normalize(long_quote).text), MAX_QUOTE_CHARS)
        self.assertIsNone(verify_quote(long_quote, make_chunk(text)))

    def test_max_length_boundary_accepted(self) -> None:
        text = "x" * (MAX_QUOTE_CHARS + 10)
        self.assertIsNotNone(verify_quote("x" * MAX_QUOTE_CHARS, make_chunk(text)))
        self.assertIsNone(verify_quote("x" * (MAX_QUOTE_CHARS + 1), make_chunk(text)))

    def test_original_slice_over_max_is_rejected(self) -> None:
        # Normalized length 40, but the source slice is padded beyond the maximum.
        text = "alpha beta gamma delta" + " " * (MAX_QUOTE_CHARS + 5) + "epsilon zeta eta theta"
        quote = "alpha beta gamma delta epsilon zeta eta theta"
        self.assertIsNone(verify_quote(quote, make_chunk(text)))

    def test_no_fuzzy_matching(self) -> None:
        self.assertIsNone(verify_quote("must keep a distanse of five metres", make_chunk(PLAIN)))

    def test_hyphen_without_line_break_is_not_rejoined(self) -> None:
        chunk = make_chunk("[SAMPLE] The well-known placeholder rule applies to everyone here.")
        self.assertIsNone(verify_quote("The wellknown placeholder rule applies", chunk))
        self.assertIsNotNone(verify_quote("The well-known placeholder rule applies", chunk))


class NormalizationTest(unittest.TestCase):
    def test_curly_quotes_and_double_spaces(self) -> None:
        text = "[SAMPLE] Staff  said the \u201cred zone\u201d isn\u2019t  open to visitors today."
        quote = "the \"red zone\" isn't open to visitors"
        citation = verify_quote(quote, make_chunk(text))
        assert citation is not None
        self.assertEqual(citation["quote"], "the \u201cred zone\u201d isn\u2019t  open to visitors")

    def test_quote_side_curly_quotes(self) -> None:
        text = '[SAMPLE] Staff said the "red zone" isn\'t open to visitors today.'
        quote = "the \u201cred zone\u201d isn\u2019t open to visitors"
        self.assertIsNotNone(verify_quote(quote, make_chunk(text)))

    def test_line_break_hyphenation(self) -> None:
        text = "[SAMPLE] All visitors must report to the inter-\nnational research station on arrival."
        for quote in (
            "visitors must report to the international research station",
            "visitors must report to the inter-\nnational research station",
        ):
            with self.subTest(quote=quote):
                citation = verify_quote(quote, make_chunk(text))
                assert citation is not None
                self.assertEqual(
                    citation["quote"],
                    "visitors must report to the inter-\nnational research station",
                )

    def test_hyphenation_variants(self) -> None:
        for sep in ("-\r\n", "-\n  ", "\u2013\n", "\u2014\n", "\u2212\n"):
            text = f"[SAMPLE] All visitors must report to the inter{sep}national station today."
            with self.subTest(sep=sep):
                citation = verify_quote("visitors must report to the international station", make_chunk(text))
                assert citation is not None
                self.assertIn("inter", citation["quote"])
                self.assertIn(citation["quote"], text)

    def test_dash_variants_equal_hyphen(self) -> None:
        text = "[SAMPLE] Entry is allowed 08:00\u201317:00 and the sign\u2014posted daily\u2212checked."
        self.assertIsNotNone(verify_quote("allowed 08:00-17:00 and the sign-posted daily-checked", make_chunk(text)))

    def test_soft_hyphen_removed(self) -> None:
        text = "[SAMPLE] Visi\u00adtors must keep a dis\u00adtance of five metres at all times."
        citation = verify_quote("Visitors must keep a distance of five metres", make_chunk(text))
        assert citation is not None
        self.assertIn("\u00ad", citation["quote"])  # original slice is preserved

    def test_nfkc_forms(self) -> None:
        text = "[SAMPLE] The o\ufb03ce is closed on \uff26riday for the placeholder review."
        self.assertIsNotNone(verify_quote("The office is closed on Friday for", make_chunk(text)))

    def test_non_breaking_and_unicode_whitespace(self) -> None:
        text = "[SAMPLE] Visitors\u00a0must\u2003keep\u3000a\tdistance\u2028of five metres."
        citation = verify_quote("Visitors must keep a distance of five metres", make_chunk(text))
        assert citation is not None
        self.assertEqual(citation["quote"], text[len("[SAMPLE] ") : -1])

    def test_combining_characters(self) -> None:
        text = "[SAMPLE] The caf\u00e9 stays closed for the placeholder holiday period."
        decomposed = "The cafe\u0301 stays closed for the placeholder"
        self.assertIsNotNone(verify_quote(decomposed, make_chunk(text)))

    def test_match_inside_casefold_expansion_rejected(self) -> None:
        text = "[SAMPLE] Das Gro\u00dfe Haus bleibt wegen der Platzhalter geschlossen."
        # "ss" matches the casefolded second half of the sharp s only.
        self.assertIsNone(verify_quote("se Haus bleibt wegen der Platzhalter", make_chunk(text)))
        ending = make_chunk("[SAMPLE] Das Haus bleibt wegen der Platzhalter Gro\u00df zu.")
        self.assertIsNone(verify_quote("Das Haus bleibt wegen der Platzhalter Gros", ending))
        self.assertIsNotNone(verify_quote("Das Haus bleibt wegen der Platzhalter Gross", ending))
        self.assertIsNotNone(verify_quote("Das Grosse Haus bleibt wegen der", make_chunk(text)))

    def test_normalize_index_map(self) -> None:
        text = "A  b-\nc"
        result = normalize(text)
        self.assertEqual(result.text, "a bc")
        self.assertEqual(len(result.spans), len(result.text))
        self.assertEqual(result.spans[0], (0, 1))
        self.assertEqual(result.spans[1], (1, 3))  # collapsed double space
        self.assertEqual(result.spans[3], (6, 7))  # "c" after the rejoined break

    def test_normalize_edge_inputs(self) -> None:
        self.assertEqual(normalize("").text, "")
        self.assertEqual(normalize("   \n ").text, "")
        self.assertEqual(normalize("-\n").text, "-")
        self.assertEqual(normalize("a-\n").text, "a-")
        self.assertEqual(normalize("-\nb").text, "-\nb".replace("\n", " "))


class AmbiguityAndMappingTest(unittest.TestCase):
    def test_repeated_text_uses_first_occurrence(self) -> None:
        text = "[SAMPLE] Keep   the gate closed. Later: keep the gate closed. End."
        citation = verify_quote("keep the gate closed", make_chunk(text))
        assert citation is not None
        self.assertEqual(citation["quote"], "Keep   the gate closed")
        self.assertEqual(text.find(citation["quote"]), 9)

    def test_repeated_calls_identical(self) -> None:
        chunk = make_chunk(PLAIN)
        self.assertEqual(verify_quote(QUOTE, chunk), verify_quote(QUOTE, chunk))

    def test_input_chunk_is_not_modified(self) -> None:
        chunk = make_chunk(PLAIN)
        before = copy.deepcopy(chunk)
        verify_quote(QUOTE, chunk)
        self.assertEqual(chunk, before)

    def test_mapping_failure_returns_none(self) -> None:
        from unittest import mock

        import core.verifier as verifier

        broken = verifier.Normalized("abcdefghijklmnopqrstuvwxyz", [(0, 0)] * 26)
        with mock.patch.object(verifier, "normalize", return_value=broken):
            self.assertIsNone(verifier._locate("abcdefghijklmnopqrstuvwxyz", "abc"))
        out_of_range = verifier.Normalized("abcdefghijklmnopqrstuvwxyz", [(500, 501)] * 26)
        with mock.patch.object(verifier, "normalize", return_value=out_of_range):
            self.assertIsNone(verifier._locate("abcdefghijklmnopqrstuvwxyz", "abc"))

    def test_self_check_failure_returns_none(self) -> None:
        from unittest import mock

        import core.verifier as verifier

        real = verifier.normalize
        calls = {"n": 0}

        def flaky(s: str):  # the third call (the self-check) disagrees
            calls["n"] += 1
            result = real(s)
            if calls["n"] == 3:
                return verifier.Normalized("something else entirely", result.spans)
            return result

        with mock.patch.object(verifier, "normalize", side_effect=flaky):
            self.assertIsNone(verifier.verify_quote(QUOTE, make_chunk(PLAIN)))


class InvalidInputTest(unittest.TestCase):
    def test_non_string_quote_rejected(self) -> None:
        for quote in (None, 1, 1.5, b"must keep a distance of five metres", ["x"], {"q": 1}):
            with self.subTest(quote=quote):
                self.assertIsNone(verify_quote(quote, make_chunk(PLAIN)))  # type: ignore[arg-type]

    def test_malformed_chunk_raises_contract_error(self) -> None:
        good = make_chunk(PLAIN)
        no_text = {k: v for k, v in good.items() if k != "text"}
        no_meta = {k: v for k, v in good.items() if k != "meta"}
        partial_meta = {**good, "meta": {"doc": "x"}}
        for chunk in (None, "text", 1, [], {}, no_text, no_meta, {**good, "text": 5}, partial_meta):
            with self.subTest(chunk=chunk):
                with self.assertRaises(ResultContractError):
                    verify_quote(QUOTE, chunk)  # type: ignore[arg-type]

    def test_bad_metadata_raises_contract_error(self) -> None:
        for override in ({"page": 0}, {"page": True}, {"country": "France"}, {"doc": ""}):
            with self.subTest(override=override):
                with self.assertRaises(ResultContractError):
                    verify_quote(QUOTE, make_chunk(PLAIN, **override))

    def test_malformed_chunk_checked_even_for_bad_quote(self) -> None:
        with self.assertRaises(ResultContractError):
            verify_quote(None, {})  # type: ignore[arg-type]


class VerifyQuotesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.chunks = [
            make_chunk(PLAIN, "c1"),
            make_chunk("[SAMPLE] Boats must report their position every morning at eight.", "c2", page=7),
        ]

    def test_unknown_chunk_id_rejected(self) -> None:
        self.assertEqual(verify_quotes([{"chunk_id": "zzz", "quote": QUOTE}], self.chunks), [])

    def test_quote_must_match_its_own_chunk(self) -> None:
        self.assertEqual(verify_quotes([{"chunk_id": "c2", "quote": QUOTE}], self.chunks), [])

    def test_valid_quotes_in_order(self) -> None:
        quotes = [
            {"chunk_id": "c2", "quote": "Boats must report their position"},
            {"chunk_id": "c1", "quote": QUOTE},
        ]
        result = verify_quotes(quotes, self.chunks)
        self.assertEqual([c["page"] for c in result], [7, 3])

    def test_overlapping_quote_in_same_chunk_is_merged(self) -> None:
        quotes = [
            {"chunk_id": "c1", "quote": "must keep a distance of five metres"},
            {"chunk_id": "c1", "quote": "a distance of five metres from the placeholder"},
        ]
        result = verify_quotes(quotes, self.chunks)
        self.assertEqual(len(result), 1)
        self.assertEqual(
            result[0]["quote"], "must keep a distance of five metres from the placeholder"
        )

    def test_cap_and_malformed_items(self) -> None:
        text = " ".join(f"[SAMPLE] distinct sentence number {n} stands here." for n in range(10))
        chunks = [make_chunk(text, "c1")]
        quotes = [{"chunk_id": "c1", "quote": f"distinct sentence number {n} stands here"} for n in range(10)]
        quotes = [None, {"chunk_id": ["c1"], "quote": "x"}, {"quote": "x"}, *quotes]  # type: ignore[list-item]
        self.assertEqual(len(verify_quotes(quotes, chunks)), MAX_CITATIONS)  # type: ignore[arg-type]


def _tokens(n: int) -> str:
    """Unique 4-character tokens, so every quote has exactly one match."""
    return " ".join(f"w{i:03d}" for i in range(n))


def _q(chunk_id: str, quote: str) -> dict:
    return {"chunk_id": chunk_id, "quote": quote}


class MergeOverlapTest(unittest.TestCase):
    TEXT = (
        "[SAMPLE]  Visitors \u201cmust\u201d  keep a\n distance of  five metres "
        "from the placeholder   animals at all times."
    )

    def setUp(self) -> None:
        self.chunk = make_chunk(self.TEXT)
        self.q1 = "Visitors \"must\" keep a distance of five metres"
        self.q2 = "five metres from the placeholder animals"
        self.merged = (
            "Visitors \u201cmust\u201d  keep a\n distance of  five metres "
            "from the placeholder   animals"
        )

    def test_overlapping_quotes_merge_into_one_citation(self) -> None:
        result = verify_quotes([_q("c1", self.q1), _q("c1", self.q2)], [self.chunk])
        self.assertEqual(len(result), 1)

    def test_merged_citation_is_exact_original_slice(self) -> None:
        result = verify_quotes([_q("c1", self.q1), _q("c1", self.q2)], [self.chunk])
        self.assertEqual(result[0]["quote"], self.merged)
        self.assertIn(result[0]["quote"], self.TEXT)
        validate_result(
            {"verdict": "Info", "answer": "x", "citations": result, "emergency_steps": []}
        )

    def test_merge_is_independent_of_input_order(self) -> None:
        forward = verify_quotes([_q("c1", self.q1), _q("c1", self.q2)], [self.chunk])
        backward = verify_quotes([_q("c1", self.q2), _q("c1", self.q1)], [self.chunk])
        self.assertEqual(forward, backward)

    def test_touching_spans_are_not_merged(self) -> None:
        text = "x" * 30 + "y" * 30
        chunk = make_chunk(text)
        result = verify_quotes([_q("c1", "x" * 30), _q("c1", "y" * 30)], [chunk])
        self.assertEqual([c["quote"] for c in result], ["x" * 30, "y" * 30])

    def test_spans_separated_by_a_space_are_not_merged(self) -> None:
        text = _tokens(20)
        chunk = make_chunk(text)
        first, second = text[0:29], text[30:59]  # index 29 is the separating space
        self.assertEqual(text[29], " ")
        result = verify_quotes([_q("c1", first), _q("c1", second)], [chunk])
        self.assertEqual([c["quote"] for c in result], [first.strip(), second.strip()])

    def test_different_chunks_are_never_merged(self) -> None:
        text = _tokens(20)
        chunks = [make_chunk(text, "c1", page=1), make_chunk(text, "c2", page=2)]
        quotes = [_q("c1", text[0:60].strip()), _q("c2", text[30:90].strip())]
        result = verify_quotes(quotes, chunks)
        self.assertEqual([c["page"] for c in result], [1, 2])
        self.assertEqual(result[0]["quote"], text[0:59])
        self.assertEqual(result[1]["quote"], text[30:89])

    def test_merged_quote_over_max_is_rejected_not_truncated(self) -> None:
        text = _tokens(200)
        chunk = make_chunk(text)
        first, second = text[0:400].strip(), text[300:700].strip()
        for quote in (first, second):  # each is valid on its own
            self.assertIsNotNone(verify_quote(quote, chunk))
        merged_length = len(text[0:699])
        self.assertGreater(merged_length, MAX_QUOTE_CHARS)
        self.assertEqual(verify_quotes([_q("c1", first), _q("c1", second)], [chunk]), [])

    def test_merged_quote_within_max_is_accepted(self) -> None:
        text = _tokens(200)
        chunk = make_chunk(text)
        result = verify_quotes(
            [_q("c1", text[0:300].strip()), _q("c1", text[200:500].strip())], [chunk]
        )
        self.assertEqual([c["quote"] for c in result], [text[0:499]])

    def test_duplicate_quotes_collapse_to_one(self) -> None:
        result = verify_quotes([_q("c1", self.q1)] * 3, [self.chunk])
        self.assertEqual(len(result), 1)

    def test_nested_quotes_yield_the_outer_span_in_any_order(self) -> None:
        outer = self.q1
        inner = "keep a distance of five"
        a = verify_quotes([_q("c1", outer), _q("c1", inner)], [self.chunk])
        b = verify_quotes([_q("c1", inner), _q("c1", outer)], [self.chunk])
        self.assertEqual(a, b)
        self.assertEqual(len(a), 1)
        self.assertEqual(
            a[0]["quote"], "Visitors \u201cmust\u201d  keep a\n distance of  five metres"
        )

    def test_quote_bridging_two_groups_merges_all_three(self) -> None:
        text = _tokens(30)
        chunk = make_chunk(text)
        a, c, bridge = text[0:40].strip(), text[60:100].strip(), text[30:70].strip()
        self.assertEqual(len(verify_quotes([_q("c1", a), _q("c1", c)], [chunk])), 2)
        result = verify_quotes([_q("c1", a), _q("c1", c), _q("c1", bridge)], [chunk])
        self.assertEqual([r["quote"] for r in result], [text[0:99]])

    def test_output_order_follows_first_contributing_input(self) -> None:
        text = _tokens(60)
        chunk = make_chunk(text)
        late, early = text[200:240].strip(), text[0:40].strip()
        result = verify_quotes([_q("c1", late), _q("c1", early)], [chunk])
        self.assertEqual([r["quote"] for r in result], [late, early])

    def test_citation_count_never_exceeds_max(self) -> None:
        text = _tokens(100)
        chunk = make_chunk(text)
        quotes = [_q("c1", text[i * 50 : i * 50 + 30].strip()) for i in range(8)]
        result = verify_quotes(quotes, [chunk])
        self.assertEqual(len(result), MAX_CITATIONS)
        self.assertEqual([r["quote"] for r in result], [text[i * 50 : i * 50 + 29] for i in range(MAX_CITATIONS)])

    def test_cap_applies_after_merging(self) -> None:
        text = _tokens(100)
        chunk = make_chunk(text)
        # 10 quotes that chain-overlap into one span, plus 4 separate ones.
        chain = [_q("c1", text[i * 20 : i * 20 + 50].strip()) for i in range(10)]
        apart = [_q("c1", text[300 + i * 40 : 300 + i * 40 + 30].strip()) for i in range(4)]
        result = verify_quotes(chain + apart, [chunk])
        self.assertEqual(len(result), MAX_CITATIONS)
        self.assertEqual(result[0]["quote"], text[0:229])


class MergeOrderIndependenceTest(unittest.TestCase):
    """Overlap merging must not depend on the order quotes arrive in."""

    def setUp(self) -> None:
        self.text = _tokens(60)  # 5 characters per token including the separator
        self.chunk = make_chunk(self.text)
        t = self.text
        self.left = t[0:40].strip()  # [0, 39)
        self.right = t[60:100].strip()  # [60, 99)
        self.bridge = t[30:70].strip()  # [30, 69) overlaps both
        self.expected = [t[0:99]]

    def _run(self, quotes: list[str], chunk_id: str = "c1") -> list[str]:
        result = verify_quotes([_q(chunk_id, q) for q in quotes], [self.chunk])
        return [c["quote"] for c in result]

    def test_right_group_left_group_then_bridge(self) -> None:
        self.assertEqual(self._run([self.right, self.left, self.bridge]), self.expected)

    def test_left_group_right_group_then_bridge(self) -> None:
        self.assertEqual(self._run([self.left, self.right, self.bridge]), self.expected)

    def test_bridge_first_or_between(self) -> None:
        self.assertEqual(self._run([self.bridge, self.left, self.right]), self.expected)
        self.assertEqual(self._run([self.left, self.bridge, self.right]), self.expected)

    def test_bridge_requiring_multiple_expansion_passes(self) -> None:
        t = self.text
        # Disjoint chain members: [0,29) [40,69) [80,109) [120,149) and a seed in the middle.
        members = [t[0:30].strip(), t[40:70].strip(), t[80:110].strip(), t[120:150].strip()]
        seed = t[25:50].strip()  # [25, 49): overlaps member 0 and member 1 only
        self.assertGreaterEqual(len(seed), MIN_QUOTE_CHARS)
        wide = t[65:125].strip()  # [65, 124): overlaps members 1, 2, 3
        for order in (
            [*members, seed, wide],
            [wide, seed, *reversed(members)],
            [members[3], members[0], wide, members[2], members[1], seed],
        ):
            with self.subTest(order=order):
                self.assertEqual(self._run(order), [t[0:149]])

    def test_reversed_and_shuffled_orders_give_the_same_span(self) -> None:
        import itertools

        quotes = [self.left, self.right, self.bridge, self.text[10:50].strip()]
        spans = set()
        for order in itertools.permutations(quotes):
            spans.add(tuple(self._run(list(order))))
        self.assertEqual(spans, {tuple(self.expected)})

    def test_different_chunks_remain_separate_in_any_order(self) -> None:
        other = make_chunk(self.text, "c2", page=9)
        quotes = [
            _q("c2", self.right), _q("c1", self.left), _q("c2", self.left),
            _q("c1", self.bridge), _q("c1", self.right), _q("c2", self.bridge),
        ]
        for order in (quotes, quotes[::-1]):
            with self.subTest(first=order[0]):
                result = verify_quotes(order, [self.chunk, other])
                self.assertEqual(sorted(c["page"] for c in result), [3, 9])
                self.assertEqual([c["quote"] for c in result], self.expected * 2)

    def test_touching_spans_stay_separate_in_any_order(self) -> None:
        text = "x" * 30 + "y" * 30
        chunk = make_chunk(text)
        for order in (["x" * 30, "y" * 30], ["y" * 30, "x" * 30]):
            with self.subTest(order=order):
                result = verify_quotes([_q("c1", q) for q in order], [chunk])
                self.assertEqual([c["quote"] for c in result], order)

    def test_output_order_is_earliest_contributing_input(self) -> None:
        t = self.text
        far = t[200:240].strip()
        # Group {left, bridge, right} first contributes at input 1; far at input 0.
        result = verify_quotes(
            [_q("c1", far), _q("c1", self.right), _q("c1", self.left), _q("c1", self.bridge)],
            [self.chunk],
        )
        self.assertEqual([c["quote"] for c in result], [far, t[0:99]])
        # Reverse: merged group's earliest contributor (input 0) now comes first.
        result = verify_quotes(
            [_q("c1", self.bridge), _q("c1", far), _q("c1", self.left), _q("c1", self.right)],
            [self.chunk],
        )
        self.assertEqual([c["quote"] for c in result], [t[0:99], far])

    def test_over_max_rejection_is_order_independent(self) -> None:
        text = _tokens(200)
        chunk = make_chunk(text)
        a, b, c = text[0:300].strip(), text[250:560].strip(), text[500:800].strip()
        for order in ([a, b, c], [c, b, a], [b, a, c], [a, c, b]):
            with self.subTest(order=[q[:5] for q in order]):
                self.assertEqual(verify_quotes([_q("c1", q) for q in order], [chunk]), [])


class DashNormalizationTest(unittest.TestCase):
    def test_specified_dashes_normalize_to_hyphen(self) -> None:
        for name, dash in (("en", "\u2013"), ("em", "\u2014"), ("minus", "\u2212")):
            with self.subTest(dash=name):
                self.assertEqual(normalize(f"a{dash}b").text, "a-b")

    def test_unspecified_dashes_are_not_normalized(self) -> None:
        for name, dash in (
            ("hyphen U+2010", "\u2010"),
            ("non-breaking hyphen U+2011", "\u2011"),
            ("figure dash", "\u2012"),
            ("horizontal bar", "\u2015"),
            ("hyphen-minus is itself", None),
        ):
            if dash is None:
                continue
            with self.subTest(dash=name):
                self.assertNotIn("-", normalize(f"a{dash}b").text)

    def test_unspecified_dash_does_not_match_hyphen_quote(self) -> None:
        text = "[SAMPLE] The placeholder range 08:00\u201017:00 applies to every visitor."
        self.assertIsNone(verify_quote("The placeholder range 08:00-17:00 applies", make_chunk(text)))
        self.assertIsNotNone(
            verify_quote("The placeholder range 08:00\u201017:00 applies", make_chunk(text))
        )

    def test_unspecified_dash_does_not_trigger_rejoin(self) -> None:
        text = "[SAMPLE] All visitors report to the inter\u2010\nnational station today."
        self.assertIsNone(
            verify_quote("visitors report to the international station", make_chunk(text))
        )

    def test_rejoin_still_works_for_specified_dashes(self) -> None:
        for dash in ("-", "\u2013", "\u2014", "\u2212"):
            with self.subTest(dash=dash):
                text = f"[SAMPLE] All visitors report to the inter{dash}\nnational station today."
                citation = verify_quote(
                    "visitors report to the international station", make_chunk(text)
                )
                assert citation is not None
                self.assertEqual(citation["quote"], text[len("[SAMPLE] All ") : -len(" today.")])


class UnicodeMappingTest(unittest.TestCase):
    PRECOMPOSED = "\ud55c\uad6d\uc5b4 \uc0ac\uc6a9\uc790\ub294 \ubc18\ub4dc\uc2dc \uc548\uc804 \uad6c\uc5ed\uc744 \uc9c0\ucf1c\uc57c \ud569\ub2c8\ub2e4"
    JAMO = unicodedata.normalize("NFD", PRECOMPOSED)

    def test_fixture_really_differs(self) -> None:
        self.assertNotEqual(self.JAMO, self.PRECOMPOSED)
        self.assertGreater(len(self.JAMO), len(self.PRECOMPOSED))

    def test_jamo_normalizes_like_whole_string_nfkc(self) -> None:
        result = normalize(self.JAMO)
        expected = unicodedata.normalize("NFKC", self.JAMO).casefold()
        self.assertEqual(result.text, expected)
        self.assertEqual(result.text, normalize(self.PRECOMPOSED).text)

    def test_every_normalized_character_has_a_valid_span(self) -> None:
        for source in (self.JAMO, self.PRECOMPOSED, "a\u0301\u0323b \ufb01x \u338f"):
            with self.subTest(source=source):
                result = normalize(source)
                self.assertEqual(len(result.text), len(result.spans))
                for start, end in result.spans:
                    self.assertTrue(0 <= start < end <= len(source))
                # Spans never run backwards.
                starts = [s for s, _ in result.spans]
                self.assertEqual(starts, sorted(starts))

    def test_jamo_chunk_precomposed_quote_returns_original_jamo_slice(self) -> None:
        chunk = make_chunk("[SAMPLE] " + self.JAMO + ".")
        citation = verify_quote(self.PRECOMPOSED, chunk)
        assert citation is not None
        self.assertEqual(citation["quote"], self.JAMO)

    def test_precomposed_chunk_jamo_quote_returns_original_slice(self) -> None:
        chunk = make_chunk("[SAMPLE] " + self.PRECOMPOSED + ".")
        citation = verify_quote(self.JAMO, chunk)
        assert citation is not None
        self.assertEqual(citation["quote"], self.PRECOMPOSED)

    def test_partial_jamo_syllable_does_not_match(self) -> None:
        chunk = make_chunk("[SAMPLE] " + self.PRECOMPOSED)
        # Drop the final jamo of the last syllable: no longer a substring.
        self.assertIsNone(verify_quote(self.JAMO[:-1], chunk))

    def test_match_ending_inside_a_compatibility_expansion_fails_closed(self) -> None:
        text = "[SAMPLE] The placeholder limit is 5 \u338f of sample material per visitor."
        self.assertIsNone(verify_quote("The placeholder limit is 5 k", make_chunk(text)))
        citation = verify_quote("The placeholder limit is 5 kg of", make_chunk(text))
        assert citation is not None
        self.assertEqual(citation["quote"], "The placeholder limit is 5 \u338f of")


class PublicApiTest(unittest.TestCase):
    def test_exported_from_core(self) -> None:
        self.assertIn("verify_quote", core.__all__)
        self.assertIs(core.verify_quote, verify_quote)

    def test_no_external_service_modules_loaded(self) -> None:
        for name in ("ollama", "chromadb"):
            self.assertNotIn(name, sys.modules)


if __name__ == "__main__":
    unittest.main()
