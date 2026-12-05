"""Embeddings. Default is fastembed (local ONNX, no API key). `hash` is a dependency-free fallback
for tests and CI: feature-hashed unigrams + bigrams, good enough to exercise the pipeline."""

import hashlib
import re
from functools import lru_cache

import numpy as np

from ..config import settings

_TOKEN = re.compile(r"[a-z0-9+#.]+")


class HashEmbedder:
    dim = 512

    def _vec(self, text: str) -> list[float]:
        toks = _TOKEN.findall(text.lower())
        feats = toks + [f"{a} {b}" for a, b in zip(toks, toks[1:])]
        v = np.zeros(self.dim, dtype=np.float32)
        for f in feats:
            h = int(hashlib.md5(f.encode()).hexdigest(), 16)
            v[h % self.dim] += 1.0 if (h >> 64) & 1 else -1.0
        n = np.linalg.norm(v)
        return (v / n if n else v).tolist()

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)


class FastEmbedder:
    def __init__(self, model: str):
        from fastembed import TextEmbedding

        self.model = TextEmbedding(model_name=model)
        self.dim = len(next(iter(self.model.embed(["dimension probe"]))))

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [v.tolist() for v in self.model.embed(texts)]

    def embed_query(self, text: str) -> list[float]:
        return next(iter(self.model.query_embed(text))).tolist()


@lru_cache
def get_embedder():
    if settings.embeddings == "hash":
        return HashEmbedder()
    return FastEmbedder(settings.embed_model)
