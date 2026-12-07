"""Local embeddings via FastEmbed (ONNX, CPU, no API key). Swap for Voyage or another
hosted model later by implementing the same `embed` / `dim` interface."""
from functools import lru_cache

from fastembed import TextEmbedding

from app.config import get_settings


class Embedder:
    def __init__(self, model_name: str):
        self.model = TextEmbedding(model_name=model_name)
        self.dim = len(next(iter(self.model.embed(["dim probe"]))))

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [v.tolist() for v in self.model.embed(texts, batch_size=32)]

    def embed_query(self, text: str) -> list[float]:
        return next(iter(self.model.query_embed(text))).tolist()


@lru_cache
def get_embedder() -> Embedder:
    return Embedder(get_settings().embedding_model)
