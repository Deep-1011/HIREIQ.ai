from . import guardrails, heuristics, llm
from .pdf import extract_text
from .schemas import ParsedResume, ParseResult
from .tracing import observe

SYSTEM = f"""You extract structured data from resumes for a hiring tool.
{guardrails.UNTRUSTED_NOTE}
Rules:
- Only use information present in the resume. Use null or empty lists when something is missing.
- skills: concrete technical skills, tools, languages and frameworks; use canonical names (e.g. "Node.js", "PostgreSQL").
- years_exp: total professional experience in years, computed from the work history if not stated.
- companies: employer names, most recent first.
- Do not infer gender, age, nationality or other protected attributes."""


@observe(name="parse_resume")
def parse_pdf(data: bytes, candidate_id: str | None = None) -> ParseResult:
    text, pages = extract_text(data)
    report = guardrails.scan(text)
    parsed, usage = llm.structured(
        ParsedResume,
        SYSTEM,
        f"Extract the candidate profile from this resume.\n\n{guardrails.wrap(text)}",
        purpose="parse_resume",
        fake=lambda: heuristics.parse_resume(guardrails.sanitize(text)),
        candidate_id=candidate_id,
    )
    return ParseResult(parsed=parsed, text=text, pages=pages, guardrails=report, usage=usage.__dict__)
