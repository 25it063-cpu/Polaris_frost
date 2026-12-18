# Morning report: Member 1 overnight run

Branch `feature/member-1-retrieval` at `c33d2f2`. Nothing was committed, pushed or merged. All work is uncommitted in the working tree.

## 1. Completed tasks
- **T0** environment check: **partial**. Tags confirmed and measurements recorded, but the note has not been handed to Member 5 and the team, which the task requires. Generation speed rests on one short sample (22 tokens). The checkbox in tasks.md is open again.
- **T12** LLM integration: `core/llm.py` plus tests.
- **T17** engine and classifier: real `core/engine.py`, `core/classifier.py`, `last_diagnostics` exported.
- **T7** was already implemented in `c33d2f2`. I only changed the embed call (`keep_alive`) and its test. Status in tasks.md is now Done. Real-library validation still needs T15.
- **T22** app wiring: partial. `app.py` works end to end, with fallbacks for missing teammate modules.

## 2. Remaining tasks and blockers
- **T22 finish**: needs `ui/layout.py` (`render_sidebar`, `render_error`), `ui/verdict_card.py`, `features/qr.py` (`make_qr_png`) and `features.emergency.is_emergency` / `build_emergency_steps`. None exist in the contract form. `app.py` picks them up automatically once they do. Browser check with Wi-Fi off still to be done by you.
- **T23/T24/T25**: need the index (T15, M2), eval set (M5) and a working UI. Not started.
- No real index exists (`data/chroma` and `data/manifest.json` are absent), so real retrieval on the library was not validated.
- **Latency risk (NF targets not met on this laptop)**: 24 to 44 s per question warm, with 3 passages. See section 5.
- Teammate issues to report (I did not edit their files):
  - M3 `ui/components.py` renders `answer` through `unsafe_allow_html` without escaping. It passes emergency step dicts to `st.warning`. It has no `emergency_active` parameter. Team is a free-text box, not India/UK/Both.
  - M4 `features/emergency.py` has only a Streamlit renderer, no `is_emergency` or `build_emergency_steps`. `features/qr_share.py` exposes `make_qr_bytes`, not `features.qr.make_qr_png`.
  - Root `tests/` and the offline URL test (M5) do not exist yet. `core/config.py` contains `http://` strings in a docstring and the URL builder, which that test must allow.

## 3. Files
Created: `core/llm.py`, `core/classifier.py`, `core/scripts/__init__.py`, `core/scripts/check_ollama.py`, `core/scripts/smoke_e2e.py`, `core/tests/test_llm.py`, `core/tests/test_engine.py`, `core/tests/test_app.py`, `.streamlit/config.toml` (usage stats off, bind 127.0.0.1), `.kiro/reports/morning_report.md`.

Modified: `app.py` (was empty), `core/engine.py` (stub replaced), `core/__init__.py`, `core/config.py` (timeout 60 to 120, LLM and embed options), `core/errors.py` (added `InvalidModelOutputError`), `core/retrieval.py` (embed `keep_alive`), `core/tests/test_retrieval.py` (one assertion updated for `keep_alive`), `.kiro/specs/polar-librarian/design.md` and `tasks.md`.

Deleted: `core/tests/test_engine_stub.py`. Its stub-only assertions no longer apply. Its input-validation cases moved into `test_engine.py`. It remains in git history.

No teammate-owned file was modified (`git status` on `ingest data ui features tests docs` is empty).

## 4. Ollama validation
Ollama 0.40.23, `http://localhost:11434`. `qwen3.5:4b` (3.3 GB) and `qwen3-embedding:0.6b` (639 MB) present with exact tags. Installed `requirements-dev.txt` in the existing `.venv` (ollama 0.6.5, chromadb 1.5.9, pytest 9.2.0, streamlit 1.68.0).

## 5. Measurements (CPU only)
- Embedding: dimension 1024, 2.4 to 3.2 s per call (includes model load).
- Generation: about 7 tok/s warm (22 tokens in 3.1 s). Cold load about 15 s.
- Full pipeline on `[SAMPLE]` passages, embed model unloaded per query: 44 s, 24 s, 27 s. With both models resident: 113 s, 69 s, 100 s.
- Free RAM: 0.7 to 5.6 GB of 15.69 GB depending on other load. With both models resident it fell to 0.24 GB, which is why `EMBED_KEEP_ALIVE=0` is now the default.
- Real model verdict on a `[SAMPLE]` "must register" passage: `Allowed` with a correct verbatim quote. Judgement quality is for T23 to measure.
- Unrelated question scored 0.36 to 0.44 against 3 sample passages, above the 0.30 placeholder gate. The model was called, found no verifiable quote, and the verdict failed closed to `Not in library`. Recalibrate on the real library.
- The Ollama model was stopped after the run (`ollama stop`). No Streamlit or inference process of mine is running.

## 6. Test results
Superseded by the post-audit run (see "Post-audit remediation" at the end). The original overnight run was 246 passed.
- Overnight: `python -m pytest -q`: 246 passed, 310 subtests, 0 skipped, exit 0.
- After remediation: **295 passed, 360 subtests, 0 failed, 0 skipped, exit 0** (pytest, 73.9 s) and **295 OK** (unittest).
- `git diff --check`: clean.

By kind:
- Mocked: `test_engine.py` (52), `test_llm.py` (25 mocked), most of `test_retrieval.py`, `test_app.py` (17, headless Streamlit `AppTest`, `core.answer` faked).
- Real Ollama: `RealOllamaTest` in `test_llm.py` (1 test, one real generation on a `[SAMPLE]` passage, runs in a child process, skips when Ollama is not running). `core/scripts/smoke_e2e.py` (manual, not in the suite) also used real embeddings, a real temporary Chroma collection and real generation.
- Real Chroma: `RealChromaTest` in `test_retrieval.py` (temporary collection with fixed vectors).
- Blocked by missing teammate parts: real-library retrieval, real emergency steps, contract UI card, contract QR, browser Wi-Fi-off check.

## 7. Integration status
- `answer()` public API and legacy two-argument call preserved. Without an index it raises `IndexNotReadyError` with the correct message (checked).
- Emergency: `features.emergency` is imported lazily. Today it lacks the contract functions, so steps are `[]` and the verdict is unaffected (tested, diagnostic `emergency_unavailable`).
- `streamlit run app.py` starts on 127.0.0.1 and serves the page (health `ok`, HTTP 200, checked with warm-up skipped).

## 8. Git
Branch `feature/member-1-retrieval`, HEAD `c33d2f2`. Working tree: 9 modified, 1 deleted, 8 untracked entries (including this report), all mine. Nothing staged.

## 9. Commands for the morning
```powershell
cd C:\Users\Mirdhula\OneDrive\Desktop\Polaris_frost\Polaris_frost
git status
git diff --stat
.\.venv\Scripts\Activate.ps1
python -m pytest -q
python -m core.scripts.check_ollama        # T0 numbers again
python -m core.scripts.smoke_e2e           # real Ollama + temp Chroma, takes a few minutes
streamlit run app.py                       # then try a question; no index yet, so expect the "index not ready" message
```
After review: `git add` the files in section 3 and commit on this branch.

## 10. Manual actions for you
1. Review and commit the working tree.
2. Tell M2 the index is the critical blocker (T4 to T15), M3 and M4 about the missing contract modules (section 2).
3. Decide the latency plan. Options: recorded demo as fallback, smaller `k` or `num_ctx`, or a smaller model (needs team approval, decision A11).
4. After the index exists: run the app with Wi-Fi off, calibrate `MIN_RETRIEVAL_SCORE` (T18/T24).


## Post-audit remediation
Fixes for the read-only audit. Nothing committed. Per-file test counts now: `test_app` 28, `test_engine` 76, `test_llm` 34, `test_offline_security` 6, `test_retrieval` 41, `test_validation` 32, `test_verifier` 78 (295). Real Ollama: 1 test (`RealOllamaTest`, 57 s, ran, not skipped). Real Chroma: 1 wrapper test. The rest are mocked. `AppTest` tests run the real `app.py` against a faked `answer()`. The test run used the real model briefly and I stopped it afterwards (`ollama ps` is empty).

| Audit item | Fix |
|---|---|
| Markdown from untrusted text | `app.py` shows the answer, doc, section, date, quote and emergency step with `st.text`. Tests: six hostile payloads (remote image, link, `<img>`, `<script>`, reference image, autolink); a check that no Markdown-capable element contains them; an AST check that `unsafe_allow_html` is absent and result data never reaches Markdown-capable calls. I confirmed on a temp copy that the tests fail when the old rendering is restored. |
| Emergency citation verification | The engine records every chunk the feature receives from `search_fn` (deep copies). A step is kept only if `verify_quote` reproduces its citation on a recorded or main-retrieval chunk and the step text is an exact part of that chunk. Tests: valid, fabricated quote, altered case or spacing, forged metadata, unknown source, missing and malformed citations, chunk mutated after search, nothing retrieved, permissive injected `verify_fn`, failures isolated. Disabling the check in memory makes 14 of them fail. |
| Global diagnostics | Per-call dict published to thread-local storage. Invalid input now publishes only its error code. New `not_in_library_reason`. Tests: six concurrent threads forced to overlap, cross-thread isolation, stale data after invalid input, empty before any call, one test per reason. |
| Prompt delimiter escape | Passages sit between `<<<BEGIN/END PASSAGE [n] TOKEN>>>` lines. TOKEN is derived from the content and verified absent from every passage, header and the question. Header fields are one line. Text is sent unchanged, so quotes still verify. Eight adversarial tests. |
| Warm-up | Success is remembered once per process. A failure is remembered 30 s, retried on a later rerun or with the sidebar button, and never cached forever. A spinner shows while loading. Five tests, including no repeat load across reruns and sessions. |
| Cleanups | Stale retrieval docstring corrected. Confusing assertion fixed. The real-model test now runs the real engine and checks that proposed quotes verify and that citations are exact slices of the passage. |
| T0 | Checkbox reopened, status table and report reworded. |

`config.py` also changed trivially: one docstring line reworded and one `# offline-ok` marker, so the new offline test (`test_offline_security.py`) passes without exceptions.

Existing tests changed (not weakened): the emergency fixtures in `test_engine.py` now use real slices of the passage, because made-up step text is exactly what the engine now rejects. The test that compared the injected `search_fn` by identity now checks that the wrapper delegates to it. The old `<passage>` assertion became a fence assertion.

EMBED_KEEP_ALIVE measured, default left at 0: unloading costs 1.8 to 2.0 s per embedding (4.7 s cold), staying resident costs 0.05 to 0.09 s but about 1 GB of RAM. Emergency mode adds one retrieval, so with the default it adds about 2 s, which is at the AC9.4 limit. Set `POLAR_EMBED_KEEP_ALIVE=10m` on a laptop with spare RAM.

Still not done: browser check with Wi-Fi off (not claimed), real index, T0 handoff, M3/M4/M5 items below.
- M3: render model and PDF-derived text as plain text in any card (`ui/components.py` uses `unsafe_allow_html`), provide `ui/layout.py` and `ui/verdict_card.py`.
- M4: provide `is_emergency`, `build_emergency_steps` and `features/qr.py`. Use only the injected `search_fn`, or steps are dropped.
- M5: the stub is gone, so contract tests need an index or an injected search. Offline test must allow the loopback host in `core/config.py`.
- M2: index (T15).
