---
inclusion: always
---

# Python coding standards

- Python 3.10 or later. Type hints on all public functions. Use `from __future__ import annotations`.
- Format with `black` defaults if available, otherwise PEP 8, line length 100.
- Docstrings on public functions: one line for purpose, then args and raises when not obvious.
- Use `pathlib.Path` for paths. Code must run on Windows and Linux.
- Shared types live in `core/types.py` (`TypedDict` / `Literal`). Do not redefine them in other modules.
- Raise the exceptions in `core/errors.py`. Do not raise bare `Exception`. Do not use bare `except:`. Catch narrow exceptions and re-raise as a project error with an actionable message.
- No global mutable state except cached clients. Pass dependencies as arguments so tests can inject fakes.
- Constants (model names, thresholds, paths) live in `core/config.py` and can be overridden by environment variables. No magic numbers in modules.
- Logging: use the `logging` module. Never log question text, passage text or model output at INFO level or above.
- No `print` in library code. CLI scripts may print summaries.
- No network calls except to `localhost:11434` (Ollama).
- Tests: pytest, in `tests/`. Unit tests must pass with Ollama stopped (mock it). Name files `test_<module>.py`.
- Keep functions short and single-purpose. Prefer plain functions and dataclasses over class hierarchies.
- Commit small and often, on a branch per member (`m1-core`, `m2-ingest`, `m3-ui`, `m4-features`, `m5-eval`). Merge to `main` through Member 1.
