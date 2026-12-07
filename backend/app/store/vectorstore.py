"""Qdrant store with two vectors per chunk: dense (meaning) and sparse (keywords).
Search runs both and merges them with Reciprocal Rank Fusion."""
from functools import lru_cache

from qdrant_client import QdrantClient, models

from app.config import get_settings
from app.models import Chunk

from . import sparse
from .embeddings import get_embedder

DENSE, SPARSE = "dense", "bm25"


class VectorStore:
    def __init__(self):
        s = get_settings()
        self.collection = s.qdrant_collection
        if s.qdrant_url:
            self.client = QdrantClient(url=s.qdrant_url, api_key=s.qdrant_api_key)
        else:
            self.client = QdrantClient(path=str(s.data_dir / "qdrant"))
        if not self.client.collection_exists(self.collection):
            self.client.create_collection(
                self.collection,
                vectors_config={DENSE: models.VectorParams(size=get_embedder().dim, distance=models.Distance.COSINE)},
                sparse_vectors_config={SPARSE: models.SparseVectorParams(modifier=models.Modifier.IDF)},
            )
            if s.qdrant_url:  # payload indexes are a server feature
                for field in ("doc_id", "type"):
                    self.client.create_payload_index(self.collection, field, models.PayloadSchemaType.KEYWORD)

    def upsert(self, chunks: list[Chunk], vectors: list[list[float]], filename: str) -> None:
        points = [
            models.PointStruct(
                id=c.id,
                vector={DENSE: v, SPARSE: sparse.encode_document(c.text)},
                payload={"doc_id": c.doc_id, "filename": filename, "type": c.type, "page": c.page,
                         "text": c.text, "heading": c.heading, "asset_url": c.asset_url, "meta": c.meta},
            )
            for c, v in zip(chunks, vectors)
        ]
        for i in range(0, len(points), 256):
            self.client.upsert(self.collection, points[i:i + 256])

    def search(self, query: str, limit: int = 8, doc_ids: list[str] | None = None,
               mode: str = "hybrid") -> list[dict]:
        flt = None
        if doc_ids:
            flt = models.Filter(must=[models.FieldCondition(key="doc_id", match=models.MatchAny(any=doc_ids))])
        dense_q = get_embedder().embed_query(query)
        if mode == "dense":
            res = self.client.query_points(self.collection, query=dense_q, using=DENSE,
                                           query_filter=flt, limit=limit, with_payload=True)
        elif mode == "keyword":
            res = self.client.query_points(self.collection, query=sparse.encode_query(query), using=SPARSE,
                                           query_filter=flt, limit=limit, with_payload=True)
        else:
            res = self.client.query_points(
                self.collection,
                prefetch=[
                    models.Prefetch(query=dense_q, using=DENSE, filter=flt, limit=limit * 3),
                    models.Prefetch(query=sparse.encode_query(query), using=SPARSE, filter=flt, limit=limit * 3),
                ],
                query=models.FusionQuery(fusion=models.Fusion.RRF),
                limit=limit, with_payload=True,
            )
        return [{"id": str(p.id), "score": round(p.score, 4), **p.payload} for p in res.points]

    def chunks_for(self, doc_id: str, type_: str | None = None, limit: int = 500) -> list[dict]:
        must = [models.FieldCondition(key="doc_id", match=models.MatchValue(value=doc_id))]
        if type_:
            must.append(models.FieldCondition(key="type", match=models.MatchValue(value=type_)))
        pts, _ = self.client.scroll(self.collection, scroll_filter=models.Filter(must=must),
                                    limit=limit, with_payload=True)
        return sorted((p.payload for p in pts), key=lambda p: p["page"])

    def delete_doc(self, doc_id: str) -> None:
        self.client.delete(self.collection, points_selector=models.FilterSelector(filter=models.Filter(
            must=[models.FieldCondition(key="doc_id", match=models.MatchValue(value=doc_id))])))


@lru_cache
def get_store() -> VectorStore:
    return VectorStore()
