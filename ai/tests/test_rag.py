import json

from fastapi.testclient import TestClient

from app.main import app
from app.parser import parse_pdf
from app.rag.chunking import chunk_resume, split_sections
from conftest import DATA

client = TestClient(app)
H = {"x-service-key": "test-key"}
EXPECTED = json.loads((DATA / "expected.json").read_text())


def index_all(job_id: str) -> None:
    for i, c in enumerate(EXPECTED):
        r = parse_pdf((DATA / "resumes" / c["file"]).read_bytes())
        res = client.post("/index-candidate", headers=H, json={
            "candidate_id": f"{job_id}-c{i}", "name": c["name"], "job_ids": [job_id],
            "parsed": r.parsed.model_dump(), "text": r.text,
        })
        assert res.status_code == 200


def test_sections_detected():
    text = (DATA / "resumes" / EXPECTED[0]["file"]).read_bytes()
    r = parse_pdf(text)
    names = [s for s, _ in split_sections(r.text)]
    assert {"summary", "experience", "skills", "projects", "education"} <= set(names)
    chunks = chunk_resume("x", "X", ["j"], r.parsed, r.text)
    assert all(c.job_ids == ["j"] and c.candidate_id == "x" for c in chunks)
    assert not any(EXPECTED[0]["email"] in c.text for c in chunks), "contact header must not be indexed"


def test_requires_service_key():
    assert client.post("/search", json={"query": "x"}).status_code == 401


def test_hybrid_search_filters_by_job_and_finds_skill():
    index_all("job-a")
    index_all("job-b")
    res = client.post("/search", headers=H, json={"query": "LangGraph", "job_id": "job-a", "k": 5}).json()["results"]
    assert res and all(r["candidate_id"].startswith("job-a") for r in res)
    top_names = {r["candidate_name"] for r in res}
    langgraph_people = {c["name"] for c in EXPECTED if "LangGraph" in c["skills"]}
    assert top_names & langgraph_people


def test_ask_streams_sources_tokens_and_citations():
    index_all("job-c")
    with client.stream("POST", "/ask", headers=H, json={"question": "Who knows Kafka?", "job_id": "job-c"}) as r:
        body = "".join(r.iter_text())
    assert "event: sources" in body and "event: token" in body and "event: done" in body
    assert "[1]" in body
