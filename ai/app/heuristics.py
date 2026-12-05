"""Deterministic, keyword-based fallbacks used when LLM_PROVIDER=fake (tests, CI, offline demo).

They are intentionally simple: the real work is done by Claude. Keeping them lets every pipeline
run end to end without an API key.
"""

import re

from .schemas import CandidateScore, Education, Experience, JobInfo, ParsedResume

KNOWN_SKILLS = [
    "Python", "Java", "JavaScript", "TypeScript", "Go", "Rust", "C++", "C#", "Ruby", "PHP", "Kotlin", "Swift",
    "Node.js", "Express", "React", "Vue", "Angular", "Next.js", "Django", "Flask", "FastAPI", "Spring Boot",
    "MongoDB", "PostgreSQL", "MySQL", "Redis", "Kafka", "RabbitMQ", "Elasticsearch", "GraphQL", "REST",
    "Docker", "Kubernetes", "AWS", "Azure", "GCP", "Terraform", "CI/CD", "Linux", "Git",
    "LangChain", "LangGraph", "LLM", "RAG", "PyTorch", "TensorFlow", "scikit-learn", "Pandas", "NLP",
    "Machine Learning", "Spark", "Airflow", "Snowflake", "Tableau", "Figma", "Microservices",
]


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9+#]", "", s.lower())


def find_skills(text: str) -> list[str]:
    found = []
    for skill in KNOWN_SKILLS:
        pattern = r"(?<![\w+#])" + re.escape(skill) + r"(?![\w+#])"
        if re.search(pattern, text, re.IGNORECASE):
            found.append(skill)
    return found


def parse_resume(text: str) -> ParsedResume:
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    email = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text)
    phone = re.search(r"\+?\d[\d\s-]{8,}\d", text)
    years = re.search(r"(\d+(?:\.\d+)?)\+?\s+years", text, re.IGNORECASE)
    companies = re.findall(r"(?:at|@)\s+([A-Z][\w&.]*(?:\s[A-Z][\w&.]*)*)", text)
    degrees = re.findall(r"((?:B\.?Tech|B\.?E|B\.?Sc|M\.?Tech|M\.?Sc|MBA|BCA|MCA|Ph\.?D)[^\n,]*)", text)
    return ParsedResume(
        name=lines[0] if lines else None,
        email=email.group(0) if email else None,
        phone=phone.group(0).strip() if phone else None,
        headline=lines[1] if len(lines) > 1 else None,
        skills=find_skills(text),
        years_exp=float(years.group(1)) if years else None,
        companies=list(dict.fromkeys(companies))[:6],
        experience=[Experience(company=c) for c in list(dict.fromkeys(companies))[:6]],
        education=[Education(degree=d.strip()) for d in degrees[:3]],
    )


def score(job: JobInfo, profile: dict) -> CandidateScore:
    have = {_norm(s) for s in profile.get("skills", [])}
    must = job.must_have_skills or []
    matched = [s for s in must if _norm(s) in have]
    missing = [s for s in must if _norm(s) not in have]
    skill_score = 70 * (len(matched) / len(must)) if must else 50
    years = profile.get("years_exp")
    if years is None:
        fit, exp_score = "unknown", 10
    elif years < job.experience_min:
        fit, exp_score = "below", max(0, 30 - 10 * (job.experience_min - years))
    elif job.experience_max and years > job.experience_max:
        fit, exp_score = "above", 20
    else:
        fit, exp_score = "within", 30
    total = int(round(min(100, skill_score + exp_score)))
    return CandidateScore(
        score=total,
        skills_matched=matched,
        skills_missing=missing,
        experience_fit=f"{fit} ({years if years is not None else '?'} yrs vs {job.experience_min}-{job.experience_max or '∞'})",
        explanation=f"Matches {len(matched)}/{len(must)} must-have skills; experience is {fit} the range.",
    )
