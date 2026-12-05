"""Runs screening graphs in background threads so HTTP calls return immediately."""

import threading
import uuid
from functools import lru_cache

from langgraph.types import Command

from ..config import settings
from .graph import build_graph, sqlite_checkpointer
from .tools import MCPTools, ScreeningTools


class ScreeningRunner:
    def __init__(self, tools: ScreeningTools, checkpointer):
        self.graph = build_graph(tools, checkpointer)
        self._threads: dict[str, threading.Thread] = {}
        self._errors: dict[str, str] = {}

    @staticmethod
    def _config(thread_id: str) -> dict:
        return {"configurable": {"thread_id": thread_id}}

    def _run(self, thread_id: str, payload) -> None:
        try:
            self.graph.invoke(payload, self._config(thread_id))
        except Exception as e:  # surfaced to the UI via status()
            self._errors[thread_id] = str(e)

    def _spawn(self, thread_id: str, payload) -> None:
        self._errors.pop(thread_id, None)
        t = threading.Thread(target=self._run, args=(thread_id, payload), daemon=True)
        self._threads[thread_id] = t
        t.start()

    def start(self, job_id: str, wait: bool = False) -> dict:
        thread_id = str(uuid.uuid4())
        self._spawn(thread_id, {"job_id": job_id})
        if wait:
            self._threads[thread_id].join()
        return self.status(thread_id)

    def resume(self, thread_id: str, decisions: dict[str, str], wait: bool = False) -> dict:
        current = self.status(thread_id)
        if current["status"] != "awaiting_review":
            raise ValueError(f"Screening is {current['status']}, not awaiting review")
        self._spawn(thread_id, Command(resume={"decisions": decisions}))
        if wait:
            self._threads[thread_id].join()
        return self.status(thread_id)

    def status(self, thread_id: str) -> dict:
        snapshot = self.graph.get_state(self._config(thread_id))
        values = snapshot.values or {}
        thread = self._threads.get(thread_id)
        if not values:
            status = "running" if thread and thread.is_alive() else "not_found"
        elif thread_id in self._errors:
            status = "failed"
        elif thread and thread.is_alive():
            status = "running"
        elif snapshot.next == ("human_review",) or any(t.interrupts for t in snapshot.tasks):
            status = "awaiting_review"
        elif not snapshot.next:
            status = "completed"
        else:
            status = "interrupted"  # e.g. process restarted mid-run; start a new screening
        return {
            "thread_id": thread_id,
            "status": status,
            "error": self._errors.get(thread_id),
            "job_id": values.get("job_id"),
            "step": snapshot.next[0] if snapshot.next else None,
            "candidates_considered": len(values.get("candidates", [])),
            "ranked": values.get("ranked", []),
            "decisions": values.get("decisions"),
            "saved": values.get("saved"),
        }


@lru_cache
def get_runner() -> ScreeningRunner:
    return ScreeningRunner(MCPTools(), sqlite_checkpointer(settings.agent_db))
