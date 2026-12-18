"""Character-based PDF chunking with page-level source preservation."""

from ingest.settings import CHUNK_TARGET, CHUNK_OVERLAP


def create_chunks(
    extracted_pages: list[dict],
    chunk_size: int = CHUNK_TARGET,
    overlap: int = CHUNK_OVERLAP,
) -> list[dict]:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be smaller than chunk_size")

    chunks = []

    for page_data in extracted_pages:
        text = page_data["text"]

        if not text.strip():
            continue

        start = 0
        chunk_number = 1
        text_length = len(text)

        while start < text_length:
            end = min(start + chunk_size, text_length)

            # Prefer ending at a word boundary when possible.
            if end < text_length:
                boundary = text.rfind(" ", start + chunk_size // 2, end)
                if boundary > start:
                    end = boundary

            chunk_text = text[start:end].strip()

            if chunk_text:
                chunks.append({
                    "filename": page_data["filename"],
                    "page_number": int(page_data["page_number"]),
                    "chunk_number": chunk_number,
                    "text": chunk_text,
                })
                chunk_number += 1

            if end >= text_length:
                break

            next_start = max(start + 1, end - overlap)

            # Avoid starting in the middle of a word.
            next_space = text.find(" ", next_start, end)
            if next_space != -1:
                next_start = next_space + 1

            start = next_start

    print(f"Total chunks created: {len(chunks)}")
    return chunks
