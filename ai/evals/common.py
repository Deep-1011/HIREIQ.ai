import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DATA = Path(__file__).parent / "data"
RESULTS = Path(__file__).parent / "results"


def load(name: str):
    return json.loads((DATA / name).read_text())


def save(name: str, payload: dict) -> Path:
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / name
    path.write_text(json.dumps(payload, indent=2))
    return path


def norm(s: str) -> str:
    return "".join(ch for ch in s.lower() if ch.isalnum() or ch in "+#")


def prf(pred: list[str], gold: list[str]) -> tuple[float, float, float]:
    p, g = {norm(x) for x in pred}, {norm(x) for x in gold}
    tp = len(p & g)
    precision = tp / len(p) if p else 0.0
    recall = tp / len(g) if g else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return precision, recall, f1


def mean(xs) -> float:
    xs = list(xs)
    return round(sum(xs) / len(xs), 3) if xs else 0.0
