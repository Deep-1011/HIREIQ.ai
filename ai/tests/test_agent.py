import json

from langgraph.checkpoint.memory import InMemorySaver

from app.agent.graph import build_graph
from app.agent.runner import ScreeningRunner
from app.parser import parse_pdf
from conftest import DATA

EXPECTED = json.loads((DATA / "expected.json").read_text())
TRUTH = json.loads((DATA / "screening_truth.json").read_text())


class FakeTools:
    def __init__(self):
        self.saved = None
        self.profiles = {}
        for i, c in enumerate(EXPECTED[:12]):
            r = parse_pdf((DATA / "resumes" / c["file"]).read_bytes())
            self.profiles[f"c{i}"] = {"id": f"c{i}", "name": c["name"], "status": "parsed", "parsed": r.parsed.model_dump()}

    def get_job(self, job_id):
        return {"id": job_id, **TRUTH["job"]}

    def search_candidates(self, job_id, query, limit):
        return [{"candidate_id": k} for k in list(self.profiles)[:limit]]

    def get_candidate_profile(self, candidate_id):
        return self.profiles[candidate_id]

    def save_shortlist(self, job_id, entries):
        self.saved = entries
        return {"saved": len(entries)}


def test_graph_pauses_for_review_then_saves():
    tools = FakeTools()
    runner = ScreeningRunner(tools, InMemorySaver())
    state = runner.start("job-1", wait=True)
    assert state["status"] == "awaiting_review"
    ranked = state["ranked"]
    assert len(ranked) == 12
    assert [r["score"] for r in ranked] == sorted((r["score"] for r in ranked), reverse=True)
    assert tools.saved is None, "nothing is saved before the recruiter approves"
    assert "name" in ranked[0] and ranked[0]["explanation"]

    top = ranked[0]["candidate_id"]
    done = runner.resume(state["thread_id"], {top: "approve"}, wait=True)
    assert done["status"] == "completed"
    assert {e["candidate_id"]: e["decision"] for e in tools.saved}[top] == "approve"
    assert sum(e["decision"] == "approve" for e in tools.saved) == 1


def test_resume_requires_pending_review():
    runner = ScreeningRunner(FakeTools(), InMemorySaver())
    state = runner.start("job-2", wait=True)
    runner.resume(state["thread_id"], {}, wait=True)
    try:
        runner.resume(state["thread_id"], {})
    except ValueError as e:
        assert "completed" in str(e)
    else:
        raise AssertionError("expected ValueError")


def test_graph_shape():
    g = build_graph(FakeTools(), InMemorySaver())
    nodes = set(g.get_graph().nodes)
    assert {"load_job", "retrieve_candidates", "score_each", "rank", "human_review", "save_shortlist"} <= nodes
