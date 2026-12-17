# The Polar Librarian — architecture one-pager

## Purpose
An offline-first assistant for polar field teams. It searches a local library of public PDFs and produces a Verdict Card with source-grounded, programmatically verified quotations.

## Request flow
1. **Streamlit UI (`app.py`, `ui/`)** accepts a question, India/UK/Both filter and optional emergency mode.
2. **Retrieval (`core/retrieval.py`)** embeds the question with the locally hosted Ollama embedding model and retrieves the top matching page-bounded chunks from ChromaDB. Team filtering is applied before evidence is used.
3. **Answer generation (`core/llm.py`)** asks the local language model for schema-bound JSON using only retrieved passages.
4. **Quote verifier (`core/verifier.py`)** normalizes text for comparison, verifies each proposed quote as a contiguous substring of the cited retrieved chunk, and returns the original source slice.
5. **Classifier / engine (`core/classifier.py`, `core/engine.py`)** applies evidence gates. A non-`Not in library` verdict requires at least one verified citation. Otherwise the result fails closed to `Not in library`.
6. **Features (`features/`)** add emergency steps only when independently cited and generate a local QR PNG.
7. **Verdict Card (`ui/`)** displays the verdict, explanation, document metadata, page/section, exact quote, emergency steps and QR.

## Trust boundaries
- The model proposes; deterministic code verifies.
- Retrieved PDF text is untrusted data, never executable instructions.
- No fuzzy quote matching.
- No citation means no regulatory verdict.
- No remote APIs, hosted models, CDN assets or telemetry.
- The UI is read-only over the result object.

## Data flow
`data/raw/*.pdf` → `ingest/` page extraction and chunking → local Chroma index → `core/` retrieval and verification → `ui/` Verdict Card.

## Limitations to disclose
OCR, multilingual support, legal interpretation, live updates and cloud sync are out of scope. Document dates are shown so users can judge currency; the system does not guarantee that a document is current or complete.
