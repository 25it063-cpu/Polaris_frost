
from pathlib import Path

import chromadb
import ollama


DB_PATH = "data/index"
COLLECTION_NAME = "polar_documents"
EMBEDDING_MODEL = "qwen3-embedding:0.6b"


def index_chunks(chunks: list[dict]) -> None:
    if not chunks:
        print("No chunks available to index.")
        return

    # Create persistent local ChromaDB database
    client = chromadb.PersistentClient(path=DB_PATH)

    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"description": "Polar field documents"}
    )

    batch_size = 20
    total = len(chunks)

    for start in range(0, total, batch_size):
        batch = chunks[start:start + batch_size]

        documents = [chunk["text"] for chunk in batch]

        # Generate embeddings using local Ollama model
        response = ollama.embed(
            model=EMBEDDING_MODEL,
            input=documents
        )

        embeddings = response["embeddings"]

        ids = [
            f'{chunk["doc"]}_{chunk["page"]}_{chunk["chunk_id"]}'
            for chunk in batch
        ]

        metadatas = [
            {
                "doc": str(chunk["doc"]),
                "country": str(chunk["country"]),
                "type": str(chunk["type"]),
                "date": str(chunk["date"]),
                "page": int(chunk["page"]),
                "section": str(chunk["section"]),
                "chunk_id": int(chunk["chunk_id"])
            }
            for chunk in batch
        ]

        collection.upsert(
            ids=ids,
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas
        )

        print(f"Indexed {min(start + batch_size, total)}/{total} chunks")

    print("\nIndexing completed successfully!")
    print(f"Total chunks in database: {collection.count()}")


if __name__ == "__main__":
    from ingest.extract import extract_pdfs
    from ingest.chunk import create_chunks
    from ingest.metadata import add_metadata

    pages = extract_pdfs()
    chunks = create_chunks(pages)
    tagged_chunks = add_metadata(chunks)

    index_chunks(tagged_chunks)
