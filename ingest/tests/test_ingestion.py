import pytest

from ingest.chunk import create_chunks
from ingest.metadata import add_metadata


def test_chunking_preserves_page_and_text():
    pages = [
        {
            "filename": "sample.pdf",
            "page_number": 1,
            "text": "Antarctic safety regulations. " * 100,
        }
    ]

    chunks = create_chunks(pages, chunk_size=200, overlap=30)

    assert len(chunks) > 1
    assert all(chunk["page_number"] == 1 for chunk in chunks)
    assert all(chunk["text"].strip() for chunk in chunks)


def test_chunking_rejects_invalid_size():
    with pytest.raises(ValueError):
        create_chunks([], chunk_size=0)


def test_chunking_rejects_invalid_overlap():
    with pytest.raises(ValueError):
        create_chunks([], chunk_size=100, overlap=100)


def test_manifest_metadata_matches_required_contract():
    raw_chunks = [
        {
            "filename": "indian_antarctic_act.pdf",
            "page_number": 1,
            "chunk_number": 1,
            "text": "The Indian Antarctic Act, 2022.",
        }
    ]

    result = add_metadata(raw_chunks)

    assert len(result) == 1

    chunk = result[0]

    assert chunk["doc_id"] == "indian-antarctic-act-2022"
    assert chunk["country"] == "India"
    assert chunk["page"] == 1
    assert chunk["section"] == "Not identified"
    assert chunk["chunk_id"] == "indian-antarctic-act-2022-p0001-c001"
