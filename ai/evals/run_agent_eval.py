"""Screening accuracy: the agent's scorer vs. a hand-written rubric ranking of 10 candidates
for the demo "Senior Node.js Backend Engineer" job (see data/screening_truth.json).

Metrics: Spearman rank correlation, top-3 overlap, NDCG@5.
Usage (from ai/):  python evals/run_agent_eval.py
"""

import math

from app.agent.graph import _job_info, score_candidate
from app.config import settings
from app.parser import parse_pdf
from common import DATA, load, save


def spearman(a: list[str], b: list[str]) -> float:
    n = len(a)
    pos = {x: i for i, x in enumerate(b)}
    d2 = sum((i - pos[x]) ** 2 for i, x in enumerate(a))
    return round(1 - 6 * d2 / (n * (n * n - 1)), 3)


def ndcg(pred: list[str], truth: list[str], k: int = 5) -> float:
    rel = {x: len(truth) - i for i, x in enumerate(truth)}
    dcg = sum(rel[x] / math.log2(i + 2) for i, x in enumerate(pred[:k]))
    idcg = sum(rel[x] / math.log2(i + 2) for i, x in enumerate(truth[:k]))
    return round(dcg / idcg, 3)


def main() -> None:
    truth = load("screening_truth.json")
    job = _job_info({"id": "eval", **truth["job"]})
    scored = []
    for t in truth["ranking"]:
        r = parse_pdf((DATA / "resumes" / t["file"]).read_bytes())
        s = score_candidate(job, {"id": t["name"], "name": t["name"], "parsed": r.parsed.model_dump()})
        scored.append({"name": t["name"], "agent_score": s["score"], "truth_score": t["truth_score"], "explanation": s["explanation"]})
    truth_order = [t["name"] for t in truth["ranking"]]
    agent_order = [s["name"] for s in sorted(scored, key=lambda s: s["agent_score"], reverse=True)]
    summary = {
        "provider": settings.llm_provider,
        "candidates": len(scored),
        "spearman": spearman(agent_order, truth_order),
        "top3_overlap": len(set(agent_order[:3]) & set(truth_order[:3])) / 3,
        "ndcg@5": ndcg(agent_order, truth_order),
    }
    payload = {"summary": summary, "agent_order": agent_order, "truth_order": truth_order, "scores": scored}
    path = save(f"agent_{settings.llm_provider}.json", payload)
    for k, v in summary.items():
        print(f"{k:16} {v}")
    print(f"\nSaved {path}")


if __name__ == "__main__":
    main()
