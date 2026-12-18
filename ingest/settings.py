"""Configuration for the Polar Librarian ingestion pipeline."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
PDF_DIR = DATA_DIR / "pdfs"
MANIFEST_PATH = DATA_DIR / "manifest.json"
CHROMA_DIR = DATA_DIR / "chroma"

CHUNK_TARGET = 800
CHUNK_OVERLAP = 120

BATCH_SIZE = 20
SCHEMA_VERSION = 1

COLLECTION_NAME = "polar_chunks"
