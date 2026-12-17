---
inclusion: always
---

# Architecture and module ownership

## Ownership
| Member | Owns | Must not edit |
|---|---|---|
| 1 Mirdhula | `core/`, `.kiro/`, `app.py`, integration, final merge | files owned by others (except merge fixes) |
| 2 | `ingest/`, `data/` | `core/` |
| 3 | `ui/` | `core/`, `features/` |
| 4 | `features/` | `core/`, `ui/` |
| 5 | `tests/`, `docs/` | production modules (report bugs to the owner) |

If a change is needed in another member's module, ask the owner or open a request. Do not edit it directly. When working as an assistant for one member, write code only for that member's modules.

## Layers (dependencies point down only)
1. `app.py` (Streamlit entry) wires everything.
2. `ui/` and `features/` use only the public `core` API (`answer`, `validate_result`, `verify_quotes`, types, errors) and plain data.
3. `core/engine.py` orchestrates `retrieval`, `llm`, `verifier`, `classifier`.
4. `ingest/` writes the index that `core/retrieval.py` reads. They share only `core/config.py`, `core/types.py` and the Chroma schema in design.md section 5.
5. `tests/` call `core.answer` and public helpers only.

## Interface rules
- The Result shape and `answer(question, team, *, emergency=False)` are fixed. Changing them needs Member 1's approval and an update to design.md first.
- The UI is read-only on a Result. It never alters verdict, answer or quotes.
- Citation verification happens in one place: `core/verifier.py`. Other modules call it and never re-implement it.
- Features must fail soft. An exception in emergency or QR code must not break the verdict.

## Reference
`.kiro/specs/polar-librarian/design.md` is the source of truth for interfaces. Update it in the same change as any interface change.
