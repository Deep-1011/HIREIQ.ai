"""Hybrid retrieval: BM25 (keyword) + dense vectors, fused with Reciprocal Rank Fusion,
always filtered to one job's candidates via metadata.

BM25 is computed over the job's chunks at query time, which is fine for hundreds of resumes per job.
At larger scale, swap it for Qdrant sparse vectors (BM42/SPLADE) and Qdrant's built-in fusion.
"""

import re

from rank_bm25 import BM25Okapi

from .store import get_store

_TOKEN = re.compile(r"[a-z0-9+#]+(?:\.[a-z0-9]+)*")
_STOP = {"the", "a", "an", "and", "or", "of", "with", "who", "has", "have", "in", "for", "to", "is", "are", "which",
         "candidates", "candidate", "any", "do", "does", "what", "their", "yrs", "years", "experience", "on", "at"}
RRF_K = 60


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in _STOP]


def hybrid_search(query: str, job_id: str | None, k: int = 8, candidate_limit: int = 50) -> list[dict]:
    store = get_store()
    docs = store.all_chunks(job_id)
    if not docs:
        return []

    fused: dict[str, dict] = {}

    def add(rank_list: list[dict], key: str) -> None:
        for rank, doc in enumerate(rank_list):
            entry = fused.setdefault(doc["chunk_id"], {**doc, "rrf": 0.0})
            entry["rrf"] += 1.0 / (RRF_K + rank + 1)
            entry[f"{key}_rank"] = rank + 1

    q_tokens = tokenize(query)
    if q_tokens:
        bm25 = BM25Okapi([tokenize(d["text"]) for d in docs])
        scores = bm25.get_scores(q_tokens)
        ranked = sorted(zip(docs, scores), key=lambda x: x[1], reverse=True)
        add([d for d, s in ranked[:candidate_limit] if s > 0], "bm25")
    add(store.dense(query, job_id, candidate_limit), "dense")

    results = sorted(fused.values(), key=lambda d: d["rrf"], reverse=True)[:k]
    for r in results:
        r.pop("job_ids", None)
    return results


def search_candidates(query: str, job_id: str | None, limit: int = 10) -> list[dict]:
    """Group chunk hits by candidate, best chunk first."""
    hits = hybrid_search(query, job_id, k=limit * 4)
    by_candidate: dict[str, dict] = {}
    for h in hits:
        c = by_candidate.setdefault(
            h["candidate_id"],
            {"candidate_id": h["candidate_id"], "candidate_name": h["candidate_name"], "score": 0.0, "evidence": []},
        )
        c["score"] += h["rrf"]
        if len(c["evidence"]) < 2:
            c["evidence"].append({"section": h["section"], "text": h["text"][:300]})
    return sorted(by_candidate.values(), key=lambda c: c["score"], reverse=True)[:limit]
