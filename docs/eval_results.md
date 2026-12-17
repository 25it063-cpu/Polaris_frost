# Evaluation results

<badge>Not run</badge>

No performance or accuracy result is claimed in this file. The repository snapshot reviewed for this work has empty production entry-point files and no committed PDF library or manifest. The 25-question set contains 5 provisional out-of-library labels and 20 source-backed questions awaiting human review against the real documents.

After the application and library are integrated:

1. Complete the 20 human source labels in `tests/eval_questions.json`.
2. Run `python -m pytest -q`.
3. Run `python -m tests.run_eval` with Ollama and the local index ready.
4. Preserve the generated `docs/eval_results.json` and update this summary with the measured numbers.

Release gates: zero hallucinated citations (hard gate); verdict accuracy target at least 70%. Report failures and pending labels honestly.
