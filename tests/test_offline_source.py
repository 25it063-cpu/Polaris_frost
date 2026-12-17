"""Guard against accidental non-local network dependencies in application source."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED = {".git", ".venv", "venv", "__pycache__", "data", "docs", "tests"}
URL = re.compile(r"https?://", re.IGNORECASE)


def test_application_source_has_no_remote_urls():
    violations = []
    for path in ROOT.rglob("*.py"):
        if any(part in EXCLUDED for part in path.parts):
            continue
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            continue
        for number, line in enumerate(lines, start=1):
            if "offline-ok" in line or "localhost" in line or "127.0.0.1" in line:
                continue
            if URL.search(line):
                violations.append(f"{path.relative_to(ROOT)}:{number}: {line.strip()}")
    assert not violations, "Non-local URL(s) found:\n" + "\n".join(violations)
