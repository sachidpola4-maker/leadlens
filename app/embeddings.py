"""Turn text into vectors so leads can be searched by meaning.

An embedding is a list of numbers that represents what a piece of text means.
Texts with similar meaning get vectors that point in a similar direction, so
"HVAC contractor" lands near "heating and air conditioning repair" even
though they share no words. Search = embed the query, then find the stored
vectors closest to it.

Two embedders live here:

  SentenceTransformerEmbedder  the real one, a small neural network that
                               runs on a laptop (all-MiniLM-L6-v2).
  HashingEmbedder              a simple word-overlap stand-in with no
                               downloads, used by the tests and as a fallback.

Both return L2-normalized float32 vectors, so the dot product of two vectors
is their cosine similarity.
"""

import hashlib
import os
import re

import numpy as np


class HashingEmbedder:
    """Bag-of-words: each word is hashed to one of `dim` slots.

    It only matches on shared words, so it is keyword search, not real
    semantic search. It is deterministic and instant, which is what tests need.
    """

    name = "hashing-256"

    def __init__(self, dim: int = 256):
        self.dim = dim

    def embed(self, texts: list[str]) -> np.ndarray:
        vectors = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row, text in enumerate(texts):
            for word in re.findall(r"[a-z0-9]+", text.lower()):
                # md5 instead of Python's hash(), which changes between runs.
                slot = int(hashlib.md5(word.encode()).hexdigest(), 16) % self.dim
                vectors[row, slot] += 1.0
        return normalize(vectors)


class SentenceTransformerEmbedder:
    """Semantic embeddings from the sentence-transformers library."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        # Imported here, not at the top of the file, because loading the
        # library takes a few seconds and the tests don't need it.
        from sentence_transformers import SentenceTransformer

        self.name = f"sentence-transformers/{model_name}"
        self.model = SentenceTransformer(model_name)

    def embed(self, texts: list[str]) -> np.ndarray:
        vectors = self.model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return np.asarray(vectors, dtype=np.float32)


def normalize(vectors: np.ndarray) -> np.ndarray:
    """Scale each row to length 1. Rows of all zeros are left as zeros."""
    lengths = np.linalg.norm(vectors, axis=1, keepdims=True)
    lengths[lengths == 0] = 1.0
    return vectors / lengths


def get_embedder():
    """Pick the embedder. Set LEADLENS_EMBEDDER=hashing to skip the model."""
    if os.environ.get("LEADLENS_EMBEDDER", "").strip().lower() == "hashing":
        return HashingEmbedder()
    try:
        return SentenceTransformerEmbedder()
    except Exception as error:  # library missing, or model could not download
        print(f"[leadlens] sentence-transformers unavailable ({error}); using keyword fallback")
        return HashingEmbedder()


def lead_text(lead: dict) -> str:
    """The sentence that gets embedded for one lead."""
    parts = [
        f"{lead['title']} at {lead['company']}" if lead["title"] else lead["company"],
        lead["industry"],
        lead["description"],
    ]
    return ". ".join(part for part in parts if part)


def top_matches(query_vector: np.ndarray, lead_vectors: np.ndarray, limit: int) -> list[tuple[int, float]]:
    """Return (row index, similarity) for the closest leads, best first."""
    if len(lead_vectors) == 0:
        return []
    scores = lead_vectors @ query_vector          # one dot product per lead
    order = np.argsort(-scores)[:limit]
    return [(int(index), float(scores[index])) for index in order]
