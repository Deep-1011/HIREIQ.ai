import asyncio

from fastmcp import Client

import server


def fake_api(method, path, **kw):
    if path == "/jobs/j1":
        return {"id": "j1", "title": "Node dev", "mustHaveSkills": ["Node.js"]}
    if path == "/jobs/j1/candidates":
        return [{"id": "a", "name": "A", "status": "parsed"}, {"id": "b", "name": "B", "status": "parsed"},
                {"id": "c", "name": "C", "status": "uploaded"}]
    if path == "/jobs/j1/shortlist":
        return {"saved": len(kw["json"]["entries"])}
    raise AssertionError(path)


def fake_ai(path, body):
    return {"results": [{"candidate_id": "b", "score": 0.9, "evidence": []}]}


def call(name, args):
    async def run():
        async with Client(server.mcp) as c:
            tools = {t.name for t in await c.list_tools()}
            assert tools == {"get_job", "search_candidates", "get_candidate_profile", "save_shortlist"}
            res = await c.call_tool(name, args)
            data = res.structured_content
            return data.get("result", data) if isinstance(data, dict) and "result" in data else data
    return asyncio.run(run())


def test_tools(monkeypatch):
    monkeypatch.setattr(server, "_api", fake_api)
    monkeypatch.setattr(server, "_ai", fake_ai)
    assert call("get_job", {"job_id": "j1"})["title"] == "Node dev"
    found = call("search_candidates", {"job_id": "j1", "query": "Node.js"})
    assert [c["candidate_id"] for c in found] == ["b", "a"]  # relevant first, unparsed excluded
    saved = call("save_shortlist", {"job_id": "j1", "entries": [{"candidate_id": "b", "decision": "approve", "score": 90}]})
    assert saved == {"saved": 1}
