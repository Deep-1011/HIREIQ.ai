"""Section-aware chunking of resumes.

Each resume yields:
- one `profile` chunk built from the structured parse (headline, years, skills, education),
- one chunk per resume section found in the raw text (experience, skills, projects, ...),
  split further if a section is long.
Every chunk carries candidate_id, candidate_name, job_ids and section as metadata.
"""

import re
from dataclasses import dataclass, field

from ..schemas import ParsedResume

SECTION_ALIASES = {
    "summary": ["summary", "profile", "about", "objective", "professional summary"],
    "experience": ["experience", "work experience", "employment", "professional experience", "work history"],
    "skills": ["skills", "technical skills", "core skills", "tech stack", "technologies"],
    "projects": ["projects", "personal projects", "key projects"],
    "education": ["education", "academics", "qualifications"],
    "certifications": ["certifications", "certificates", "courses"],
}
_HEADING_TO_SECTION = {alias: name for name, aliases in SECTION_ALIASES.items() for alias in aliases}
MAX_CHARS = 900
OVERLAP = 150


@dataclass
class Chunk:
    id: str
    candidate_id: str
    candidate_name: str
    job_ids: list[str]
    section: str
    text: str
    meta: dict = field(default_factory=dict)


def _heading(line: str) -> str | None:
    clean = re.sub(r"[^a-z ]", "", line.lower()).strip()
    if clean in _HEADING_TO_SECTION and len(line) < 40:
        return _HEADING_TO_SECTION[clean]
    return None


def split_sections(text: str) -> list[tuple[str, str]]:
    sections: list[tuple[str, list[str]]] = [("header", [])]
    for line in text.splitlines():
        name = _heading(line)
        if name:
            sections.append((name, []))
        elif line.strip():
            sections[-1][1].append(line.strip())
    return [(name, "\n".join(lines)) for name, lines in sections if lines]


def _windows(text: str) -> list[str]:
    if len(text) <= MAX_CHARS:
        return [text]
    out, start = [], 0
    while start < len(text):
        end = min(len(text), start + MAX_CHARS)
        cut = text.rfind("\n", start + MAX_CHARS // 2, end) if end < len(text) else end
        end = cut if cut > start else end
        out.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - OVERLAP, start + 1)
    return [w for w in out if w]


def profile_text(parsed: ParsedResume) -> str:
    parts = []
    if parsed.headline:
        parts.append(parsed.headline)
    if parsed.years_exp is not None:
        parts.append(f"Total experience: {parsed.years_exp:g} years")
    if parsed.skills:
        parts.append("Skills: " + ", ".join(parsed.skills))
    if parsed.companies:
        parts.append("Companies: " + ", ".join(parsed.companies))
    if parsed.education:
        parts.append("Education: " + "; ".join(e.degree for e in parsed.education))
    return "\n".join(parts)


def chunk_resume(candidate_id: str, name: str, job_ids: list[str], parsed: ParsedResume, text: str) -> list[Chunk]:
    chunks: list[Chunk] = []

    def add(section: str, body: str) -> None:
        for i, window in enumerate(_windows(body)):
            chunks.append(
                Chunk(
                    id=f"{candidate_id}:{section}:{len(chunks)}:{i}",
                    candidate_id=candidate_id,
                    candidate_name=name,
                    job_ids=job_ids,
                    section=section,
                    # Prefix with the candidate name so both BM25 and embeddings know whose chunk it is.
                    text=f"{name} — {section}\n{window}",
                )
            )

    profile = profile_text(parsed)
    if profile:
        add("profile", profile)
    for section, body in split_sections(text):
        if section == "header":
            continue  # contact details: no hiring signal, and keeps PII out of the index
        add(section, body)
    if len(chunks) <= 1:  # no headings detected: fall back to fixed windows over the whole text
        add("resume", text)
    return chunks
