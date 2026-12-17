---
inclusion: always
---

# Product: The Polar Librarian (HackNorth 2.4)

An offline-first document assistant for polar field teams. A researcher asks a natural-language question about regulations, permits, safety or field documentation. The app retrieves passages from a local library of public PDFs and returns a Verdict Card with verified citations.

## Constraints
- Runs on one laptop. Wi-Fi and internet are disabled during the demo. Loopback traffic to Ollama on `localhost:11434` is permitted. No external APIs, hosted models, cloud databases or online assets.
- Stack: Python, Streamlit, PyMuPDF, ChromaDB, Ollama, `qrcode`, Pillow. Runtime dependencies: `streamlit`, `pymupdf`, `chromadb`, `ollama`, `qrcode[pil]`, `pillow`. Development: `pytest`. Add nothing else without Member 1's approval.
- Models: default LLM `qwen3.5:4b`, default embeddings `qwen3-embedding:0.6b`. Names are configuration. Verify they exist on the demo laptop with `ollama list`. Never invent or silently substitute a model tag.
- Six-hour build. Prefer a working, demonstrable prototype over completeness. Do not add features that are not in the spec.
- Library: at least 5 real, public PDFs. Never create fake documents or fake regulation text. Placeholder text in tests must be visibly marked, for example `[SAMPLE]`.

## Verdicts (exactly these five)
`Allowed`, `Needs permit`, `Not allowed`, `Info`, `Not in library`.

## Team filter
`India`, `UK`, `Both`. Documents carry `country` of `India`, `UK` or `International`. International documents are visible under every filter. `Both` is the union of India, UK and International documents.

## Interface
`answer(question: str, team: Team, *, emergency: bool = False) -> Result`, where `Result = {verdict, answer, citations[], emergency_steps[]}` and an emergency step is `{"step": str, "citation": Citation}`. Emergency handling is active when the manual toggle is on OR the question is auto-detected as an emergency. See `.kiro/specs/polar-librarian/design.md` section 5. This shape is shared by every module.

## What the product claims
Quotes are verified exactly against the source passage. The verdict itself is a local-model judgement that is measured by the evaluation suite, not guaranteed. The product is a retrieval and citation aid. It never claims legal correctness, completeness or currency.

## Spec location
`.kiro/specs/polar-librarian/` holds requirements, design and tasks. Read them before changing anything that crosses a module boundary.
