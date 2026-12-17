# Requirements: The Polar Librarian

HackNorth 2.4 · 6-hour build · single offline laptop · revision 2 (approved decisions A1-A4, A7, A9 applied)

## 1. Purpose

An offline-first document assistant for polar field teams. A researcher asks a natural-language question about regulations, permits, safety or field documentation. The system retrieves passages from a local library of public PDFs and returns a structured **Verdict Card**. Every quotation on the card is programmatically verified against the source passage. If it cannot find and verify evidence, it answers `Not in library`.

### Evidence integrity statement

Two different checks exist, and the product must never blur them:

1. **Exact quotation verification (guaranteed by code).** A shown quote is a contiguous piece of the cited passage's text, after whitespace and punctuation normalization. This is checked by the program, not by the model.
2. **Semantic correctness of the conclusion (not guaranteed).** Whether the verdict (`Allowed`, `Needs permit`, `Not allowed`, `Info`) is the right reading of the quoted text is a judgement made by a small local model. It is measured by the evaluation suite and reported as an accuracy figure. It is never presented as certain.

The application is a retrieval and citation aid. It does not provide legal advice and does not guarantee legal correctness, completeness or currency of any document. The card always tells the user to verify against the cited source.

## 2. Glossary

| Term | Meaning |
|---|---|
| Library | The public PDFs in `data/raw/` plus their metadata in `data/manifest.json`. |
| Chunk | A passage of text from one PDF page, with metadata. Never spans pages. |
| Verdict | Exactly one of: `Allowed`, `Needs permit`, `Not allowed`, `Info`, `Not in library`. |
| Verified quote | A quote that, after normalization, is a contiguous substring of the text of a retrieved chunk. |
| Team filter | `India`, `UK` or `Both`. Restricts which documents may be retrieved. |
| Country | Document metadata value: `India`, `UK` or `International`. |
| Similarity score | `1 - cosine_distance`. Higher is better. See R4. |
| Result | The dict returned by `answer(question, team, *, emergency=False)` (design.md section 5). |
| Emergency mode | Active when the manual toggle is on OR the question is auto-detected as an emergency. See R9. |

## 3. Functional requirements

Each requirement has acceptance criteria (AC) in testable form.

### R1. Offline operation
- AC1.1 The demo is run with Wi-Fi and all internet access disabled. The app must work fully in that state.
- AC1.2 Loopback traffic to Ollama at `http://localhost:11434` (or `127.0.0.1`/`::1`) is permitted and is the only network use. The loopback interface is not disabled. `core/config.py` rejects any configured Ollama host that is not a loopback address.
- AC1.3 The UI loads no remote fonts, scripts, images or CDN assets.
- AC1.4 Streamlit usage statistics are disabled (`gatherUsageStats = false`).
- AC1.5 An automated check scans **runtime source files and local assets** only: `app.py`, `core/`, `ingest/`, `ui/` (including `ui/assets/`), `features/`. It fails if any contains `http://` or `https://` other than loopback addresses, XML namespace declarations, or lines marked `# offline-ok`. It does **not** scan `data/` (the manifest legitimately lists source URLs), `docs/`, `tests/`, `.kiro/` or `README.md`. Owner: Member 5.
- AC1.6 Models and PDFs are prepared before the demo. Pulling models needs internet and happens during preparation only. The app never downloads anything at run time.

### R2. Source library
- AC2.1 The library contains at least 5 publicly available PDFs. The manifest records each document's source URL, licence/usage note and retrieval date.
- AC2.2 Each manifest entry has: `doc_id`, `title`, `country` (`India`, `UK` or `International`), `type` (for example `Regulation`, `Treaty`, `Guideline`, `Procedure`), `date`, `source_url`, `file`. If a document shows no publication date, `date` is the literal string `Unknown`. It is never guessed.
- AC2.3 Only real documents are used. No synthetic or edited regulation text anywhere in `data/`.
- AC2.4 At least one document is relevant to each of: India, UK, and shared/international rules. At least one contains emergency or safety procedures.

### R3. Ingestion (Member 2)
- AC3.1 PyMuPDF extracts text per page and the 1-based page number is retained.
- AC3.2 Text is chunked within a page. Target size and overlap are constants in `ingest/settings.py` (Member 2 owns them) and are stored in the collection metadata.
- AC3.3 Each chunk carries: `chunk_id`, `doc_id`, `doc`, `country`, `type`, `date`, `page`, `section`, `text`.
- AC3.4 `section` is the nearest preceding heading if detected, else `""`. It is never invented.
- AC3.5 A scanned PDF with no extractable text is reported in the ingest log and skipped. It does not crash ingestion. (OCR is out of scope.)
- AC3.6 Ingestion is idempotent. Re-running replaces the collection and produces the same chunk count.
- AC3.7 Ingestion prints a summary: documents, pages, chunks, empty pages, elapsed time.
- AC3.8 The collection stores the embedding model name used. Ingestion fails clearly if it is unavailable.

### R4. Retrieval (Member 1)
- AC4.1 Question embedding uses the configured embedding model (default `qwen3-embedding:0.6b`) through Ollama. Chunks are embedded with the same model.
- AC4.2 **Score convention.** The Chroma collection uses cosine space. Chroma returns a cosine *distance* `d` (0 = identical direction, larger = less similar). The engine converts it to a similarity score `score = 1.0 - d`. Higher score is better. Everything downstream (`RetrievedChunk.score`, `MIN_RETRIEVAL_SCORE`, tests, diagnostics) uses this similarity score. Distances are never exposed outside `core/retrieval.py`.
- AC4.3 **Threshold.** `MIN_RETRIEVAL_SCORE` is a similarity score. If the best retrieved chunk has `score < MIN_RETRIEVAL_SCORE`, the engine returns `Not in library` without calling the LLM. A score exactly equal to the threshold passes. The initial value is an uncalibrated placeholder and is calibrated in T18/T24 against the tuning questions.
- AC4.4 Retrieval returns the top-k chunks (default k=6), sorted by descending score.
- AC4.5 Team filter rules:
  - `India` returns chunks where `country in {India, International}`.
  - `UK` returns chunks where `country in {UK, International}`.
  - `Both` returns chunks from `{India, UK, International}` (the union of all documents).
- AC4.6 If the index is missing, empty, or was built with a different embedding model, the engine raises `IndexNotReadyError`. The UI shows a clear "run ingestion" message.
- AC4.7 Unit tests build their fake collections with the same convention: they supply cosine distances and assert on similarity scores via the same conversion function.

### R5. Answer generation (Member 1)
- AC5.1 The configured LLM (default `qwen3.5:4b`) is called locally with the retrieved chunks and must return JSON matching a schema (verdict, answer, quotes with `chunk_id`).
- AC5.2 The prompt instructs the model to use only the supplied passages and to choose `Not in library` when they do not answer the question.
- AC5.3 Thinking/reasoning output is disabled or stripped. Only the JSON is parsed.
- AC5.4 Malformed JSON gets one retry. After that the engine returns `Not in library` and records an `error_code` in diagnostics.
- AC5.5 Generation has a timeout (default 60 s). On timeout the engine raises `GenerationTimeoutError`. It never guesses.
- AC5.6 Model names are configuration. The code never substitutes a different model tag silently. If a configured model is not installed, `OllamaUnavailableError` names the missing tag.

### R6. Quotation verification (Member 1)
- AC6.1 Every quote the model proposes is checked against the text of the chunk it cites by `chunk_id`.
- AC6.2 Matching is exact after normalization only: Unicode NFKC, curly to straight quotes, en dash, em dash and minus sign to `-` (no other dash characters are mapped), soft hyphens removed, line-break hyphenation rejoined, whitespace collapsed, case-insensitive. No fuzzy or semantic matching. The exact rules, including match selection and overlap merging, are in design.md section 7. A passing match shows only that the quote exists in the passage. It does not show that the verdict is correct (AC7.6).
- AC6.3 The citation `quote` field contains the original-case text sliced from the chunk, not the model's wording.
- AC6.4 A quote that fails verification is dropped. It is never shown.
- AC6.5 A quote shorter than `MIN_QUOTE_CHARS` (20) or longer than `MAX_QUOTE_CHARS` (600) is rejected.
- AC6.6 A `chunk_id` that was not in the retrieved set is rejected.
- AC6.7 The verification primitive is public: `core.verify_quote(quote, chunk) -> Citation | None`. It is the only implementation. Other modules receive it by injection (R9).

### R7. Verdict classification and evidence gating (Member 1)
- AC7.1 The verdict is one of exactly the five categories. Any other value from the model is rejected.
- AC7.2 `Allowed`, `Needs permit`, `Not allowed` and `Info` require at least one verified citation. Otherwise the final verdict is `Not in library`.
- AC7.3 `Not in library` results have `citations == []` and the fixed explanatory `answer`. (`emergency_steps` may still be non-empty, because each step carries its own verified citation.)
- AC7.4 The final `answer` text is the model's explanation only if at least one citation survived. Otherwise it is replaced by the fixed message.
- AC7.5 Verdict is never derived from keyword rules on the question alone.
- AC7.6 Passing quote verification proves only that the quote exists in the cited passage. It does not prove that the verdict is the correct reading. The UI, README and demo describe the card as "evidence found and quoted", not as "legally correct".
- AC7.7 No document, prompt, UI string or README states that the application guarantees legal correctness, completeness or currency.

### R8. Team filters in the UI
- AC8.1 The UI offers India / UK / Both and passes the selection as `team`.
- AC8.2 Changing the filter changes the retrievable set. A test shows an India-only document is never cited under `UK`, and an International document is available under all three filters.

### R9. Emergency mode (Member 4 implements, Member 1 wires)
- AC9.1 `answer()` computes `emergency_active = emergency or is_emergency(question)`.
  - The manual toggle (`emergency=True`) forces emergency handling regardless of the question text.
  - Automatic detection activates emergency handling when the toggle is off.
  - The two never conflict. There is no way for the toggle to switch off automatic detection, and a toggle-on question that is not detected as an emergency still gets emergency handling.
- AC9.2 Each emergency step is `{"step": str, "citation": Citation}`. The `step` text is verbatim source text (the verified quote's sentence), not a model paraphrase. A step without a verified citation is never returned.
- AC9.3 If the library has no verifiable emergency passage for the selected team, `emergency_steps` is `[]` and the UI says so plainly when emergency mode was active. No checklist is invented.
- AC9.4 Emergency handling adds under 2 s on top of normal answer time (one extra retrieval, no extra LLM call).
- AC9.5 Emergency steps never replace the verdict. Both appear together. Emergency steps are also produced when the main verdict is `Not in library`, including the low-score early return.
- AC9.6 **Isolation.** An exception, empty result or invalid step from the emergency feature never invalidates the main verdict. The engine catches it, drops the affected steps (or all of them), and records the error code in diagnostics. (An `OllamaUnavailableError` from the main retrieval path is a main-path error and still raises.)
- AC9.7 **No private imports.** Member 4's code imports nothing from `core` except the public names in `core/__init__.py` (types and errors). It receives retrieval and verification as injected callbacks (design.md section 5).
- AC9.8 The UI shows a static notice that this tool does not replace calling emergency services or following the team's own emergency plan. It is not a regulatory claim.

### R10. QR sharing (Member 4)
- AC10.1 A QR PNG is generated locally from a Verdict Card using `qrcode` and Pillow.
- AC10.2 The payload is compact plain text: verdict, short answer, and for each citation the doc, page and a truncated quote. It is under 1,000 characters so it stays scannable.
- AC10.3 The payload contains no URLs and triggers no network requests.
- AC10.4 If the content is too long, the payload is truncated predictably and ends with a marker. It never raises.
- AC10.5 The UI offers a PNG download.

### R11. Verdict Card UI (Member 3)
- AC11.1 The card shows: verdict badge, answer, citations (doc, country, type, date, page, section, quote), emergency steps if any, and a QR section.
- AC11.2 Each of the five verdicts has a distinct label and colour. Meaning is never conveyed by colour alone.
- AC11.3 `Not in library` is visually distinct and states that no verified evidence was found.
- AC11.4 The UI is read-only on the Result. It never edits verdict, answer or quotes.
- AC11.5 The UI is legible on a 13-inch laptop and in low-light or bright conditions (high contrast).
- AC11.6 A loading indicator shows while the answer is generated.
- AC11.7 The UI shows the notice: "Verify against the cited source before acting. This is a retrieval aid, not legal advice."
- AC11.8 Member 3 supplies `ui/sample_results.py` with clearly labelled `[SAMPLE]` Results for all five verdicts, so the card can be built and demonstrated without the engine. They contain no realistic regulatory statements.

### R12. Result contract and errors (Member 1)
- AC12.1 `answer(question, team, *, emergency=False)` always returns a Result that passes `validate_result()`, or raises one of the defined exceptions (design.md section 9). A call with two positional arguments works.
- AC12.2 Empty or over-long questions (over 1,000 characters) raise `InvalidQuestionError`. A `team` outside `India`/`UK`/`Both` raises `InvalidTeamError`.
- AC12.3 If Ollama is unreachable or a model is missing, `OllamaUnavailableError` is raised with an actionable message.
- AC12.4 No exception message exposes a stack trace in the UI. Each project exception has a stable `code` and a `user_message`.
- AC12.5 `validate_result()` is strict: exact keys, exact types (a `bool` is not an `int`), enum values, size limits, and the evidence invariants of R7.

### R13. Evaluation suite (Member 5)
- AC13.1 `tests/eval_questions.json` has exactly 25 questions. Each has `id`, `question`, `team`, `expected_verdict`, and `expected_doc_id` plus `expected_page` where applicable.
- AC13.2 At least 5 questions are deliberately outside the library and must return `Not in library`.
- AC13.3 Every expected verdict is labelled by a human from reading the real source text. It is not model-generated.
- AC13.4 Coverage includes: all five verdict categories as far as the library supports them, each team filter, at least 2 emergency questions, and at least 2 adversarial questions (prompt injection or a request for a non-existent regulation).
- AC13.5 The runner reports: verdict accuracy, citation validity rate, hallucinated-citation count, `Not in library` precision and recall, and p50/p95 latency. Results go to `docs/eval_results.md` and a JSON file.
- AC13.6 Hallucinated citations must be 0 (hard gate). Verdict accuracy target is at least 70%. The target is stated up front and the real number is reported, whatever it is.
- AC13.7 Retrieval and threshold tuning uses a separate set of tuning questions (`data/tuning_questions.json`, Member 2), not the 25 evaluation questions. The evaluation questions are not used for tuning, and any change made after seeing eval results is reported as a second run beside the first.

### R14. Documentation and demo (Member 5)
- AC14.1 README has offline setup, model pull commands, ingestion and run steps, and a troubleshooting section.
- AC14.2 `docs/` has a demo script, an architecture one-pager, the environment check (copied from Member 1's findings) and the evaluation results.
- AC14.3 The demo is rehearsed with Wi-Fi off.

### R15. Dependencies (Member 1)
- AC15.1 Runtime dependencies, in `requirements.txt`: `streamlit`, `pymupdf`, `chromadb`, `ollama`, `qrcode[pil]`, `pillow`. Nothing else without Member 1's approval.
- AC15.2 Development dependency, in `requirements-dev.txt` (which includes `-r requirements.txt`): `pytest`.
- AC15.3 Versions are left unpinned until the first successful install. After that Member 1 records the working versions in `requirements.lock.txt` (output of `pip freeze`) so the demo laptop can be reproduced offline from a wheel cache.
- AC15.4 Python 3.10 or later. The development laptop has Python 3.12.4.

## 4. Non-functional requirements

| ID | Requirement | Target |
|---|---|---|
| NF1 | End-to-end answer latency on the demo laptop | Under 30 s p95. **Unmeasured.** Measure in T0 (see risk T1). |
| NF2 | Cold start of the app | Under 15 s, excluding model load by Ollama |
| NF3 | Memory | Both models plus app fit in the demo laptop's RAM. Verify in T0. |
| NF4 | Ingest time for the full library | Under 10 min |
| NF5 | Determinism | LLM `temperature=0`, fixed seed. Retrieval is deterministic. |
| NF6 | Privacy | No telemetry. No question text is logged by default. |
| NF7 | Maintainability | Type hints, docstrings on public functions, modules follow ownership. |
| NF8 | Test coverage | Each member keeps unit tests for their own modules inside their own tree (`core/tests/`, `ingest/tests/`, `ui/tests/`, `features/tests/`). Member 5 owns `tests/` (cross-module, offline check, evaluation). Unit tests run without Ollama. |
| NF9 | Portability | Windows 10/11 primary. Paths use `pathlib`. |

## 5. Edge cases

1. Question is empty, whitespace, or 1,000+ characters.
2. Question is not in English. The library is English, so expect `Not in library` or poor retrieval. Document the limit.
3. Question mixes both countries but the filter is `India`. Only India and International text is used.
4. The model quotes text that appears in a different retrieved chunk than the one it cited. Reject unless the quote is in the cited chunk.
5. The model paraphrases and puts the paraphrase in quotation marks. Verification fails, so the quote is dropped.
6. PDF text has ligatures, hyphenated line breaks, or double spaces. Normalization handles these. The returned quote is sliced from the source.
7. A quote spans two chunks (overlap area). It verifies only if wholly inside one chunk.
8. The model returns a verdict but all quotes fail. Final verdict is `Not in library`.
9. Two documents conflict. The model should cite both. If it cites only one, the card shows only that source and makes no claim of completeness.
10. Documents are old or superseded. Each citation shows its date. The system makes no claim about currency.
11. Prompt injection inside a PDF or in the question. Retrieved text is data. Output is limited to the JSON schema, and quotes are verified in any case.
12. Ollama is not running, or a configured model is not pulled.
13. First request is slow because Ollama is loading the models. The UI shows a loading state, and a warm-up call runs at app start.
14. Chroma directory is missing, corrupt, or built with a different embedding model. The stored `embed_model` is compared at startup. A mismatch raises `IndexNotReadyError`.
15. Emergency question under the `UK` filter where only India documents have emergency content. `emergency_steps` is `[]` and the UI says no verified emergency passage exists for this team.
16. QR payload exceeds capacity. Truncate (AC10.4).
17. The question asks for legal advice, such as "will I be fined?". The system answers only from the text and the card carries the verify-against-source notice.
18. Emergency toggle is on and the question is ordinary ("what are the waste rules?"). Emergency handling runs in addition to the normal verdict.
19. Emergency toggle is off and the question is auto-detected as an emergency. Emergency handling runs.
20. The emergency feature raises an exception or returns malformed steps. The main verdict is unaffected (AC9.6).
21. A chunk's cosine distance is greater than 1 (negative similarity). Score is negative, which is below any sensible threshold, so the result is `Not in library`.

## 6. Out of scope

OCR, multilingual support, user accounts, web search, cloud sync, live updates of the library, fine-tuning, auto-translation, mobile app, legal interpretation or advice.

## 7. Decisions and open items

### Approved decisions

| # | Decision |
|---|---|
| A1 | `Both` is the union of India, UK and International documents. |
| A2 | `International` is an accepted `country` value. International documents are available under India, UK and Both. |
| A3 | Emergency steps are `{"step": str, "citation": Citation}`. |
| A4 | Public interface is `answer(question: str, team: Team, *, emergency: bool = False) -> Result`. Automatic emergency detection works independently of the manual toggle. |
| A7 | Model names stay configurable. Availability is verified on the demo laptop before any fallback is chosen. Tags are never invented or silently substituted. |
| A9 | The authoritative project root is the nested Git repository (`Polaris_frost/Polaris_frost/`, connected to `origin/main`). |

### Still open

| # | Item | Proposed default | Owner |
|---|---|---|---|
| A5 | What counts as "evidence" for `Info`? | A verified quote that directly addresses the question. | Team |
| A6 | Which public documents to use, and whether their licences allow committing them. | Member 2 shortlists, checks each licence, records it in the manifest. Do not commit a PDF whose licence forbids it. Store fetch instructions instead. | Member 2 |
| A8 | Ground truth for evaluation. | Humans label from real text after ingestion, reviewed by a second person. | Member 5 |
| A10 | Ollama is not installed on the development laptop and no model is present (T0 finding). Is the development laptop also the demo laptop? | Install Ollama and pull both models during preparation while online. Then verify tags and measure speed on the demo laptop. | Mirdhula |
| A11 | CPU-only generation speed with a 4B model is unmeasured. If p95 latency exceeds the target, what is the fallback? | Decide only after measuring. Options: shorter context, smaller k, a different tag that the team verifies locally. No fallback is chosen in advance. | Mirdhula |
