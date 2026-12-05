"""/ask: answer recruiter questions about a job's candidate pool with numbered citations."""

import json
from collections.abc import Iterator

from .. import guardrails, llm
from ..usage import Usage
from .search import hybrid_search

SYSTEM = f"""You answer a recruiter's questions about the candidates who applied to one job.
{guardrails.UNTRUSTED_NOTE}
Rules:
- Use only the numbered sources. If they don't contain the answer, say you couldn't find it.
- Cite every claim with the source number in square brackets, like [2]. Cite at least one source per candidate you mention.
- Name the candidates you refer to. Be concise: a short paragraph or a "- " list, plain text without Markdown emphasis.
- Never judge candidates on gender, age, nationality, religion or other protected attributes."""


def build_prompt(question: str, sources: list[dict]) -> str:
    blocks = "\n\n".join(
        f'<source id="{i}" candidate="{s["candidate_name"]}" section="{s["section"]}">\n'
        f"{guardrails.sanitize(s['text'])}\n</source>"
        for i, s in enumerate(sources, start=1)
    )
    return f"<resume>\n{blocks}\n</resume>\n\nQuestion: {question}"


def _fake_answer(sources: list[dict]) -> str:
    if not sources:
        return "I couldn't find anything relevant in the uploaded resumes."
    seen, parts = set(), []
    for i, s in enumerate(sources, start=1):
        if s["candidate_name"] not in seen:
            seen.add(s["candidate_name"])
            parts.append(f"{s['candidate_name']} [{i}]")
    return "Relevant candidates: " + ", ".join(parts[:5]) + "."


def public_source(i: int, s: dict) -> dict:
    return {
        "id": i,
        "candidate_id": s["candidate_id"],
        "candidate_name": s["candidate_name"],
        "section": s["section"],
        "text": s["text"],
        "score": round(s["rrf"], 4),
    }


def answer(question: str, job_id: str, k: int = 8) -> tuple[list[dict], Iterator[str | Usage]]:
    sources = hybrid_search(question, job_id, k=k)
    if not sources:
        def empty() -> Iterator[str | Usage]:
            yield "There are no parsed resumes for this job yet."
        return [], empty()
    stream = llm.stream_text(
        SYSTEM, build_prompt(question, sources), purpose="ask", fake=lambda: _fake_answer(sources), job_id=job_id
    )
    return [public_source(i, s) for i, s in enumerate(sources, start=1)], stream


def sse(event: str, data) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"
