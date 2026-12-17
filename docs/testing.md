# Testing plan

## Scope
Member 5 owns `tests/` and `docs/`. Tests must use the public `core.answer` API or pure dataset checks; do not import private implementation modules.

## Test layers
1. **Dataset checks** — exactly 25 unique cases, valid team filters, and at least five pre-labelled out-of-library questions.
2. **Offline source guard** — scans Python application source for accidental remote HTTP(S) URLs. Localhost Ollama endpoints are allowed.
3. **Core unit tests (integration dependency)** — once Member 1 exports the agreed public API, add tests for input validation, result contract, quote normalization and verification, evidence gating, and error mapping. These tests must mock Ollama and run with the service stopped.
4. **Evaluation run** — execute `python -m tests.run_eval` after the real index and engine are ready. It calls `core.answer`, records verdict accuracy, citation validity, hallucinated citations, Not-in-library precision/recall and p50/p95 latency.

## Run commands
```bash
python -m pip install pytest
python -m pytest -q
python -m tests.run_eval
```

## Ground-truth rule
The repository currently contains no PDFs or manifest and the production `core` modules are empty. Therefore source-backed expected verdicts, document IDs and pages cannot honestly be assigned yet. The 20 source-backed questions are deliberately marked `pending_human_source_review`. After Member 2 commits the real library, a reviewer must read the cited source pages, fill in `expected_verdict`, `expected_doc_id`, `expected_page` where applicable, and change `label_status` to `human_reviewed`. Do not ask the model to create labels.

## Release gates
- Zero hallucinated citations (hard gate).
- Verdict accuracy target: at least 70%; report the measured result even if below target.
- Report the number of labelled and pending cases. Pending cases are not passes.
- Rehearse the complete demo with Wi-Fi disabled.
