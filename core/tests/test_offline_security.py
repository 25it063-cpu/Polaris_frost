"""Offline and rendering-safety checks for Member 1's runtime files.

Scope: ``app.py``, ``core/*.py``, ``core/scripts/*.py`` and ``.streamlit/config.toml``. The
repo-wide offline test (AC1.5) belongs to Member 5 in ``tests/``. These checks do not prove
browser behaviour with Wi-Fi off; that still needs a manual check.

Runs with the standard library: ``python -m unittest discover -s core/tests -t .``
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
URL = re.compile(r"https?://[^\s\"'`)>]*", re.IGNORECASE)
LOOPBACK = re.compile(r"https?://(localhost|127\.0\.0\.1|\[::1\])(?=[:/\s\"'`)>]|$)", re.IGNORECASE)
XML_NAMESPACE = re.compile(r"https?://www\.w3\.org/", re.IGNORECASE)


def runtime_files() -> list[Path]:
    files = [ROOT / "app.py", ROOT / ".streamlit" / "config.toml"]
    files += sorted((ROOT / "core").glob("*.py"))
    files += sorted((ROOT / "core" / "scripts").glob("*.py"))
    return [f for f in files if f.is_file()]


def offending_lines(text: str) -> list[str]:
    bad = []
    for line in text.splitlines():
        if not URL.search(line) or "# offline-ok" in line:
            continue
        urls = URL.findall(line)
        if all(LOOPBACK.match(u) or XML_NAMESPACE.match(u) for u in urls):
            continue
        bad.append(line.strip())
    return bad


class OfflineSourceTest(unittest.TestCase):
    def test_runtime_files_exist(self) -> None:
        names = {f.name for f in runtime_files()}
        for expected in ("app.py", "engine.py", "llm.py", "retrieval.py", "config.toml"):
            self.assertIn(expected, names)

    def test_no_remote_urls_in_member_one_runtime_files(self) -> None:
        for path in runtime_files():
            with self.subTest(file=str(path.relative_to(ROOT))):
                self.assertEqual(offending_lines(path.read_text(encoding="utf-8")), [])

    def test_the_checker_flags_remote_urls_and_allows_loopback(self) -> None:
        self.assertEqual(offending_lines('x = "https://cdn.example.com/a.js"'),
                         ['x = "https://cdn.example.com/a.js"'])
        self.assertEqual(offending_lines("a = 'http://localhost:11434'"), [])
        self.assertEqual(offending_lines("a = 'http://127.0.0.1:8501/x'"), [])
        self.assertEqual(offending_lines('x = "http://evil.example"  # offline-ok'), [])
        self.assertEqual(len(offending_lines("http://localhost.evil.example/")), 1)
        self.assertEqual(len(offending_lines("http://localhost@evil.example/")), 1)

    def test_streamlit_usage_stats_are_disabled_and_bound_to_loopback(self) -> None:
        config = (ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8")
        self.assertRegex(config, r"gatherUsageStats\s*=\s*false")
        self.assertRegex(config, r'address\s*=\s*"127\.0\.0\.1"')

    def test_default_ollama_host_is_loopback(self) -> None:
        from core import config

        self.assertRegex(config.OLLAMA_HOST, r"^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?/?$")

    def test_no_raw_html_flag_in_member_one_files(self) -> None:
        for path in runtime_files():
            if path.suffix == ".py":
                with self.subTest(file=path.name):
                    self.assertNotIn("unsafe_allow_html", path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
