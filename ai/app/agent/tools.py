"""How the screening agent reaches HireIQ data: through the MCP server's tools.

`MCPTools` calls the FastMCP server over streamable HTTP. Tests inject an in-memory fake with the
same four methods.
"""

import asyncio
import json
from typing import Any, Protocol

from ..config import settings


class ScreeningTools(Protocol):
    def get_job(self, job_id: str) -> dict: ...
    def search_candidates(self, job_id: str, query: str, limit: int) -> list[dict]: ...
    def get_candidate_profile(self, candidate_id: str) -> dict: ...
    def save_shortlist(self, job_id: str, entries: list[dict]) -> dict: ...


class MCPTools:
    def __init__(self, url: str | None = None):
        self.url = url or settings.mcp_url

    def _call(self, name: str, args: dict[str, Any]) -> Any:
        from fastmcp import Client

        async def run() -> Any:
            async with Client(self.url) as client:
                result = await client.call_tool(name, args)
                if result.structured_content is not None:
                    data = result.structured_content
                    return data.get("result", data) if isinstance(data, dict) else data
                text = "".join(getattr(c, "text", "") for c in result.content)
                return json.loads(text) if text else None

        return asyncio.run(run())

    def get_job(self, job_id: str) -> dict:
        return self._call("get_job", {"job_id": job_id})

    def search_candidates(self, job_id: str, query: str, limit: int) -> list[dict]:
        return self._call("search_candidates", {"job_id": job_id, "query": query, "limit": limit})

    def get_candidate_profile(self, candidate_id: str) -> dict:
        return self._call("get_candidate_profile", {"candidate_id": candidate_id})

    def save_shortlist(self, job_id: str, entries: list[dict]) -> dict:
        return self._call("save_shortlist", {"job_id": job_id, "entries": entries})
