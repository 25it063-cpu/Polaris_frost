# Tasks: The Polar Librarian

Revision 2. Time box: 6 hours. Owners: **M1** Mirdhula (core, app.py, root config, .kiro), **M2** (ingest, data), **M3** (ui), **M4** (features), **M5** (tests, docs).

Rules for every task:
- A member edits only files they own. Unit tests for a module live in that module's own `tests/` folder. `tests/` (root) and `docs/` belong to M5.
- "Done when" is a check anyone can run.
- Tasks marked **[CP]** are on the critical path.

## Status

| Task | Status |
|---|---|
| T0 | Partial. Ollama 0.40.23 and both tags confirmed, timings and RAM recorded (see T0 results). Open: the note has not been handed to M5 and the team (required by "Done when"), and generation speed rests on one short sample. |
| T1 | Done. Implemented and verified (core suite: 122 tests passing at commit `b80e865`). |
| T2 | Done. Implemented and verified (same 122-test core suite). |
| T3 | Done. Implemented and verified (same 122-test core suite). |
| T7 | Done. Retrieval and its tests (fake collection and real temporary Chroma) pass. Validation on the real library waits for T15 (M2). |
| T12 | Done. `core/llm.py` with mocked tests and a real-Ollama test on a `[SAMPLE]` passage. |
| T17 | Done. Real `core/engine.py`, `core/classifier.py`, mocked tests for every acceptance criterion, real Ollama + Chroma smoke on `[SAMPLE]` passages. |
| T22 | Partial. `app.py` works end to end with built-in fallbacks. M3 and M4 modules named in design.md 5.9 do not exist yet (see T22 notes). |
| others | Not started |

### T0 findings (development laptop, read-only checks)
- Python 3.12.4. Git on `main`, tracking `origin/main`.
- **Ollama is not installed** (`ollama` not on PATH, no `ollama.exe` in the usual install paths, no `~/.ollama`, nothing listening on port 11434). So `ollama list` could not run, and neither required tag (`qwen3.5:4b`, `qwen3-embedding:0.6b`) is available locally. Their existence in the Ollama library is **not verified**.
- Hardware: Intel Core i5-1334U (10 cores, 12 threads), Intel Iris Xe integrated graphics, 15.7 GB RAM with about 2.5 GB free at the time of the check, 170 GB free disk.
- Feasibility: not measurable until Ollama and the models are present. No timing or memory numbers exist yet. With no discrete GPU, inference is CPU-bound and generation speed is the main risk (T1 in design.md). Free RAM of 2.5 GB is low. Close other applications before measuring.
- `pytest` is not installed. Nothing was installed.

### T0 results (development laptop, 2026-12-18 session)
- Ollama 0.40.23 at `http://localhost:11434`. `ollama list`: `qwen3.5:4b` (3.3 GB) and `qwen3-embedding:0.6b` (639 MB) both present. Python 3.12.4, ollama package 0.6.5, chromadb 1.5.9.
- Embedding: dimension 1024. 2.4 to 3.2 s wall per call including model load.
- Generation (CPU only, `think=False`): about 7 tok/s once warm (22 tokens in 3.1 s). Cold load of the LLM took about 15 s.
- Real pipeline latency (retrieval + one generation with 2 to 3 passages, `[SAMPLE]` data): 24 to 44 s per question with the embedding model unloaded after each query, 69 to 113 s when both models stayed loaded and free RAM fell to 0.24 GB. Hence `EMBED_KEEP_ALIVE = 0` and `GENERATION_TIMEOUT_S = 120`. NF targets for latency are not met on this laptop. A 6-passage prompt will be slower. Decide on a demo fallback (recorded video, smaller `num_ctx`, or k) after the real library exists.
- RAM: free RAM varied between 0.7 and 5.6 GB (of 15.69 GB). With the LLM loaded free RAM was 0.74 to 2.2 GB. Both models were never loaded together by the scripts.
- Model behaviour: with a `[SAMPLE]` passage saying visitors "must register", the model returned `Allowed` with a correct verbatim quote. A reviewer may read that as `Needs permit` or `Info`. Verdict correctness is a model judgement and is measured in T23, not guaranteed.
- Score observation (3 `[SAMPLE]` passages only, not calibration): relevant query 0.80, unrelated queries 0.36 to 0.44. The 0.30 placeholder gate let an unrelated question reach the model, which then returned no verifiable quote, so the verdict still failed closed. Calibrate on the real library (T18/T24).
- Embedding keep-alive trade-off (measured, embedding model only): `keep_alive=0` costs 1.8 to 2.0 s per call warm-start (4.7 s cold), resident costs 0.05 to 0.09 s but holds about 1 GB of RAM (free RAM 5.44 to 4.49 GB). Emergency mode adds one extra retrieval, so with the default (0) it adds about 2 s, which is at the AC9.4 limit. The default stays 0 because the LLM alone left 0.7 to 2.2 GB free. On a laptop with enough free RAM set `POLAR_EMBED_KEEP_ALIVE=10m`.

### T22 notes
- `app.py` uses these names from design.md 5.9 when they exist and a built-in fallback when they do not: `ui.layout.render_sidebar`, `ui.layout.render_error`, `ui.verdict_card.render_verdict_card`, `features.qr.make_qr_png`, `features.emergency.is_emergency`.
- Missing today: `ui/layout.py`, `ui/verdict_card.py`, `features/qr.py` (M4 has `features/qr_share.py: make_qr_bytes(result, question, team)`, which `app.py` uses as a fallback), and `features.emergency.is_emergency` / `build_emergency_steps` (M4's file only has a Streamlit renderer). Existing `ui/components.py` renders the answer through `unsafe_allow_html` without escaping, and passes emergency step dicts to `st.warning`. `app.py` therefore does not use it.
- Browser check with Wi-Fi off, the real index (T15) and the real emergency module (T20) remain open.
- M3: the card must render model and PDF-derived text (answer, doc, section, quote) as plain text, never as Markdown. `st.markdown`, `st.write` and `st.caption` would load remote images from `![](http://...)`. `app.py` does this in its fallback card and tests it. A card in `ui/verdict_card.py` has to do the same, and `ui/components.py` does not (it also uses `unsafe_allow_html`).
- M4: emergency steps are now verified again by the engine. A step is returned only if its citation is reproduced by `verify_quote` on a chunk that `search_fn` returned during the build (or on a main-retrieval chunk), the citation metadata equals that chunk's, and the step text is an exact part of that chunk. Use only the injected `search_fn`; steps built from other retrieval are dropped.
## Timeline (6 hours, realistic)

Parallel columns after H0:30. M1 is the bottleneck, so the order for M1 is chosen so nobody else waits on M1 after H1:00.

| Clock | M1 | M2 | M3 | M4 | M5 |
|---|---|---|---|---|---|
| 0:00-0:30 | T0 (finish: install, pull, measure), T1 | T4 shortlist | T8 harness | T10 QR | T13 draft questions |
| 0:30-1:00 | T3 stub, requirements files | T4 | T8, T9 start | T10 | T13, T14 |
| 1:00-2:00 | T2 verifier, T12 LLM | T5 extract, T6 chunk | T9 card | T11 emergency (fake callbacks) | T14, T21 runner on stub |
| 2:00-2:45 | T12, T7 retrieval (fake collection) | T6, T15 index | T9 polish | T11 | T21 |
| 2:45-3:30 | T17 engine, classifier, emergency hook **[CP]** | T18 tuning check | T19 error states | T20 starts after T17 | T16 labels (needs index) |
| 3:30-4:15 | T22 app wiring **[CP]** | support, fix ingest | T19 | T20 | T16 |
| 4:15-4:45 | T23 support (calibrate threshold) | | | | T23 eval run **[CP]** |
| 4:45-5:30 | T24 tuning **[CP]** | | | | T24 second run |
| 5:30-6:00 | T25 freeze and merge | | | | T26 demo rehearsal |

Checkpoints: **H1:00** T1 and T3 merged, UI/features/tests build against the stub and fixtures. **H2:45** real index exists (T15). **H4:00** end-to-end works. **H5:30** feature freeze.

M1 time budget: T0 15 + T1 25 + T3 10 + hygiene 10 + T2 40 + T12 40 + T7 30 + T17 40 + T22 40 + T24 30 + T25 20 = 300 min, leaving about 60 min for reviews and merges. If M1 slips, use the cut list at the end.

**Critical path** (longest dependent chain): T0 -> T1 -> T3 -> T2 -> T12 -> T7 -> T17 -> T22 -> T23 -> T24 -> T25. Second chain that must finish by H2:45: T4 -> T5 -> T6 -> T15 (M2). T7 can be written earlier against a fake collection, but real validation needs T15.

---

## Phase 0: Setup and contract

- [ ] **T0. Environment check** (M1, [CP], no dependencies)
  - Read-only checks are done (see findings). Remaining, while online and before the demo: install Ollama, pull the two configured tags, run `ollama list`.
  - If a configured tag does not exist, stop. The team picks a fallback explicitly (A7, A11). Do not substitute silently.
  - Time one short generation (tokens per second) and one embedding call. Record RAM use with both models loaded.
  - Done when: tags are confirmed present (or the fallback decision is made), timings and RAM are posted to the team. M1 gives the note to M5, who may save it as `docs/env_check.md` (M1 does not write into `docs/`).

- [x] **T1. Shared contract** (M1, [CP], depends on approved decisions A1-A4)
  - `core/types.py`, `core/errors.py`, `core/config.py`, `core/validation.py`, update `core/__init__.py`.
  - Repo hygiene owned by M1: `requirements.txt`, `requirements-dev.txt`, `.gitignore`.
  - Contract tests in `core/tests/test_validation.py` (unittest style, no installed runner needed).
  - Done when: `python -m unittest discover -s core/tests -t .` passes, valid results are accepted, and at least 25 malformed results are rejected with `ResultContractError`.

- [x] **T3. Deterministic stub `answer()`** (M1, [CP], depends on T1)
  - `core/engine.py` with `answer(question, team, *, emergency=False)`. It validates input like the real engine. It always returns the `[SAMPLE]` `Not in library` result described in design.md section 10 and never fabricates regulatory text.
  - Export `answer` in `core/__init__.py`.
  - Done when: same input gives byte-identical output twice, result passes `validate_result`, invalid input raises `InvalidQuestionError` or `InvalidTeamError`, and `answer(q, "India")` with two arguments works. Tell M3, M4, M5 at H1:00.

## Phase 1: Parallel build

### M1: core

- [x] **T2. Quote verifier** (M1, [CP], depends on T1)
  - `core/verifier.py`: `normalize()` with index map, `verify_quote(quote, chunk) -> Citation | None`, internal `verify_quotes`. Export `verify_quote` in `core/__init__.py`. Rules in design.md section 7.
  - Tests in `core/tests/test_verifier.py`: exact quote accepted, paraphrase rejected, curly quotes and double spaces accepted, line-break hyphenation accepted, quote from a different chunk rejected, too short and too long rejected, returned text equals the original slice.
  - Done when those tests pass.

- [x] **T12. LLM integration** (M1, [CP], depends on T0 models present, T1)
  - `core/llm.py`: prompt build, JSON-schema `format`, `temperature=0`, thinking disabled or stripped, timeout, one retry, error mapping to `OllamaUnavailableError`/`GenerationTimeoutError`.
  - Done when: mocked tests cover bad JSON, timeout and a missing model, and a manual script gets valid JSON from the real model on a hand-written `[SAMPLE]` passage.

- [x] **T7. Retrieval** (M1, [CP], depends on T1; real validation needs T15)
  - `core/retrieval.py`: `distance_to_score`, `search(query, team, k)` (matches `SearchFn`), team filter, `embed_model` check, `IndexNotReadyError`.
  - Tests in `core/tests/test_retrieval.py` with a tiny temporary Chroma collection built from cosine **distances** and converted with the same `distance_to_score`. They prove: `UK` never returns an India-only chunk, `India` never returns a UK-only chunk, International is returned under India, UK and Both, `Both` returns all, results sorted by descending score, the threshold gate passes on equality.
  - Done when those tests pass.

- [x] **T17. Engine and classifier** (M1, [CP], depends on T2, T7, T12)
  - `core/classifier.py` and the real `core/engine.py` per design.md section 6. This includes: `emergency_active = emergency or is_emergency(question)`, the guarded lazy import of `features.emergency`, injection of `search_fn` and `verify_fn`, emergency isolation, `last_diagnostics()`. Replaces the stub.
  - Tests in `core/tests/test_engine.py` (mocked retrieval and LLM, fake emergency module): all quotes fail -> `Not in library`; low score -> LLM not called; toggle on forces emergency; auto-detected emergency runs with toggle off; emergency exception leaves verdict unchanged; steps run after the low-score early return; result passes `validate_result`.
  - Done when those tests pass.

- [ ] **T22. App wiring** (M1, [CP], depends on T8, T9, T17, T10)
  - `app.py`: cached clients, warm-up, call `answer`, compute `emergency_active` (toggle OR `features.emergency.is_emergency`) for display, QR generation, exception handling through `ui.layout.render_error`, session state.
  - Done when a full question-to-card flow works in the browser with Wi-Fi off.

- [ ] **T24. Tuning pass** (M1 with M5, [CP], depends on T23)
  - Adjust prompt, `MIN_RETRIEVAL_SCORE`, k and the query instruction in `core/config.py` only, using the tuning questions (not the 25 eval questions). Re-run the eval as a second run and keep both results.
  - Done when both runs are recorded in `docs/eval_results.md` (written by M5).

- [ ] **T25. Freeze and merge** (M1, [CP], depends on T22, T24)
  - Final merge, README steps checked on a clean clone, `.gitignore` check, `pip freeze` into `requirements.lock.txt` (AC15.3), tag `v1.0-hacknorth`.
  - Done when a teammate follows the README on a second shell or machine and reaches a working card.

### M2: ingest and data

- [ ] **T4. Document shortlist** (M2, [CP for the M2 chain], no dependencies)
  - Choose at least 5 real, public PDFs covering India, UK and International, including one with emergency or safety procedures. Prefer text-based PDFs. Candidate sources to check (none verified here; M2 confirms each exists, is public, and records its licence): the Antarctic Treaty Secretariat's published Protocol on Environmental Protection and annexes, the UK's published Antarctic legislation and permit guidance, India's published Antarctic legislation and permit guidance, and published national-programme or operator safety and field guidance.
  - Create `data/manifest.json` (fields in AC2.2) and `data/README.md` with source URLs, licence notes and retrieval dates.
  - Done when each manifest entry opens in a PDF reader, has all fields, and a second member has reviewed the licence notes. No edited or synthetic text.

- [ ] **T5. Page extraction** (M2, depends on T4)
  - `ingest/extract.py`: per-page text, reading order, 1-based pages, empty-page detection.
  - Done when running on each PDF prints page count and flags empty pages, and a spot-check of three pages per PDF matches the PDF visually.

- [ ] **T6. Chunking** (M2, depends on T5, T1 for types)
  - `ingest/settings.py` (size and overlap), `ingest/chunk.py`: sentence-aware, never across pages, section detection, chunk ids per design.md 5.8.
  - Tests in `ingest/tests/test_chunk.py`: no cross-page chunks, ids unique and stable, overlap respected, every chunk text is a substring of its page text.
  - Done when those tests pass.

- [ ] **T15. Index builder** (M2, [CP for the M2 chain], depends on T6, T0 models present, dependencies installed)
  - `ingest/index.py`, `ingest/build_index.py`: embed with the configured embedding model, write `polar_chunks` with cosine space and the collection metadata in design.md 5.8, idempotent, summary output.
  - Done when `python -m ingest.build_index --rebuild` run twice gives identical chunk counts and a printed summary.

- [ ] **T18. Retrieval tuning check** (M2, depends on T15; M1 applies any `core/config.py` change)
  - Write `data/tuning_questions.json` (10 questions with expected doc and page, written from reading the real text, separate from the 25 eval questions). `ingest/tune_check.py` queries Chroma directly and prints page-hit@6 and the observed similarity scores (using `1 - distance`).
  - M2 adjusts `ingest/settings.py` (chunk size and overlap). M2 reports recommended `TOP_K`, query instruction and `MIN_RETRIEVAL_SCORE` to M1, who edits `core/config.py`.
  - Done when at least 8 of 10 tuning questions have the expected page in the top 6, and the numbers are shared with M1 and M5.

### M3: ui

- [ ] **T8. Layout and harness** (M3, depends on T3 contract only)
  - `ui/layout.py`: header, sidebar `render_sidebar() -> (team, emergency)`, question box, submit. `ui/dev_harness.py` (runnable with `streamlit run ui/dev_harness.py`) so M3 never needs `app.py`.
  - Done when the harness shows the layout and returns team and toggle values.

- [ ] **T9. Verdict Card and fixtures** (M3, depends on T1)
  - `ui/sample_results.py`: one `[SAMPLE]` Result per verdict, passing `validate_result`, with no realistic regulatory statements. `ui/verdict_card.py`: `render_verdict_card(result, qr_png=None, *, emergency_active=False)`, five distinct styles (label and colour), citations, emergency steps block, "no verified emergency passage" message when `emergency_active` and steps are empty, static notices, local CSS only.
  - Tests in `ui/tests/`: every fixture passes `validate_result`; no fixture string lacks `[SAMPLE]`.
  - Done when the card renders all five fixtures in the harness, screenshots are saved by M3 under `ui/screenshots/` (M5 copies them to `docs/`), and the browser shows no network requests with Wi-Fi off.

- [ ] **T19. Error states and loading** (M3, depends on T9; verified after T17)
  - `ui.layout.render_error(code, message)` handles each code in design.md section 9, plus a spinner helper.
  - Done when each of the six codes renders a friendly message with no stack trace (tested with fake calls in `ui/tests/`).

### M4: features

- [ ] **T10. QR sharing** (M4, depends on T1)
  - `features/qr.py`: `build_payload(result) -> str` (compact, under 1,000 characters, truncation marker, no URL) and `make_qr_png(result) -> bytes`.
  - Tests in `features/tests/test_qr.py`: payload size, truncation, no URL, PNG signature bytes.
  - Done when those tests pass and a phone camera reads a generated code correctly.

- [ ] **T11. Emergency mode** (M4, depends on T1 only)
  - `features/emergency.py` with exactly the signatures in design.md 5.3: `is_emergency(question) -> bool`, `build_emergency_steps(team, search_fn, verify_fn, *, question=None, max_steps=5) -> list[EmergencyStep]`. It imports only public names from `core`. The keyword list lives in this file. Step text is verbatim source text.
  - Tests in `features/tests/test_emergency.py` using fake `search_fn` and `verify_fn`: verified steps carry citations, rejected sentences produce no step, `max_steps` respected, returns `[]` when nothing verifies, `is_emergency` flags 5 sample emergency phrases and 5 ordinary questions correctly, no `core` submodule imports (checked by test).
  - Done when those tests pass.

- [ ] **T20. Feature verification on the real index** (M4, depends on T17, T15; no edits to `core/`)
  - Using `answer()`, check on the real index: an emergency question returns verified steps (or `[]` if the library has none), the toggle forces emergency handling on an ordinary question, and results pass `validate_result`.
  - Report failures to M1 rather than editing `core/`.
  - Done when the three checks are recorded.

### M5: tests and docs

- [ ] **T13. Question drafting** (M5, no dependencies)
  - Draft 25 question wordings across topics and teams: at least 5 outside the library, 2 emergency, 2 adversarial. No expected verdicts yet.
  - Done when the list is in `tests/eval_questions.json` with `expected_*` fields empty.

- [ ] **T14. Cross-module test scaffolding** (M5, depends on T3)
  - `tests/` fixtures, an end-to-end contract test that calls `answer()` and `validate_result()`, and the offline check of AC1.5 (runtime source and local assets only, excluding `data/`, `docs/`, `tests/`, `.kiro/`, `README.md`).
  - Done when `python -m pytest tests` passes with Ollama stopped, and the offline check fails when a test URL is deliberately inserted into a scratch copy of a runtime file.

- [ ] **T16. Ground-truth labelling** (M5 plus one reviewer, depends on T13, T15 so the real text can be read)
  - For each question record `expected_verdict`, `expected_doc_id`, `expected_page`. A second member reviews. No label from the model.
  - Done when all 25 have labels and reviewer initials.

- [ ] **T21. Eval runner** (M5, depends on T3, T14)
  - `tests/run_eval.py` calls only public `core` names. Computes R13 metrics and writes `docs/eval_results.md` and JSON. Runs against the stub first.
  - Done when it runs end-to-end on the stub and prints a metrics table.

- [ ] **T23. Evaluation run** (M5, [CP], depends on T16, T21, T22)
  - Run all 25 questions on the real system. Save results.
  - Done when `docs/eval_results.md` has real numbers, hallucinated citations = 0, and every wrong verdict is listed with a reason.

- [ ] **T26. Docs and demo** (M5, depends on T23; parallel with T25)
  - README, architecture one-pager (from design.md), demo script (5 minutes: normal verdict, permit verdict, `Not in library`, emergency, QR scan, Wi-Fi-off proof), screenshots, env check note from T0.
  - Wording follows R7 AC7.6 and AC7.7: "evidence found and quoted", never "legally correct".
  - Done when the demo is rehearsed twice with Wi-Fi off and a backup video is recorded.

---

## Dependency summary

```
T0 -> T1 -> T3 -> {T8, T14, T21}
T1 -> {T2, T7, T9, T10, T11, T12, T6}
T4 -> T5 -> T6 -> T15 -> {T18, T16}
T2 + T7 + T12 -> T17 -> {T20, T22}
T9 + T19 -> T22        (T19 verified after T17)
T8 + T9 + T10 + T17 -> T22 -> T23 -> T24 -> T25
T13 + T15 -> T16 -> T23
T21 -> T23
```

Critical path: T0 -> T1 -> T3 -> T2 -> T12 -> T7 -> T17 -> T22 -> T23 -> T24 -> T25.
M2 chain to finish by H2:45: T4 -> T5 -> T6 -> T15.

## Cut list if time runs short (drop in this order)

1. T24 tuning pass (report the first run as is).
2. Section detection in T6 (leave `section` empty).
3. QR polish beyond the basic payload.
4. Auto-detection keyword breadth in T11 (keep the toggle and a minimal keyword list).
5. T19 polish beyond the six error messages.
6. Never drop: verifier (T2), evidence gating (T17), emergency isolation (T17), the 25-question run (T23), Wi-Fi-off demo.
