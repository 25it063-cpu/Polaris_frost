"""Build the local ChromaDB index using the core retrieval contract."""

import argparse
from datetime import datetime, timezone

import chromadb
import ollama
from chromadb.errors import NotFoundError

from core.config import (
    CHROMA_DIR,
    COLLECTION_NAME,
    EMBED_MODEL,
    EMBED_KEEP_ALIVE,
    GENERATION_TIMEOUT_S,
    SCHEMA_VERSION,
    OLLAMA_HOST,
)
from ingest.settings import (
    PDF_DIR,
    BATCH_SIZE,
    CHUNK_TARGET,
    CHUNK_OVERLAP,
)
from ingest.extract import extract_pdfs
from ingest.chunk import create_chunks
from ingest.metadata import add_metadata


def get_embeddings(client, documents: list[str]) -> list[list[float]]:
    response = client.embed(
        model=EMBED_MODEL,
        input=documents,
        keep_alive=EMBED_KEEP_ALIVE,
    )

    if isinstance(response, dict):
        embeddings = response["embeddings"]
    else:
        embeddings = response.embeddings

    if len(embeddings) != len(documents):
        raise RuntimeError("Embedding count does not match document count")

    return embeddings


def build_index(rebuild: bool = False) -> None:
    print("\n--- Polar Librarian Index Builder ---")
    print(f"Chroma path: {CHROMA_DIR}")
    print(f"Collection: {COLLECTION_NAME}")
    print(f"Embedding model: {EMBED_MODEL}")

    pages = extract_pdfs(str(PDF_DIR))
    if not pages:
        raise RuntimeError("No PDF page text was extracted")

    chunks = create_chunks(pages)
    tagged_chunks = add_metadata(chunks)

    if not tagged_chunks:
        raise RuntimeError("No supported document chunks to index")

    ids = [chunk["chunk_id"] for chunk in tagged_chunks]
    if len(ids) != len(set(ids)):
        raise RuntimeError("Duplicate chunk IDs detected")

    if BATCH_SIZE <= 0:
        raise ValueError("BATCH_SIZE must be positive")

    ollama_client = ollama.Client(
        host=OLLAMA_HOST,
        timeout=GENERATION_TIMEOUT_S,
    )

    # Generate all embeddings before replacing the existing collection.
    all_embeddings = []
    total = len(tagged_chunks)

    for start in range(0, total, BATCH_SIZE):
        batch = tagged_chunks[start:start + BATCH_SIZE]
        documents = [item["text"] for item in batch]
        all_embeddings.extend(get_embeddings(ollama_client, documents))
        print(f"Embedded {min(start + len(batch), total)}/{total}")

    client = chromadb.PersistentClient(path=str(CHROMA_DIR))

    try:
        client.get_collection(COLLECTION_NAME)
        collection_exists = True
    except NotFoundError:
        collection_exists = False

    if collection_exists and not rebuild:
        raise RuntimeError(
            f"Collection '{COLLECTION_NAME}' already exists. "
            "Use --rebuild to replace it."
        )

    if collection_exists:
        client.delete_collection(COLLECTION_NAME)

    collection_metadata = {
        "hnsw:space": "cosine",
        "embed_model": EMBED_MODEL,
        "built_at": datetime.now(timezone.utc).isoformat(),
        "schema_version": SCHEMA_VERSION,
        "chunk_target": CHUNK_TARGET,
        "chunk_overlap": CHUNK_OVERLAP,
    }

    collection = client.create_collection(
        name=COLLECTION_NAME,
        metadata=collection_metadata,
    )

    for start in range(0, total, BATCH_SIZE):
        batch = tagged_chunks[start:start + BATCH_SIZE]
        batch_embeddings = all_embeddings[start:start + BATCH_SIZE]

        metadatas = [
            {
                "doc_id": item["doc_id"],
                "doc": item["doc"],
                "country": item["country"],
                "type": item["type"],
                "date": item["date"],
                "page": item["page"],
                "section": item["section"],
            }
            for item in batch
        ]

        collection.add(
            ids=[item["chunk_id"] for item in batch],
            documents=[item["text"] for item in batch],
            embeddings=batch_embeddings,
            metadatas=metadatas,
        )

        print(f"Indexed {min(start + len(batch), total)}/{total}")

    print("\n--- Index Build Complete ---")
    print("Total indexed chunks:", collection.count())
    print("Collection metadata:", collection.metadata)
    print("Indexed countries:", sorted({
        item["country"] for item in tagged_chunks
    }))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build the Polar Librarian ChromaDB index"
    )
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="Delete and recreate the existing collection",
    )
    args = parser.parse_args()

    build_index(rebuild=args.rebuild)


if __name__ == "__main__":
    main()
