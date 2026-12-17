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
- Constants (model names, thresholds, paths) live in `core/config.py`. Model names, the Ollama host (loopback only) and the generation timeout can be overridden by environment variables. Chunk size and overlap live in `ingest/settings.py` (Member 2). No magic numbers in modules.
- Retrieval scores are similarity scores: `score = 1 - cosine_distance`, higher is better. Never pass raw Chroma distances outside `core/retrieval.py`.
- Logging: use the `logging` module. Never log question text, passage text or model output at INFO level or above.
- No `print` in library code. CLI scripts may print summaries.
- No network calls except to `localhost:11434` (Ollama).
- Tests: each member keeps unit tests for their own modules in `<module>/tests/` (`core/tests/`, `ingest/tests/`, `ui/tests/`, `features/tests/`). Member 5 owns root `tests/` (cross-module, offline check, evaluation). Tests may use `unittest.TestCase` or plain pytest style. Unit tests must pass with Ollama stopped (mock it). Name files `test_<module>.py`.
- Keep functions short and single-purpose. Prefer plain functions and dataclasses over class hierarchies.
- Public functions in `ui/` and `features/` import only public names from `core` (see `core/__init__.py`), never `core` submodules.
- Commit small and often. Use a separate feature branch for each member's work. Follow the actual branch naming convention established in the repository; do not assume a fixed naming pattern. Merge to `main` through Member 1.
