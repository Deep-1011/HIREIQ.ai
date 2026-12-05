"""Token, cost and latency accounting for every LLM call.

Each call is logged to stdout and posted (fire-and-forget) to the Node API, which stores it in Mongo
so the UI can show cost per resume and per question.
"""

import json
import logging
import threading
from dataclasses import asdict, dataclass

import httpx

from .config import settings

log = logging.getLogger("hireiq.llm")

# USD per million tokens (input, output). Update if Anthropic changes prices.
PRICES = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
    "fake": (0.0, 0.0),
}


@dataclass
class Usage:
    purpose: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0
    cost_usd: float = 0.0
    attempts: int = 1
    ok: bool = True
    candidate_id: str | None = None
    job_id: str | None = None

    def finalize(self) -> "Usage":
        pin, pout = PRICES.get(self.model, (0.0, 0.0))
        self.cost_usd = round(self.input_tokens * pin / 1e6 + self.output_tokens * pout / 1e6, 6)
        return self

    def add(self, other: "Usage") -> None:
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens
        self.latency_ms += other.latency_ms
        self.cost_usd = round(self.cost_usd + other.cost_usd, 6)


def record(usage: Usage) -> None:
    payload = asdict(usage)
    log.info("llm_call %s", json.dumps(payload))
    if settings.llm_provider == "fake" or not settings.api_url:
        return

    def _post() -> None:
        try:
            httpx.post(
                f"{settings.api_url}/internal/llm-calls",
                json=payload,
                headers={"x-service-key": settings.service_key},
                timeout=5,
            )
        except httpx.HTTPError:
            log.warning("could not report LLM usage to API")

    threading.Thread(target=_post, daemon=True).start()
