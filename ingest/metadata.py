"""Attach verified manifest metadata to extracted PDF chunks."""

import json

from ingest.settings import MANIFEST_PATH
from core.types import COUNTRIES


def load_manifest() -> dict:
    with MANIFEST_PATH.open("r", encoding="utf-8-sig") as file:
        manifest = json.load(file)

    if manifest.get("schema_version") != 1:
        raise ValueError("Unsupported manifest schema version")

    return manifest


def add_metadata(chunks: list[dict]) -> list[dict]:
    manifest = load_manifest()

    documents = {
        item["filename"]: item
        for item in manifest.get("documents", [])
    }

    tagged_chunks = []
    excluded = {
        item["filename"]
        for item in manifest.get("excluded_documents", [])
    }

    for chunk in chunks:
        filename = chunk["filename"]

        if filename in excluded:
            continue

        info = documents.get(filename)

        if info is None:
            raise ValueError(
                f"PDF missing from manifest: {filename}"
            )

        country = info["country"]

        if country not in COUNTRIES:
            raise ValueError(
                f"Unsupported country '{country}' in {filename}"
            )

        doc_id = info["doc_id"]
        page = int(chunk["page_number"])
        number = int(chunk["chunk_number"])

        chunk_id = f"{doc_id}-p{page:04d}-c{number:03d}"

        tagged_chunks.append({
            "chunk_id": chunk_id,
            "text": chunk["text"],
            "doc_id": doc_id,
            "doc": info["title"],
            "country": country,
            "type": info["type"],
            "date": info["date"],
            "page": page,
            "section": "Not identified",
        })

    print(f"Metadata added to {len(tagged_chunks)} chunks")
    return tagged_chunks
