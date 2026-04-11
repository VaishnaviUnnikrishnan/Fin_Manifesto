"""indexing/embedder.py — singleton embedding model, CPU-optimised."""

import logging
import numpy as np
from sentence_transformers import SentenceTransformer
from config import EMBEDDING_MODEL, EMBEDDING_DIM

log = logging.getLogger(__name__)
_model = None


def get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        log.info("Loading embedding model: %s", EMBEDDING_MODEL)
        _model = SentenceTransformer(EMBEDDING_MODEL)
        log.info("Embedding model ready. Dim=%d", EMBEDDING_DIM)
    return _model


def embed(texts: list, batch_size: int = 128) -> np.ndarray:
    model = get_model()
    return model.encode(
        texts,
        batch_size            = batch_size,
        show_progress_bar     = len(texts) > 100,
        normalize_embeddings  = True,
        convert_to_numpy      = True,
    )


def embed_one(text: str) -> list:
    return embed([text], batch_size=1)[0].tolist()
