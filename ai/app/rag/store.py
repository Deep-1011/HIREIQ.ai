import uuid
from functools import lru_cache

from qdrant_client import QdrantClient, models

from ..config import settings
from .chunking import Chunk
from .embeddings import get_embedder


class VectorStore:
    def __init__(self, url: str, collection: str):
        self.client = QdrantClient(location=":memory:") if url == ":memory:" else QdrantClient(url=url)
        self.collection = collection
        self.embedder = get_embedder()
        if not self.client.collection_exists(collection):
            self.client.create_collection(
                collection,
                vectors_config=models.VectorParams(size=self.embedder.dim, distance=models.Distance.COSINE),
            )
            for field in ("candidate_id", "job_ids", "section"):
                self.client.create_payload_index(collection, field, models.PayloadSchemaType.KEYWORD)

    @staticmethod
    def _job_filter(job_id: str | None) -> models.Filter | None:
        if not job_id:
            return None
        return models.Filter(must=[models.FieldCondition(key="job_ids", match=models.MatchValue(value=job_id))])

    def delete_candidate(self, candidate_id: str) -> None:
        self.client.delete(
            self.collection,
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[models.FieldCondition(key="candidate_id", match=models.MatchValue(value=candidate_id))]
                )
            ),
        )

    def upsert(self, chunks: list[Chunk]) -> int:
        if not chunks:
            return 0
        self.delete_candidate(chunks[0].candidate_id)
        vectors = self.embedder.embed([c.text for c in chunks])
        self.client.upsert(
            self.collection,
            points=[
                models.PointStruct(
                    id=str(uuid.uuid5(uuid.NAMESPACE_URL, c.id)),
                    vector=v,
                    payload={
                        "chunk_id": c.id,
                        "candidate_id": c.candidate_id,
                        "candidate_name": c.candidate_name,
                        "job_ids": c.job_ids,
                        "section": c.section,
                        "text": c.text,
                    },
                )
                for c, v in zip(chunks, vectors)
            ],
        )
        return len(chunks)

    def dense(self, query: str, job_id: str | None, limit: int) -> list[dict]:
        res = self.client.query_points(
            self.collection,
            query=self.embedder.embed_query(query),
            query_filter=self._job_filter(job_id),
            limit=limit,
            with_payload=True,
        )
        return [{**p.payload, "dense_score": p.score} for p in res.points]

    def all_chunks(self, job_id: str | None) -> list[dict]:
        out, offset = [], None
        while True:
            points, offset = self.client.scroll(
                self.collection, scroll_filter=self._job_filter(job_id), limit=256, offset=offset, with_payload=True
            )
            out.extend(p.payload for p in points)
            if offset is None:
                return out


@lru_cache
def get_store() -> VectorStore:
    return VectorStore(settings.qdrant_url, settings.collection)
