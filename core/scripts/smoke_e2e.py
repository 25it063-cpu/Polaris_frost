"""Manual end-to-end smoke test on a temporary Chroma index of hand-written [SAMPLE] passages.

Run: ``python -m core.scripts.smoke_e2e``. Uses the real local Ollama (embeddings and
generation) and a real Chroma collection in a temp folder. The passages are placeholders,
not regulation text, and nothing here touches ``data/chroma``.
"""
from __future__ import annotations

import tempfile
import time
from pathlib import Path

import chromadb
import ollama
from chromadb.config import Settings

from core import config, engine
from core.retrieval import search
from core.scripts.check_ollama import _free_ram_gb

PASSAGES = [
    ("sample-p0001-c001", "UK", 1,
     "[SAMPLE] Visitors to the placeholder hut must register at the placeholder desk "
     "before entering. [SAMPLE] The hut is closed on placeholder days."),
    ("sample-p0002-c001", "India", 2,
     "[SAMPLE] Placeholder vehicles must keep to the marked placeholder track at all times."),
    ("sample-p0003-c001", "International", 3,
     "[SAMPLE] In a placeholder emergency, call the placeholder station on channel nine."),
]


def build(path: Path) -> chromadb.Collection:
    client = chromadb.PersistentClient(path=str(path), settings=Settings(anonymized_telemetry=False))
    col = client.create_collection(
        config.COLLECTION_NAME, metadata={"hnsw:space": "cosine", "embed_model": config.EMBED_MODEL}
    )
    oc = ollama.Client(host=config.OLLAMA_HOST, timeout=config.GENERATION_TIMEOUT_S)
    for cid, country, page, text in PASSAGES:
        vec = oc.embed(model=config.EMBED_MODEL, input=text)["embeddings"][0]
        meta = {"doc_id": "sample", "doc": "[SAMPLE] Placeholder Guide", "country": country,
                "type": "Guideline", "date": "Unknown", "page": page, "section": ""}
        col.add(ids=[cid], documents=[text], embeddings=[vec], metadatas=[meta])
    return col


def main() -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        col = build(Path(tmp))
        for question, team in [
            ("Do visitors need to register before entering the hut?", "UK"),
            ("Do visitors need to register before entering the hut?", "India"),
            ("What is the airspeed of a laden swallow?", "Both"),
        ]:
            start = time.perf_counter()
            chunks = search(question, team, 3, collection=col)
            t_search = time.perf_counter() - start
            print(f"Q[{team}] best={chunks[0]['score']:.3f} ids={[c['chunk_id'] for c in chunks]} "
                  f"search={t_search:.1f}s free_RAM={_free_ram_gb():.2f}GB")
            start = time.perf_counter()
            result = engine.run_answer(
                question, team, search_fn=lambda q, t, k: search(q, t, k, collection=col),
                emergency_module=type("M", (), {})(),
            )
            diag = engine.last_diagnostics()
            print(f"  verdict={result['verdict']!r} citations={len(result['citations'])} "
                  f"total={time.perf_counter() - start:.1f}s llm_called={diag.get('llm_called')} "
                  f"error_code={diag.get('error_code')} attempts={diag.get('llm_attempts')}")
            for c in result["citations"]:
                print(f"  quote={c['quote']!r} p{c['page']}")
        del col


if __name__ == "__main__":
    main()
