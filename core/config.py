"""Shared constants for The Polar Librarian.

Model names, the Ollama host and the generation timeout can be overridden with
environment variables. Chunk size and overlap live in ``ingest/settings.py``.
"""

from __future__ import annotations

import ipaddress
import math
import os
from pathlib import Path
from urllib.parse import urlparse

from core.types import Country, Team

# ---------------------------------------------------------------- paths
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
MANIFEST_PATH = DATA_DIR / "manifest.json"
CHROMA_DIR = DATA_DIR / "chroma"

# ---------------------------------------------------------------- Ollama
def _is_loopback_name(hostname: str) -> bool:
    if hostname == "localhost":
        return True
    try:
        return ipaddress.ip_address(hostname).is_loopback
    except ValueError:
        return False


def _loopback_host(value: str) -> str:
    """Return the normalized URL if ``value`` is a well-formed loopback HTTP(S) URL.

    A value without a scheme (``localhost:11434``) gets the plain http scheme;
    explicit http/https URLs are returned unchanged. Anything else raises ValueError. Credentials,
    paths, queries, fragments, bad ports and non-loopback hosts are rejected.
    """
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ValueError(f"Ollama host must be a non-empty URL without surrounding spaces, got {value!r}")
    if any(ch.isspace() for ch in value):
        raise ValueError(f"Ollama host must not contain whitespace, got {value!r}")
    try:
        normalized = value if "://" in value else f"http://{value}"  # offline-ok: loopback only
        parsed = urlparse(normalized)
        port = parsed.port  # raises ValueError for non-numeric or out-of-range ports
        hostname = parsed.hostname
    except ValueError as exc:
        raise ValueError(f"Ollama host is malformed: {value!r} ({exc})") from exc
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Ollama host scheme must be http or https, got {value!r}")
    if "@" in parsed.netloc or parsed.username is not None or parsed.password is not None:
        raise ValueError("Ollama host must not contain credentials")
    if not hostname or not _is_loopback_name(hostname.lower()):
        raise ValueError(
            f"Ollama host must be a loopback address (offline-first), got {value!r}"
        )
    if parsed.netloc.endswith(":") or (port is not None and not 1 <= port <= 65535):
        raise ValueError(f"Ollama host has an invalid port: {value!r}")
    if parsed.path not in ("", "/") or parsed.params or parsed.query or parsed.fragment:
        raise ValueError(f"Ollama host must not include a path, query or fragment: {value!r}")
    return normalized


def _model_tag(name: str, default: str) -> str:
    """Return the model tag from env var ``name``; reject empty or whitespace-only values."""
    value = os.environ.get(name, default)
    if not value.strip():
        raise ValueError(f"{name} must not be empty or whitespace-only")
    return value


def _positive_finite_seconds(name: str, default: str) -> float:
    """Return env var ``name`` as a finite number greater than zero."""
    raw = os.environ.get(name, default)
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be a number, got {raw!r}") from exc
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be a finite number greater than 0, got {raw!r}")
    return value


OLLAMA_HOST: str = _loopback_host(os.environ.get("POLAR_OLLAMA_HOST", "http://localhost:11434"))

# Model tags are configuration. Verify them with `ollama list` on the demo laptop.
# Never substitute a different tag silently.
LLM_MODEL: str = _model_tag("POLAR_LLM_MODEL", "qwen3.5:4b")
EMBED_MODEL: str = _model_tag("POLAR_EMBED_MODEL", "qwen3-embedding:0.6b")

LLM_TEMPERATURE: float = 0.0
LLM_SEED: int = 0
GENERATION_TIMEOUT_S: float = _positive_finite_seconds("POLAR_GENERATION_TIMEOUT_S", "120")
# Unload the embedding model right after each query so it never shares RAM with the LLM
# (T0: only about 4 GB free). Costs a few seconds per question. Set e.g. "10m" to keep it loaded.
def _keep_alive(name: str, default: str) -> float | str:
    """Return env var ``name`` as seconds (number) or a duration string such as ``10m``."""
    raw = os.environ.get(name, default).strip()
    if not raw:
        raise ValueError(f"{name} must not be empty")
    try:
        return float(raw)
    except ValueError:
        return raw


EMBED_KEEP_ALIVE: float | str = _keep_alive("POLAR_EMBED_KEEP_ALIVE", "0")
LLM_NUM_CTX = 4096  # context window requested from Ollama
LLM_MAX_NEW_TOKENS = 600  # cap on generated tokens; truncated JSON counts as invalid
LLM_KEEP_ALIVE = "10m"  # keep the model loaded between questions
LLM_MAX_QUOTES = 4  # most quotes the schema lets the model propose
LLM_MAX_ATTEMPTS = 2  # first try plus one retry on invalid output

# ---------------------------------------------------------------- index
COLLECTION_NAME = "polar_chunks"
SCHEMA_VERSION = 1

# ---------------------------------------------------------------- team filter
# Both = union of India, UK and International documents (decision A1).
TEAM_COUNTRIES: dict[Team, tuple[Country, ...]] = {
    "India": ("India", "International"),
    "UK": ("UK", "International"),
    "Both": ("India", "UK", "International"),
}

# ---------------------------------------------------------------- retrieval
TOP_K = 6
# Similarity score = 1 - cosine_distance. Higher is better. A best score below
# this value means "Not in library" without calling the LLM; equality passes.
# UNCALIBRATED placeholder: calibrate in T18/T24 on the tuning questions.
MIN_RETRIEVAL_SCORE = 0.30

# ---------------------------------------------------------------- limits
MAX_QUESTION_CHARS = 1000
MIN_QUOTE_CHARS = 20
MAX_QUOTE_CHARS = 600
MAX_CITATIONS = 4
MAX_EMERGENCY_STEPS = 5

# ---------------------------------------------------------------- fixed text
NOT_IN_LIBRARY_ANSWER = "No verified evidence for this question was found in the local library."
