"""Text embeddings for semantic ranking in retrieval and in the naive-RAG baseline.

Two backends behind one small interface:
- FastEmbedEmbedder: sentence-transformers/all-MiniLM-L6-v2 run through ONNX (fastembed), so
  we get the planned model without installing PyTorch (too heavy for a 512 MB free server).
- LexicalEmbedder: no dependencies; hashed words + character trigrams. Used by tests (fast,
  offline, deterministic) and as the fallback if the model cannot be loaded, so a query never
  fails just because embeddings are unavailable.
"""

from __future__ import annotations

import logging
import math
import re
import threading
import zlib
from pathlib import Path
from typing import Protocol

from app.config import REPO_ROOT, Settings, get_settings

log = logging.getLogger(__name__)

Vector = list[float]


class Embedder(Protocol):
    name: str

    def embed(self, texts: list[str]) -> list[Vector]: ...


def cosine(a: Vector, b: Vector) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


class LexicalEmbedder:
    """Bag of words + character trigrams, hashed into a fixed-size vector.

    "python version" and "runs_python_version" share words; "3.12" and "3.12.1" share trigrams.
    It knows nothing about synonyms; that is what the real model is for.
    """

    name = "lexical (hashed words + trigrams)"

    def __init__(self, dims: int = 512) -> None:
        self.dims = dims

    def _features(self, text: str) -> list[str]:
        words = re.findall(r"[a-z0-9]+(?:\.[0-9]+)*", text.lower().replace("_", " "))
        grams = [w[i : i + 3] for w in (f"#{w}#" for w in words) for i in range(len(w) - 2)]
        return words + grams

    def embed(self, texts: list[str]) -> list[Vector]:
        vectors = []
        for text in texts:
            vec = [0.0] * self.dims
            for feature in self._features(text):
                vec[zlib.crc32(feature.encode()) % self.dims] += 1.0
            vectors.append(vec)
        return vectors


class FastEmbedEmbedder:
    def __init__(self, model_name: str, cache_dir: Path) -> None:
        from fastembed import TextEmbedding  # imported lazily: optional, and slow to import

        self.name = f"{model_name} (fastembed / ONNX)"
        self._model = TextEmbedding(model_name=model_name, cache_dir=str(cache_dir))

    def embed(self, texts: list[str]) -> list[Vector]:
        return [[float(x) for x in vec] for vec in self._model.embed(texts)]


class CachedEmbedder:
    """Remembers vectors by text: the same fact text is embedded once per process."""

    def __init__(self, inner: Embedder, max_items: int = 20_000) -> None:
        self.inner = inner
        self.name = inner.name
        self._cache: dict[str, Vector] = {}
        self._max = max_items
        self._lock = threading.Lock()

    def embed(self, texts: list[str]) -> list[Vector]:
        with self._lock:
            missing = [t for t in dict.fromkeys(texts) if t not in self._cache]
            if missing:
                if len(self._cache) + len(missing) > self._max:
                    self._cache.clear()
                self._cache.update(zip(missing, self.inner.embed(missing), strict=True))
            return [self._cache[t] for t in texts]


def create_embedder(settings: Settings | None = None) -> Embedder:
    """EMBEDDING_BACKEND: 'auto' (model, else lexical), 'fastembed' (model or fail), 'lexical'."""
    s = settings or get_settings()
    if s.embedding_backend in ("auto", "fastembed"):
        try:
            return CachedEmbedder(
                FastEmbedEmbedder(s.embedding_model, REPO_ROOT / ".cache" / "models")
            )
        except Exception as exc:  # missing package, no internet for the first download, ...
            if s.embedding_backend == "fastembed":
                raise
            log.warning("embedding model unavailable (%s); using lexical fallback", exc)
    return CachedEmbedder(LexicalEmbedder())
