"""HireIQ AI service.

Week 1: health check plus the request/response contract for resume parsing.
Week 2 replaces the stub with PDF text extraction + LLM structured output.
"""

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="HireIQ AI service", version="0.1.0")


class ParseResumeRequest(BaseModel):
    candidate_id: str
    file_path: str


class ParsedResume(BaseModel):
    name: str | None = None
    skills: list[str] = Field(default_factory=list)
    years_exp: float | None = None
    education: list[str] = Field(default_factory=list)
    companies: list[str] = Field(default_factory=list)


@app.get("/health")
def health() -> dict:
    return {"ok": True, "service": "ai"}


@app.post("/parse-resume", response_model=ParsedResume)
def parse_resume(req: ParseResumeRequest) -> ParsedResume:
    raise HTTPException(status_code=501, detail="Resume parsing arrives in week 2")
