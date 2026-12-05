"""LangGraph screening agent.

load_job → retrieve_candidates → score_each → rank → human_review (interrupt) → save_shortlist

State is checkpointed to SQLite after every node, so a run paused at human_review survives a
restart and resumes when the recruiter submits decisions.
"""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from .. import guardrails, heuristics, llm
from ..schemas import CandidateScore, JobInfo, ParsedResume
from .tools import ScreeningTools

SCORE_SYSTEM = f"""You screen candidates for a job. Score each candidate 0-100 on fit.
{guardrails.UNTRUSTED_NOTE}
Scoring guide: must-have skills matter most (about 60%), then experience fit against the range (about 30%),
then other relevant skills and projects (about 10%). Missing several must-haves caps the score at 50.
You never see names or protected attributes; never guess them. Base the score only on skills and experience."""

MAX_CANDIDATES = 25


class ScreeningState(TypedDict, total=False):
    job_id: str
    job: dict
    candidates: list[dict]
    scores: list[dict]
    ranked: list[dict]
    decisions: dict
    saved: dict


def _job_info(job: dict) -> JobInfo:
    exp = job.get("experience") or {}
    return JobInfo(
        id=str(job.get("id") or job.get("_id")),
        title=job.get("title", ""),
        description=job.get("description", ""),
        must_have_skills=job.get("mustHaveSkills", []),
        experience_min=exp.get("min", 0) or 0,
        experience_max=exp.get("max", 0) or 0,
    )


def score_candidate(job: JobInfo, candidate: dict) -> dict:
    parsed = ParsedResume.model_validate(candidate["parsed"])
    view = guardrails.scoring_view(parsed)
    prompt = (
        f"Job: {job.title}\nMust-have skills: {', '.join(job.must_have_skills) or 'none listed'}\n"
        f"Experience range: {job.experience_min}-{job.experience_max or 'any'} years\n"
        f"Description:\n{job.description[:3000]}\n\n"
        f"Candidate profile (JSON, redacted):\n<resume>\n{view}\n</resume>"
    )
    result, _ = llm.structured(
        CandidateScore,
        SCORE_SYSTEM,
        prompt,
        purpose="score_candidate",
        fake=lambda: heuristics.score(job, view),
        max_tokens=4000,
        candidate_id=candidate["id"],
        job_id=job.id,
    )
    return {"candidate_id": candidate["id"], "name": candidate.get("name"), **result.model_dump()}


def build_graph(tools: ScreeningTools, checkpointer=None, max_workers: int = 4):
    def load_job(state: ScreeningState) -> ScreeningState:
        return {"job": tools.get_job(state["job_id"])}

    def retrieve_candidates(state: ScreeningState) -> ScreeningState:
        job = state["job"]
        query = " ".join([job.get("title", "")] + job.get("mustHaveSkills", []))
        hits = tools.search_candidates(state["job_id"], query, MAX_CANDIDATES)
        candidates = []
        for hit in hits:
            profile = tools.get_candidate_profile(hit["candidate_id"])
            if profile and profile.get("parsed") and profile.get("status") == "parsed":
                candidates.append(profile)
        return {"candidates": candidates}

    def score_each(state: ScreeningState) -> ScreeningState:
        job = _job_info(state["job"])
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            scores = list(pool.map(lambda c: score_candidate(job, c), state["candidates"]))
        return {"scores": scores}

    def rank(state: ScreeningState) -> ScreeningState:
        ranked = sorted(state["scores"], key=lambda s: s["score"], reverse=True)
        return {"ranked": [{**s, "rank": i + 1} for i, s in enumerate(ranked)]}

    def human_review(state: ScreeningState) -> ScreeningState:
        # Pauses the graph. Resumed with Command(resume={"decisions": {candidate_id: "approve" | "reject"}}).
        answer = interrupt({"job_id": state["job_id"], "ranked": state["ranked"]})
        return {"decisions": answer.get("decisions", {})}

    def save_shortlist(state: ScreeningState) -> ScreeningState:
        decisions = state.get("decisions") or {}
        entries = [
            {
                "candidate_id": r["candidate_id"],
                "score": r["score"],
                "rank": r["rank"],
                "decision": decisions.get(r["candidate_id"], "reject"),
                "reasoning": r["explanation"],
                "skills_matched": r["skills_matched"],
                "skills_missing": r["skills_missing"],
                "experience_fit": r["experience_fit"],
            }
            for r in state["ranked"]
        ]
        return {"saved": tools.save_shortlist(state["job_id"], entries)}

    g = StateGraph(ScreeningState)
    for name, fn in [
        ("load_job", load_job),
        ("retrieve_candidates", retrieve_candidates),
        ("score_each", score_each),
        ("rank", rank),
        ("human_review", human_review),
        ("save_shortlist", save_shortlist),
    ]:
        g.add_node(name, fn)
    g.add_edge(START, "load_job")
    g.add_edge("load_job", "retrieve_candidates")
    g.add_edge("retrieve_candidates", "score_each")
    g.add_edge("score_each", "rank")
    g.add_edge("rank", "human_review")
    g.add_edge("human_review", "save_shortlist")
    g.add_edge("save_shortlist", END)
    return g.compile(checkpointer=checkpointer)


def sqlite_checkpointer(path: str) -> SqliteSaver:
    return SqliteSaver(sqlite3.connect(path, check_same_thread=False))
