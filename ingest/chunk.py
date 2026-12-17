
def create_chunks(
    extracted_pages: list[dict],
    chunk_size: int = 500,
    overlap: int = 80
) -> list[dict]:

    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be smaller than chunk_size")

    chunks = []
    chunk_id = 0

    for page_data in extracted_pages:
        text = page_data["text"].strip()
        words = text.split()

        if not words:
            continue

        start = 0

        while start < len(words):
            end = min(start + chunk_size, len(words))
            chunk_text = " ".join(words[start:end])

            chunks.append({
                "chunk_id": chunk_id,
                "filename": page_data["filename"],
                "page_number": page_data["page_number"],
                "text": chunk_text
            })

            chunk_id += 1

            if end == len(words):
                break

            start = end - overlap

    print(f"Total chunks created: {len(chunks)}")

    return chunks
