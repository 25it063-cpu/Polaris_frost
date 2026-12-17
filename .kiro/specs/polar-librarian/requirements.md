# Requirements: The Polar Librarian

HackNorth 2.4 · 6-hour build · single offline laptop

## 1. Purpose

An offline-first document assistant for polar field teams. A researcher asks a natural-language question about regulations, permits, safety or field documentation. The system retrieves passages from a local library of public PDFs and returns a structured **Verdict Card** whose every quotation is programmatically verified against the source text. If it cannot find and verify evidence, it answers `Not in library`.

## 2. Glossary

| Term | Meaning |
|---|---|
| Library | The set of public PDFs in `data/raw/` plus their metadata in `data/manifest.json`. |
| Chunk | A passage of text from one PDF page, with metadata. Never spans pages. |
| Verdict | One of exactly: `Allowed`, `Needs permit`, `Not allowed`, `Info`, `Not in library`. |
| Verified quote | A quote that, after normalization, is a contiguous substring of a retrieved chunk's text. |
| Team filter | `India`, `UK` or `Both`. Restricts which documents may be retrieved. |
| Result | The dict returned by `answer(question, team)` (see design.md section 5). |

## 3. Functional requirements

Each requirement has acceptance criteria (AC) in testable form.

### R1. Offline operation
- AC1.1 All features work with Wi-Fi disabled and no network adapter active.
- AC1.2 No code path calls a non-localhost host. Ollama is reached only at `http://localhost:11434`.
- AC1.3 The UI loads no remote fonts, scripts, images or CDN assets.
- AC1.4 Streamlit usage statistics are disabled in config (`gatherUsageStats = false`).
- AC1.5 A grep-based test fails the build if `http://` or `https://` appears in source other than localhost, XML namespaces or comments marked `# offline-ok`.

### R2. Source library
- AC2.1 The library contains at least 5 publicly available PDFs, with each document's source URL, licence/usage note and retrieval date recorded in the manifest.
- AC2.2 Each manifest entry has: `doc_id`, `title`, `country` (`India`, `UK` or `International`), `type` (for example `Regulation`, `Treaty`, `Guideline`, `Procedure`), `date`, `source_url`, `file`.
- AC2.3 Only real documents are used. No synthetic or edited regulation text is permitted anywhere in `data/`.
- AC2.4 At least one document is relevant to each of: India, UK, and shared/international rules. At least one contains emergency or safety procedures.

### R3. Ingestion (Member 2)
- AC3.1 PyMuPDF extracts text per page and the 1-based page number is retained.
- AC3.2 Text is chunked within a page, with a target size and overlap set in `core/config.py`. A chunk never crosses a page boundary.
- AC3.3 Each chunk carries: `chunk_id`, `doc_id`, `doc`, `country`, `type`, `date`, `page`, `section`, `text`.
- AC3.4 `section` is the nearest preceding heading if detected, else `""`. It is never invented.
- AC3.5 A scanned PDF with no extractable text is reported in the ingest log and skipped. It does not crash ingestion. (OCR is out of scope.)
- AC3.6 Ingestion is idempotent. Re-running replaces the collection and produces the same chunk count.
- AC3.7 Ingestion prints a summary: documents, pages, chunks, empty pages, elapsed time.

### R4. Retrieval (Member 1)
- AC4.1 Question embedding uses `qwen3-embedding:0.6b` through Ollama. The same model embeds the chunks.
- AC4.2 Retrieval returns the top-k chunks (default k=6) ranked by similarity, each with its score.
- AC4.3 Team filter rules:
  - `India` returns chunks where `country in {India, International}`.
  - `UK` returns chunks where `country in {UK, International}`.
  - `Both` applies no country restriction.
- AC4.4 If the best score is below `MIN_RETRIEVAL_SCORE`, the engine returns `Not in library` without calling the LLM.
- AC4.5 If the index is missing or empty, the engine raises `IndexNotReadyError`. The UI shows a clear "run ingestion" message.

### R5. Answer generation (Member 1)
- AC5.1 `qwen3.5:4b` (configurable) is called locally with the retrieved chunks and must return JSON matching a schema (verdict, answer, quotes with `chunk_id`).
- AC5.2 The prompt instructs the model to use only the supplied passages and to choose `Not in library` when they do not answer the question.
- AC5.3 Thinking/reasoning output is disabled or stripped. Only the JSON is parsed.
- AC5.4 Malformed JSON gets one retry. After that the engine returns `Not in library` with an `error_code` in the diagnostics.
- AC5.5 Generation has a timeout (default 60 s). On timeout the engine returns an error result (see R12), not a guess.

### R6. Quotation verification (Member 1)
- AC6.1 Every quote the model proposes is checked against the text of the chunk it cites by `chunk_id`.
- AC6.2 Matching is exact after normalization only: Unicode NFKC, curly to straight quotes, dash variants to `-`, soft hyphens removed, line-break hyphenation rejoined, whitespace collapsed, case-insensitive. No fuzzy or semantic matching.
- AC6.3 The citation `quote` field contains the original-case text sliced from the chunk, not the model's wording.
- AC6.4 A quote that fails verification is dropped. It is never shown.
- AC6.5 A quote shorter than `MIN_QUOTE_CHARS` (default 20) is rejected as non-evidential.
- AC6.6 A `chunk_id` that was not in the retrieved set is rejected.

### R7. Verdict classification and evidence gating (Member 1)
- AC7.1 The verdict is one of exactly the five categories. Any other value from the model is rejected.
- AC7.2 `Allowed`, `Needs permit`, `Not allowed` and `Info` require at least one verified citation. Otherwise the final verdict is `Not in library`.
- AC7.3 `Not in library` results have `citations == []`, a fixed explanatory `answer`, and no model-written regulatory claims.
- AC7.4 The final `answer` text is the model's explanation only if at least one citation survived. Otherwise it is replaced by the fixed message.
- AC7.5 Verdict is never derived from keyword rules on the question alone.

### R8. Team filters in the UI
- AC8.1 The UI offers India / UK / Both and passes the selection as `team`.
- AC8.2 Changing the filter changes the retrievable set. A test shows an India-only document is never cited under `UK`.

### R9. Emergency mode (Member 4, wired by Member 1)
- AC9.1 An emergency toggle in the UI, or a detected emergency question, populates `emergency_steps`.
- AC9.2 Each emergency step has text and a verified citation drawn from the library. Steps without a verified citation are not shown.
- AC9.3 If the library has no verifiable emergency passage for the selected team, the UI says so plainly. It does not invent a checklist.
- AC9.4 Emergency mode adds no noticeable delay. Target is under 2 s on top of normal answer time.
- AC9.5 Emergency steps never replace the verdict. The two appear together.
- AC9.6 The UI shows a fixed notice that this tool does not replace calling emergency services or the team's own emergency plan. The notice is static text, not a regulatory claim.

### R10. QR sharing (Member 4)
- AC10.1 A QR PNG is generated locally from a Verdict Card using `qrcode` and Pillow.
- AC10.2 The payload is compact plain text: verdict, short answer, and for each citation the doc, page and a truncated quote. It is under 1,000 characters to stay scannable.
- AC10.3 The payload makes no network requests and contains no URLs to hosted content.
- AC10.4 If the content is too long, the payload is truncated predictably and ends with a marker. It never raises.
- AC10.5 The UI offers a PNG download.

### R11. Verdict Card UI (Member 3)
- AC11.1 The card shows: verdict badge, answer, citations (doc, country, type, date, page, section, quote), emergency steps if any, and a QR section.
- AC11.2 Each of the five verdicts has a distinct label and colour. Meaning is never conveyed by colour alone.
- AC11.3 `Not in library` is visually distinct and states that no verified evidence was found.
- AC11.4 The UI is read-only on the Result. It never edits verdict, answer or quotes.
- AC11.5 The UI is legible on a 13-inch laptop and in low-light or bright conditions (high contrast).
- AC11.6 A loading indicator shows while the answer is generated.
- AC11.7 The UI shows the generic notice: "Verify against the cited source before acting."

### R12. Result contract and errors (Member 1)
- AC12.1 `answer(question, team)` always returns a Result that passes `validate_result()`, or raises one of the defined exceptions (design.md section 9).
- AC12.2 Empty or over-long questions (over 1,000 characters) raise `InvalidQuestionError`. An invalid `team` raises `InvalidTeamError`.
- AC12.3 If Ollama is unreachable or a model is missing, `OllamaUnavailableError` is raised with an actionable message. The UI catches it and shows the message.
- AC12.4 No exception message exposes a stack trace in the UI.

### R13. Evaluation suite (Member 5)
- AC13.1 `tests/eval_questions.json` has exactly 25 questions. Each has `id`, `question`, `team`, `expected_verdict`, and `expected_doc_id` plus `expected_page` where applicable.
- AC13.2 At least 5 questions are deliberately outside the library and must return `Not in library`.
- AC13.3 Every expected verdict is labelled by a human from reading the real source text. It is not model-generated.
- AC13.4 Coverage includes: all five verdict categories as far as the library supports them, each team filter, at least 2 emergency questions, and at least 2 adversarial questions (prompt injection or a request for a non-existent regulation).
- AC13.5 The runner reports: verdict accuracy, citation validity rate, hallucinated-citation count, `Not in library` precision and recall, and p50/p95 latency. Results are written to `docs/eval_results.md` and a JSON file.
- AC13.6 Pass thresholds: hallucinated citations = 0 (hard gate). Verdict accuracy target is at least 70%. Target is stated up front and the real number is reported, whatever it is.

### R14. Documentation and demo (Member 5)
- AC14.1 README has offline setup, model pull commands, ingestion and run steps, and a troubleshooting section.
- AC14.2 `docs/` has a demo script, an architecture one-pager and the evaluation results.
- AC14.3 The demo is rehearsed with Wi-Fi off.

## 4. Non-functional requirements

| ID | Requirement | Target |
|---|---|---|
| NF1 | End-to-end answer latency on a typical laptop | Under 30 s p95 (to be measured early; see risk T1) |
| NF2 | Cold start of the app | Under 15 s, excluding model load by Ollama |
| NF3 | Memory | Both models plus app fit in the demo laptop's RAM. Verify early. |
| NF4 | Ingest time for the full library | Under 10 min |
| NF5 | Determinism | LLM `temperature=0`, fixed seed. Retrieval is deterministic. |
| NF6 | Privacy | No telemetry. No question text is logged by default. An optional local debug log is off by default. |
| NF7 | Maintainability | Type hints, docstrings on public functions, modules follow ownership (see steering). |
| NF8 | Test coverage | Unit tests for the verifier, validators, team filter, chunker and QR payload. They run without Ollama. |
| NF9 | Portability | Windows 10/11 is the primary target. Paths use `pathlib`. |

## 5. Edge cases

1. Question is empty, whitespace, or 1,000+ characters.
2. Question is not in English. The library is English, so expect `Not in library` or poor retrieval. Document the limit.
3. Question mixes both countries but the filter is `India`. Only India and International text is used.
4. The model quotes text that appears in a different retrieved chunk than the one it cited. Reject unless the quote is in the cited chunk.
5. The model paraphrases and puts the paraphrase in quotation marks. Verification fails, so the quote is dropped.
6. PDF text has ligatures, hyphenated line breaks, or double spaces. Normalization handles these. The returned quote is sliced from the source.
7. A quote spans two chunks (overlap area). It verifies only if wholly inside one chunk.
8. The model returns a verdict but all quotes fail. Final verdict is `Not in library`.
9. Two documents conflict. The model must cite both. If it cites only one, the answer is marked with the source, and the UI does not claim completeness.
10. Documents are old or superseded. The card shows each citation's date so the user can judge. The system makes no claim about currency.
11. Prompt injection inside a PDF or in the question. Retrieved text is data. Output is limited to the JSON schema, and quotes are verified in any case.
12. Ollama is running but a model is not pulled, or Ollama is not running.
13. First request is slow because Ollama is loading the models. The UI shows a loading state, and a warm-up call runs at app start.
14. Chroma directory is missing, corrupt, or built with a different embedding model. A stored `embed_model` metadata field is compared at startup. A mismatch raises `IndexNotReadyError`.
15. Emergency question under the `UK` filter where only India documents have emergency content. Show "no verified emergency passage for this team".
16. QR payload exceeds capacity. Truncate (see AC10.4).
17. The question asks for legal advice, such as "will I be fined?". The system answers only from the text, and the card carries the "verify against source" notice.

## 6. Out of scope

OCR, multilingual support, user accounts, web search, cloud sync, live updates of the library, fine-tuning, auto-translation, mobile app, legal interpretation.

## 7. Ambiguities and open decisions

| # | Ambiguity | Proposed default | Owner to confirm |
|---|---|---|---|
| A1 | Does "Both" mean the union of India and UK documents, or only rules common to both? | Union of everything, including International. | Mirdhula |
| A2 | Where do shared or international documents (such as treaty text) go? | New metadata value `International`, included under every filter. Extends the contract's `country` field. | Mirdhula + Member 2 |
| A3 | The contract shows `emergency_steps: []` with no item shape. | List of `{"step": str, "citation": Citation}`. | Mirdhula + Member 4 |
| A4 | Emergency mode needs an input, but `answer(question, team)` has no flag. | Add optional keyword `emergency: bool = False`. Calls with two arguments still work. | Mirdhula |
| A5 | What is "evidence" for `Info`? | A verified quote that directly addresses the question. | Team |
| A6 | Which public documents to use, and whether their licences permit local redistribution in the repo. | Member 2 shortlists candidates, then checks licence and records it in the manifest. Do not commit a PDF if its licence forbids it. Store a download script or note instead. | Member 2 |
| A7 | Does the model tag `qwen3.5:4b` exist in the Ollama library on the demo machine? | Treat the name as configurable. Verify with `ollama list` in task T0. If unavailable, decide the fallback before building. | Mirdhula |
| A8 | Ground truth for evaluation. | Humans label from real text after the library is ingested. | Member 5 |
| A9 | The root folder contains a nested `Polaris_frost/` copy that holds the `.git` directory. See design.md section 12. | Confirm which tree is authoritative. | Mirdhula |
