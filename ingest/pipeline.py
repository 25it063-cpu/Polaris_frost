
from ingest.extract import extract_pdfs
from ingest.chunk import create_chunks
from ingest.metadata import add_metadata
from ingest.index import index_chunks


def run_pipeline():
    print("\nStarting Polar Librarian ingestion pipeline...\n")

    pages = extract_pdfs()
    chunks = create_chunks(pages)
    tagged_chunks = add_metadata(chunks)

    index_chunks(tagged_chunks)

    print("\nDocument ingestion pipeline completed!")


if __name__ == "__main__":
    run_pipeline()
