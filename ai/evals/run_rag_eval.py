"""RAG eval: 20 questions over the 30 synthetic resumes.

Retrieval metrics (no LLM needed):
  candidate_recall@8   share of expected candidates that appear in the 8 retrieved chunks
  candidate_precision@8  share of retrieved candidates that are expected
  mrr                  1 / rank of the first relevant chunk
Generation metrics (RAGAS-style, Claude as judge; skipped with LLM_PROVIDER=fake):
  faithfulness         share of the answer's claims supported by the retrieved sources
  context_precision    share of retrieved sources that are relevant to the question
  answer_recall        share of expected candidates named in the answer
  citation_rate        share of answers with at least one [n] citation

Usage (from ai/):  python evals/run_rag_eval.py
"""

import re

from pydantic import BaseModel, Field

from app import llm
from app.config import settings
from app.parser import parse_pdf
from app.rag.answer import SYSTEM, build_prompt
from app.rag.chunking import chunk_resume
from app.rag.search import hybrid_search
from app.rag.store import get_store
from common import DATA, load, mean, norm, save

JOB = "eval-job"
K = 8


class Judgement(BaseModel):
    claims: int = Field(description="Number of factual claims about candidates in the answer")
    supported_claims: int = Field(description="How many of those claims are directly supported by the sources")
    relevant_sources: list[int] = Field(description="Source numbers that are relevant to answering the question")


JUDGE_SYSTEM = "You grade answers from a retrieval-augmented hiring assistant. Be strict and literal."


def index_corpus(cands: list[dict]) -> None:
    store = get_store()
    for i, c in enumerate(cands):
        r = parse_pdf((DATA / "resumes" / c["file"]).read_bytes())
        store.upsert(chunk_resume(f"cand-{i}", r.parsed.name or c["name"], [JOB], r.parsed, r.text))


def generate(question: str, sources: list[dict]) -> str:
    out = []
    for part in llm.stream_text(SYSTEM, build_prompt(question, sources), purpose="eval_ask", fake=lambda: ""):
        if isinstance(part, str):
            out.append(part)
    return "".join(out)


def judge(question: str, answer: str, sources: list[dict]) -> Judgement:
    prompt = (
        f"{build_prompt(question, sources)}\n\nAnswer to grade:\n{answer}\n\n"
        "Count the factual claims about candidates in the answer and how many are supported by the sources. "
        "List the source numbers that are relevant to the question."
    )
    empty = Judgement(claims=0, supported_claims=0, relevant_sources=[])
    j, _ = llm.structured(Judgement, JUDGE_SYSTEM, prompt, purpose="eval_judge", fake=lambda: empty)
    return j


def main() -> None:
    cands = load("expected.json")
    index_corpus(cands)
    use_llm = settings.llm_provider != "fake"
    rows = []
    for q in load("rag_questions.json"):
        sources = hybrid_search(q["question"], JOB, k=K)
        expected = {norm(n) for n in q["expected_names"]}
        got = [norm(s["candidate_name"]) for s in sources]
        first = next((i for i, n in enumerate(got, start=1) if n in expected), None)
        row = {
            "question": q["question"],
            "candidate_recall": len(expected & set(got)) / len(expected),
            "candidate_precision": len(expected & set(got)) / len(set(got)) if got else 0.0,
            "mrr": 1 / first if first else 0.0,
        }
        if use_llm:
            answer = generate(q["question"], sources)
            j = judge(q["question"], answer, sources)
            row.update({
                "answer": answer,
                "faithfulness": j.supported_claims / j.claims if j.claims else 1.0,
                "context_precision": len(set(j.relevant_sources)) / len(sources) if sources else 0.0,
                "answer_recall": sum(norm(n) in norm(answer) for n in q["expected_names"]) / len(q["expected_names"]),
                "cited": bool(re.search(r"\[\d+\]", answer)),
            })
        rows.append(row)

    summary = {
        "provider": settings.llm_provider, "embeddings": settings.embeddings, "questions": len(rows), "k": K,
        "candidate_recall@8": mean(r["candidate_recall"] for r in rows),
        "candidate_precision@8": mean(r["candidate_precision"] for r in rows),
        "mrr": mean(r["mrr"] for r in rows),
    }
    if use_llm:
        summary.update({
            "faithfulness": mean(r["faithfulness"] for r in rows),
            "context_precision": mean(r["context_precision"] for r in rows),
            "answer_recall": mean(r["answer_recall"] for r in rows),
            "citation_rate": mean(r["cited"] for r in rows),
        })
    path = save(f"rag_{settings.llm_provider}_{settings.embeddings}.json", {"summary": summary, "rows": rows})
    for k, v in summary.items():
        print(f"{k:24} {v}")
    print(f"\nSaved {path}")


if __name__ == "__main__":
    main()
