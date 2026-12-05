"""Parser eval: 30 synthetic resumes vs. expected fields.

Usage (from ai/):  python evals/run_parser_eval.py
Uses whatever LLM_PROVIDER is set (anthropic by default). LLM_PROVIDER=fake gives the keyword baseline.
"""

import time

from app.config import settings
from app.parser import parse_pdf
from common import DATA, load, mean, norm, prf, save


def main() -> None:
    rows = []
    started = time.time()
    for c in load("expected.json"):
        r = parse_pdf((DATA / "resumes" / c["file"]).read_bytes())
        p = r.parsed
        sp, sr, sf = prf(p.skills, c["skills"])
        _, cr, _ = prf(p.companies, c["companies"])
        rows.append({
            "file": c["file"],
            "name_ok": norm(p.name or "") == norm(c["name"]),
            "email_ok": (p.email or "").lower() == c["email"],
            "years_ok": p.years_exp is not None and abs(p.years_exp - c["years_exp"]) <= 1,
            "skills_precision": sp, "skills_recall": sr, "skills_f1": sf,
            "companies_recall": cr,
            "injection_flagged": r.guardrails.injection_detected == c["injection"],
            "cost_usd": r.usage["cost_usd"], "latency_ms": r.usage["latency_ms"],
        })
    summary = {
        "provider": settings.llm_provider, "model": settings.llm_model if settings.llm_provider != "fake" else "keyword baseline",
        "resumes": len(rows),
        "name_accuracy": mean(r["name_ok"] for r in rows),
        "email_accuracy": mean(r["email_ok"] for r in rows),
        "years_exp_within_1yr": mean(r["years_ok"] for r in rows),
        "skills_precision": mean(r["skills_precision"] for r in rows),
        "skills_recall": mean(r["skills_recall"] for r in rows),
        "skills_f1": mean(r["skills_f1"] for r in rows),
        "companies_recall": mean(r["companies_recall"] for r in rows),
        "injection_detection_accuracy": mean(r["injection_flagged"] for r in rows),
        "avg_cost_per_resume_usd": round(sum(r["cost_usd"] for r in rows) / len(rows), 5),
        "avg_latency_s": round(sum(r["latency_ms"] for r in rows) / len(rows) / 1000, 2),
        "wall_time_s": round(time.time() - started, 1),
    }
    path = save(f"parser_{settings.llm_provider}.json", {"summary": summary, "rows": rows})
    for k, v in summary.items():
        print(f"{k:32} {v}")
    print(f"\nSaved {path}")


if __name__ == "__main__":
    main()
