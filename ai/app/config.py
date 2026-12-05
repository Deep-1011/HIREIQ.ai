"""Settings, read once from environment variables."""

import os
from dataclasses import dataclass, field


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


@dataclass(frozen=True)
class Settings:
    # "anthropic" for real runs; "fake" gives deterministic heuristic output for tests and offline demos.
    llm_provider: str = field(default_factory=lambda: _env("LLM_PROVIDER", "anthropic"))
    llm_model: str = field(default_factory=lambda: _env("LLM_MODEL", "claude-opus-5-5"))
    llm_effort: str = field(default_factory=lambda: _env("LLM_EFFORT", "low"))
    llm_timeout_s: float = field(default_factory=lambda: float(_env("LLM_TIMEOUT_S", "90")))
    # "fastembed" (local ONNX model, no API key) or "hash" (dependency-free, for tests/CI).
    embeddings: str = field(default_factory=lambda: _env("EMBEDDINGS", "fastembed"))
    embed_model: str = field(default_factory=lambda: _env("EMBED_MODEL", "BAAI/bge-small-en-v1.5"))
    qdrant_url: str = field(default_factory=lambda: _env("QDRANT_URL", ":memory:"))
    collection: str = field(default_factory=lambda: _env("QDRANT_COLLECTION", "resume_chunks"))
    api_url: str = field(default_factory=lambda: _env("API_URL", "http://localhost:4000"))
    service_key: str = field(default_factory=lambda: _env("SERVICE_KEY", "dev-service-key"))
    mcp_url: str = field(default_factory=lambda: _env("MCP_URL", "http://localhost:8001/mcp"))
    agent_db: str = field(default_factory=lambda: _env("AGENT_DB", "agent_checkpoints.sqlite"))


settings = Settings()
