"""One shared sentence-embedding model, loaded on first use."""

from functools import lru_cache

import numpy as np

from src import config


@lru_cache(maxsize=1)
def get_model():
    from sentence_transformers import SentenceTransformer  # slow import; keep it off the module load path

    return SentenceTransformer(config.EMBEDDING_MODEL)


def embed(texts: list[str]) -> np.ndarray:
    """Unit-length embeddings, so a dot product is cosine similarity."""
    return get_model().encode(texts, normalize_embeddings=True, show_progress_bar=False)
