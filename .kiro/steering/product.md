---
inclusion: always
---

# Product: The Polar Librarian (HackNorth 2.4)

An offline-first document assistant for polar field teams. A researcher asks a natural-language question about regulations, permits, safety or field documentation. The app retrieves passages from a local library of public PDFs and returns a Verdict Card with verified citations.

## Constraints
- Runs on one laptop with no internet. No external APIs, hosted models, cloud databases or online assets.
- Stack: Python, Streamlit, PyMuPDF, ChromaDB, Ollama, `qwen3.5:4b` (LLM), `qwen3-embedding:0.6b` (embeddings), `qrcode`, Pillow. Do not add other dependencies without Member 1's approval.
- Six-hour build. Prefer a working, demonstrable prototype over completeness. Do not add features that are not in the spec.
- Library: at least 5 real, public PDFs. Never create fake documents or fake regulation text. Placeholder text in tests must be visibly marked, for example `[SAMPLE]`.

## Verdicts (exactly these five)
`Allowed`, `Needs permit`, `Not allowed`, `Info`, `Not in library`.

## Team filter
`India`, `UK`, `Both`. Documents carry `country` of `India`, `UK` or `International`. International documents are visible under every filter.

## Interface
`answer(question, team)` returns `{verdict, answer, citations[], emergency_steps[]}`. See `.kiro/specs/polar-librarian/design.md` section 5. This shape is shared by every module.

## Spec location
`.kiro/specs/polar-librarian/` holds requirements, design and tasks. Read them before changing anything that crosses a module boundary.
