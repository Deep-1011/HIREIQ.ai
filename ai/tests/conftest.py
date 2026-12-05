import os
import sys
from pathlib import Path

os.environ.setdefault("LLM_PROVIDER", "fake")
os.environ.setdefault("EMBEDDINGS", "hash")
os.environ.setdefault("QDRANT_URL", ":memory:")
os.environ.setdefault("SERVICE_KEY", "test-key")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

DATA = Path(__file__).resolve().parents[1] / "evals" / "data"
