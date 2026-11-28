"""sentence-transformers wrapper for e5 models (needs "passage: " / "query: " prefixes)."""

import threading
from functools import lru_cache

from app.config import Settings, get_settings

PASSAGE_PREFIX = "passage: "
QUERY_PREFIX = "query: "


class Embedder:
    def __init__(self, model=None, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self._model = model
        self._lock = threading.Lock()

    @property
    def loaded(self) -> bool:
        return self._model is not None

    @property
    def model(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from sentence_transformers import SentenceTransformer

                    self._model = SentenceTransformer(
                        self.settings.embedding_model, device=self.settings.embedding_device
                    )
        return self._model

    def count_tokens(self, text: str) -> int:
        return len(self.model.tokenizer.encode(text, add_special_tokens=False))

    def _encode(self, texts: list[str]) -> list[list[float]]:
        vectors = self.model.encode(
            texts, batch_size=self.settings.embedding_batch_size, normalize_embeddings=True
        )
        return [[float(x) for x in v] for v in vectors]

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return self._encode([PASSAGE_PREFIX + t for t in texts])

    def embed_query(self, text: str) -> list[float]:
        return self._encode([QUERY_PREFIX + text])[0]


@lru_cache
def get_default_embedder() -> Embedder:
    return Embedder()
