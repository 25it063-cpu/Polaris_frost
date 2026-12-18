# Five-minute demo script

**Pre-demo:** Prepare the PDFs and Ollama models before the event. Start Ollama and the app, build the local index, then disable Wi-Fi. Do not rely on downloads during the demo.

| Time | Action | What to show |
|---|---|---|
| 0:00–0:30 | Prove offline mode | Wi-Fi disabled; app remains available locally. |
| 0:30–1:15 | Ask a question with a verified positive permission outcome | Verdict Card, exact quote, document title and page. Read the quote from the source PDF. |
| 1:15–2:00 | Ask a question whose source says a permit is required | `Needs permit` only if the actual source and verifier support it. |
| 2:00–2:40 | Ask an unrelated or unsupported question | `Not in library`, no citations, no invented regulatory claim. |
| 2:40–3:35 | Trigger emergency mode | Show only steps with verified citations and the fixed emergency-services notice. |
| 3:35–4:20 | Generate and scan the QR code | Show that the QR contains compact text and local citations, not a hosted URL. |
| 4:20–5:00 | Close with evidence-first design | Explain retrieval, quote verification, fail-closed verdict and local-only architecture. |

## Presenter reminders
- Never invent or rehearse a verdict before checking the actual source PDF.
- Do not claim the evaluation passed until `python -m tests.run_eval` has been run on the real application.
- If an expected document is absent, demonstrate `Not in library` rather than improvising.
- Keep the cited PDF open so judges can verify the page and quotation.
