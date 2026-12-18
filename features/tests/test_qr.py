"""Unit tests for ``features.qr``."""

from __future__ import annotations

import ast
import io
from pathlib import Path
import unittest

from PIL import Image

from features import qr


SAMPLE_CITATION = {
    "doc": "[SAMPLE] Polar Environmental Protocol",
    "country": "International",
    "type": "Guideline",
    "date": "2024-01-01",
    "page": 14,
    "section": "3.2 Wildlife Buffers",
    "quote": (
        "[SAMPLE] Personnel must hold a valid permit before approaching designated "
        "wildlife protection zones."
    ),
}


class BuildPayloadTest(unittest.TestCase):
    def test_includes_verdict_answer_and_first_citation(self) -> None:
        result = {
            "verdict": "Needs permit",
            "answer": "[SAMPLE] Prior station environmental clearance is required.",
            "citations": [SAMPLE_CITATION],
            "emergency_steps": [],
        }

        payload = qr.build_payload(result)

        self.assertLess(len(payload), 580)
        self.assertIn("The Polar Librarian", payload)
        self.assertIn("Needs permit", payload)
        self.assertIn("[SAMPLE] Prior station environmental clearance is required.", payload)
        self.assertIn("[SAMPLE] Polar Environmental Protocol", payload)
        self.assertIn("p.14", payload)
        self.assertIn("3.2 Wildlife Buffers", payload)
        self.assertIn("Personnel must hold a valid permit", payload)

    def test_handles_empty_and_missing_citations_cleanly(self) -> None:
        for result in (
            {
                "verdict": "Not in library",
                "answer": "[SAMPLE] No verified evidence found.",
                "citations": [],
                "emergency_steps": [],
            },
            {"verdict": "Info", "answer": "[SAMPLE] Partial dict without citations"},
            {},
        ):
            with self.subTest(result=result):
                payload = qr.build_payload(result)
                self.assertLess(len(payload), 580)
                self.assertIn("Source: None", payload)

    def test_caps_long_inputs_below_580_chars(self) -> None:
        result = {
            "verdict": "Needs permit",
            "answer": "[SAMPLE] " + ("long answer text " * 30),
            "citations": [
                {
                    "doc": "[SAMPLE] " + ("Very Long Document Title " * 10),
                    "country": "UK",
                    "type": "Regulation",
                    "date": "2024-01-01",
                    "page": 42,
                    "section": "[SAMPLE] " + ("Very Long Section Name " * 8),
                    "quote": "[SAMPLE] " + ("long quote text " * 30),
                }
            ],
            "emergency_steps": [{"step": "[SAMPLE] step 1", "citation": SAMPLE_CITATION}],
        }

        payload = qr.build_payload(result)
        self.assertLess(len(payload), 580)


class MakeQrPngTest(unittest.TestCase):
    def test_returns_valid_png_bytes(self) -> None:
        result = {
            "verdict": "Allowed",
            "answer": "[SAMPLE] Activity is permitted under station rules.",
            "citations": [SAMPLE_CITATION],
            "emergency_steps": [],
        }

        png_bytes = qr.make_qr_png(result)

        self.assertIsInstance(png_bytes, bytes)
        self.assertTrue(png_bytes.startswith(b"\x89PNG\r\n\x1a\n"))

        image = Image.open(io.BytesIO(png_bytes))
        self.assertEqual(image.format, "PNG")
        self.assertGreater(image.width, 0)
        self.assertGreater(image.height, 0)

        rgb_colors = {color for _count, color in image.convert("RGB").getcolors()}
        self.assertIn((15, 35, 58), rgb_colors)  # #0F233A
        self.assertIn((238, 245, 249), rgb_colors)  # #EEF5F9

    def test_returns_valid_png_with_empty_citations(self) -> None:
        png_bytes = qr.make_qr_png(
            {
                "verdict": "Not in library",
                "answer": "[SAMPLE] Not found.",
                "citations": [],
                "emergency_steps": [],
            }
        )
        self.assertTrue(png_bytes.startswith(b"\x89PNG\r\n\x1a\n"))
        image = Image.open(io.BytesIO(png_bytes))
        self.assertEqual(image.format, "PNG")


class NoCoreImportsTest(unittest.TestCase):
    def test_qr_does_not_import_core(self) -> None:
        source = Path(qr.__file__).read_text(encoding="utf-8")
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
