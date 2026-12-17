# Tasks: The Polar Librarian

Time box: 6 hours total. Owners: **M1** Mirdhula, **M2** ingest/data, **M3** ui, **M4** features, **M5** tests/docs.
Each task lists a dependency and a check that anyone can run to confirm it is done. Nothing here is started yet.

## Timeline at a glance

| Hour | M1 (core, app) | M2 (ingest, data) | M3 (ui) | M4 (features) | M5 (tests, docs) |
|---|---|---|---|---|---|
| 0:00-0:45 | T0 env check, T1 contract | T4 shortlist docs | T8 stubs-based layout | T10 QR | T13 question drafting |
| 0:45-2:00 | T2 verifier, T3 stub answer | T5 extract, T6 chunk | T9 Verdict Card | T10 QR done, T11 emergency | T14 unit tests |
| 2:00-3:30 | T7 retrieval, T12 llm | T15 index + manifest | T9 polish | T11 emergency | T16 labels |
| 3:30-4:30 | T17 engine + classifier | T18 tune chunking | T19 error states | T20 integration | T21 eval runner |
| 4:30-5:30 | T22 app.py integration | | | | T23 eval run, T24 tuning |
| 5:30-6:00 | T25 freeze + final merge | | | | T26 demo rehearsal |

Integration checkpoints: **H1:00** stub `answer()` merged. **H3:30** real index available. **H4:30** end-to-end works. **H5:30** feature freeze.

Task numbering below follows dependency order, not the table.

---

## Phase 0: Setup and contract (first 45 minutes)

- [ ] **T0. Environment and model check** (M1, ~20 min, no dependencies)
  - Resolve ambiguity A9 (which tree is the project root) and A7 (model tags).
  - Run `ollama list`. Confirm `qwen3.5:4b` and `qwen3-embedding:0.6b` are present on the demo laptop. If a tag is missing, stop and agree a fallback with the team before anything else.
  - Time one short generation and one embedding call. Note RAM use.
  - Fix `requirements.txt` (the stray `git` line) once the dependency install is approved.
  - Done when: a short note in `docs/env_check.md` (or the chat) records tags, timings and RAM. (M1 hands the note to M5.)

- [ ] **T1. Shared contract** (M1, ~25 min, depends on T0 decision on A1-A4)
  - Create `core/types.py`, `core/errors.py`, `core/config.py`, `core/validation.py`.
  - `validate_result()` as specified in design.md section 5.
  - Done when: `python -c "from core.types import Result"` works and `validate_result` accepts a sample result and rejects five broken ones (a unit test covers this).

- [ ] **T3. Stub `answer()`** (M1, ~15 min, depends on T1)
  - `core/engine.py` returns canned, clearly labelled **sample-format** Results (one per verdict, text like "[SAMPLE] ..."). It must not contain realistic regulatory text.
  - Done when: `from core import answer; answer("x", "India")` returns a Result that passes `validate_result`. Notify M3, M4, M5 at H1:00.

## Phase 1: Parallel build

### M1: core

- [ ] **T2. Quote verifier** (M1, ~45 min, depends on T1)
  - `core/verifier.py`: `normalize()` with index map, `verify_quotes()`, rules from design.md section 7.
  - Done when `tests/test_verifier.py` (M1 writes the first cases, M5 extends) passes: exact quote accepted, paraphrase rejected, curly quotes and double spaces accepted, line-break hyphenation accepted, quote from the wrong chunk rejected, short quote rejected, returned text equals the original slice.

- [ ] **T7. Retrieval** (M1, ~40 min, depends on T1; needs T15 for a real run, tested earlier with a temp collection)
  - `core/retrieval.py`: embed the query, apply the team filter, return top-k with scores, check `embed_model` metadata, raise `IndexNotReadyError`.
  - Done when a unit test with a tiny temporary Chroma collection (fake embeddings) proves the team filter (`UK` never returns an India-only chunk, `Both` returns all, `International` is included under both).

- [ ] **T12. LLM integration** (M1, ~45 min, depends on T0, T1)
  - `core/llm.py`: prompt build, JSON-schema `format`, `temperature=0`, thinking disabled or stripped, timeout, one retry, `OllamaUnavailableError` mapping.
  - Done when a manual script gets valid JSON from the real model on a hand-written passage, and a mocked unit test covers bad JSON, timeout and a missing model.

- [ ] **T17. Engine and classifier** (M1, ~45 min, depends on T2, T7, T12)
  - `core/classifier.py` and the real `core/engine.py` (flow in design.md section 6), `last_diagnostics()`.
  - Done when mocked tests show: all quotes fail -> `Not in library`; low score -> LLM not called; valid flow -> Result passes validation; invalid team and question raise the right errors.

### M2: ingest and data

- [ ] **T4. Document shortlist** (M2, ~40 min, no dependencies)
  - Choose at least 5 real, public PDFs. Cover India, UK and International, and include one with emergency or safety procedures. Prefer text-based PDFs (not scans). Candidate sources to check (not verified here, M2 must confirm each exists, is public, and note licence): the Antarctic Treaty Secretariat's published Protocol on Environmental Protection and its annexes, the UK's published Antarctic legislation and permit guidance, India's published Antarctic legislation and permit guidance, and published polar-operator or national-programme safety and field guidance.
  - Create `data/manifest.json` entries (fields in requirements.md R2). Create `data/README.md` with source URLs, licence notes and retrieval dates.
  - Done when each manifest entry opens in a PDF reader, has all fields, and a second member has reviewed licence notes. No edited or synthetic text.

- [ ] **T5. Page extraction** (M2, ~30 min, depends on T4 files present)
  - `ingest/extract.py`: PyMuPDF, per-page text, reading order, 1-based pages, detect empty pages.
  - Done when running on each PDF prints page count and flags empty pages, and a spot-check of three pages per PDF matches the PDF visually.

- [ ] **T6. Chunking** (M2, ~45 min, depends on T5)
  - `ingest/chunk.py`: size and overlap from `core/config.py`, sentence-aware, never across pages, section detection (nearest heading, else `""`), chunk ids per design.md section 5.
  - Done when `tests/test_chunk.py` passes: no cross-page chunks, ids unique and stable, overlap respected, every chunk text is a substring of its page text.

- [ ] **T15. Index builder** (M2, ~40 min, depends on T6, T1 for config)
  - `ingest/index.py`, `ingest/build_index.py`: embed with `qwen3-embedding:0.6b`, write the `polar_chunks` collection with metadata including `embed_model`, idempotent, summary output. Requires the install of dependencies and Ollama to be running.
  - Done when `python -m ingest.build_index --rebuild` twice gives identical chunk counts and a printed summary, and a manual query returns a plausible chunk for a sample question.

- [ ] **T18. Chunk and retrieval tuning** (M2 with M1, ~45 min, depends on T7, T15)
  - Run 10 hand-written questions through `retrieval.search`. Check that the expected page appears in the top 6. Adjust size, overlap, query instruction, k in `config.py`.
  - Done when at least 8 of 10 questions show the expected page in the top 6 (record the number in `docs/`).

### M3: ui

- [ ] **T8. Layout** (M3, ~40 min, depends on T3)
  - `ui/layout.py`: header, sidebar with team selector (India / UK / Both) and emergency toggle, question box, submit.
  - Done when `streamlit run app.py` shows the layout using the stub engine (M1 supplies a throwaway `app.py` or M3 uses a local test harness in `ui/`).

- [ ] **T9. Verdict Card** (M3, ~75 min, depends on T3)
  - `ui/verdict_card.py`: `render_verdict_card(result, qr_png=None)`, five distinct verdict styles (label and colour), citations list, emergency steps block, `Not in library` state, static notices, local CSS only.
  - Done when the card renders each of the five stub Results, a screenshot of each is saved to `docs/screenshots/`, and the UI makes no network requests (browser dev tools check with Wi-Fi off).

- [ ] **T19. Error states and loading** (M3, ~30 min, depends on T9, T17)
  - Show messages for each exception in design.md section 9. Spinner while answering.
  - Done when each message can be triggered (by stopping Ollama, deleting the index in a copy, entering an empty question) without a stack trace on screen.

### M4: features

- [ ] **T10. QR sharing** (M4, ~40 min, depends on T1)
  - `features/qr.py`: `build_payload(result)` (compact, under 1,000 characters, truncation marker) and `make_qr_png(result) -> bytes`.
  - Done when `tests/test_qr.py` passes (payload size, truncation, no URL, PNG bytes start with the PNG signature) and a phone camera reads a generated code correctly.

- [ ] **T11. Emergency mode** (M4, ~60 min, depends on T1, T2 for `verify_quotes`, T3)
  - `features/emergency.py`: `is_emergency(question)` using a small keyword list kept in the file (hypothermia, frostbite, injury, rescue, evacuation, emergency, lost, fire, and so on), and `emergency_steps(team, search_fn)`. Steps come only from retrieved passages with verified quotes. Returns `[]` when nothing verifies.
  - Done when tests with a fake `search_fn` show: steps carry verified citations, nothing is returned when verification fails, `is_emergency` flags 5 sample emergency phrases and 5 ordinary questions correctly.

- [ ] **T20. Integration of features** (M4 with M1, ~30 min, depends on T10, T11, T17)
  - Engine calls `emergency_steps` through a guarded hook. Failure yields `[]`.
  - Done when an emergency question on the real index returns steps with verified citations (or an empty list), and a forced exception in the feature does not break the answer.

### M5: tests and docs

- [ ] **T13. Question drafting** (M5, ~40 min, no dependencies)
  - Draft 25 question wordings spread over topics and teams, with 5 or more outside the library, 2 or more emergency, 2 or more adversarial. Do not set expected verdicts yet.
  - Done when the list is in `tests/eval_questions.json` with `expected_*` fields empty.

- [ ] **T14. Unit-test scaffolding** (M5, ~40 min, depends on T1)
  - pytest config, fixtures (fake chunks, fake Ollama), `tests/test_contract.py`, offline-grep test (R1 AC1.5).
  - Done when `pytest -q` runs with the tests that exist at that time passing, with Ollama stopped.

- [ ] **T16. Ground-truth labelling** (M5 plus one reviewer, ~60 min, depends on T13, T15 so the real text can be read)
  - For each question, read the source and record `expected_verdict`, `expected_doc_id`, `expected_page`. Mark questions outside the library `Not in library`. Another member reviews.
  - Done when all 25 have labels, a reviewer initials each, and no label came from the model.

- [ ] **T21. Eval runner** (M5, ~45 min, depends on T3, T14)
  - `tests/run_eval.py` calls only `core.answer`. Computes the metrics in R13 AC13.5, writes `docs/eval_results.md` and JSON. Runs against the stub first.
  - Done when it runs end-to-end on the stub and prints a metrics table.

## Phase 2: Integration

- [ ] **T22. App wiring** (M1, ~45 min, depends on T8, T9, T17, T10, T11)
  - `app.py`: cached clients, warm-up, call `answer`, QR generation, exception handling, session state.
  - Done when a full question to card flow works in the browser with Wi-Fi off.

- [ ] **T23. Evaluation run** (M5, ~30 min, depends on T16, T21, T22)
  - Run all 25 questions on the real system. Save results.
  - Done when `docs/eval_results.md` holds real numbers, hallucinated citations = 0, and every wrong verdict is listed with the reason.

- [ ] **T24. Tuning pass** (M1 + M5, ~45 min, depends on T23)
  - Adjust the prompt, `MIN_RETRIEVAL_SCORE`, k and chunking in `config.py` only. Re-run the eval. Stop at the feature freeze.
  - Done when a second run is recorded beside the first. Do not tune on the 25 questions in ways that hide failures. Report both runs.

## Phase 3: Finish

- [ ] **T25. Freeze and merge** (M1, ~30 min, depends on T22, T24)
  - Final merge, README run steps checked on a clean clone, `.gitignore` check, tag `v1.0-hacknorth`.
  - Done when a teammate follows the README on a second shell or machine and reaches a working card.

- [ ] **T26. Docs and demo** (M5, ~45 min, depends on T23; runs in parallel with T25)
  - README, architecture one-pager (from design.md), demo script (5 minutes: normal verdict, permit verdict, `Not in library`, emergency, QR scan, Wi-Fi-off proof), screenshots.
  - Done when the demo has been rehearsed twice with Wi-Fi off, with a recorded backup video.

---

## Dependency summary

```
T0 -> T1 -> T3 -> {T8, T9, T21, T11}
T1 -> T2, T7, T10, T12, T14
T4 -> T5 -> T6 -> T15 -> {T18, T16}
T2 + T7 + T12 -> T17 -> {T19, T20, T22}
T8 + T9 + T17 + T10 + T11 -> T22 -> T23 -> T24 -> T25
T13 + T15 -> T16 -> T23
```

Critical path: T0 -> T1 -> T2/T7/T12 -> T17 -> T22 -> T23 -> T24 -> T25. M2's path (T4 -> T15) must be done by about H3:00, or M1 has no real data to test against.

## Cut list if time runs short (drop in this order)

1. Tuning pass T24 (report the first run as is).
2. Section detection in T6 (leave `section` empty).
3. QR polish beyond the basic payload.
4. Emergency keyword detection (keep the toggle only).
5. Never drop: verifier (T2), evidence gating (T17), the 25-question run (T23), Wi-Fi-off demo.
