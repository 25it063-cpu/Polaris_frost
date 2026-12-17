
from pathlib import Path

DOCUMENT_METADATA = {
    "antarctic_treaty.pdf": {
        "country": "International",
        "type": "Treaty",
        "date": "1959-12-01"
    },
    "environmental_protocol.pdf": {
        "country": "International",
        "type": "Environmental Protocol",
        "date": "1991-06-14"
    },
    "indian_antarctic_act.pdf": {
        "country": "India",
        "type": "Legislation",
        "date": "2022-08-06"
    },
    "uk_antarctic_act.pdf": {
        "country": "UK",
        "type": "Legislation",
        "date": "1994-07-21"
    },
    "antarctic_field_safety_manual.pdf": {
        "country": "USA",
        "type": "Field Safety Manual",
        "date": "2027"
    }
}


def add_metadata(chunks: list[dict]) -> list[dict]:
    tagged_chunks = []

    for chunk in chunks:
        filename = Path(chunk["filename"]).name

        while filename.lower().endswith(".pdf.pdf"):
            filename = filename[:-4]

        document_info = DOCUMENT_METADATA.get(filename)

        if document_info is None:
            document_info = {
                "country": "Unknown",
                "type": "Unknown",
                "date": "Unknown"
            }

        tagged_chunk = {
            **chunk,
            "doc": filename,
            "country": document_info["country"],
            "type": document_info["type"],
            "date": document_info["date"],
            "page": chunk["page_number"],
            "section": "Not identified"
        }

        tagged_chunks.append(tagged_chunk)

    print(f"Metadata added to {len(tagged_chunks)} chunks")
    return tagged_chunks
