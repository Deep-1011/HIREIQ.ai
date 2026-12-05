from pydantic import BaseModel, Field, field_validator


class Education(BaseModel):
    degree: str = Field(description="Degree or qualification, e.g. 'B.Tech Computer Science'")
    institution: str | None = None
    year: int | None = Field(default=None, description="Graduation year")


class Experience(BaseModel):
    company: str
    title: str | None = None
    start: str | None = Field(default=None, description="Start date as written, e.g. 'Jan 2020'")
    end: str | None = Field(default=None, description="End date as written, or 'Present'")
    summary: str | None = Field(default=None, description="One or two sentences on what they did")


class Project(BaseModel):
    name: str
    summary: str | None = None
    tech: list[str] = Field(default_factory=list)


class ParsedResume(BaseModel):
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    headline: str | None = Field(default=None, description="Current role or one-line professional summary")
    skills: list[str] = Field(default_factory=list, description="Technical skills, tools, languages, frameworks")
    years_exp: float | None = Field(default=None, description="Total years of professional experience")
    education: list[Education] = Field(default_factory=list)
    companies: list[str] = Field(default_factory=list, description="Employers, most recent first")
    experience: list[Experience] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)

    @field_validator("skills")
    @classmethod
    def dedupe_skills(cls, v: list[str]) -> list[str]:
        seen, out = set(), []
        for s in (x.strip() for x in v):
            if s and s.lower() not in seen:
                seen.add(s.lower())
                out.append(s)
        return out

    @field_validator("years_exp")
    @classmethod
    def sane_years(cls, v: float | None) -> float | None:
        if v is not None and not 0 <= v <= 60:
            raise ValueError("years_exp must be between 0 and 60")
        return v


class GuardrailReport(BaseModel):
    injection_detected: bool = False
    matches: list[str] = Field(default_factory=list)


class ParseResult(BaseModel):
    parsed: ParsedResume
    text: str
    pages: int
    guardrails: GuardrailReport
    usage: dict


class JobInfo(BaseModel):
    id: str
    title: str
    description: str = ""
    must_have_skills: list[str] = Field(default_factory=list)
    experience_min: float = 0
    experience_max: float = 0


class CandidateScore(BaseModel):
    score: int = Field(ge=0, le=100, description="Overall fit for the job, 0-100")
    skills_matched: list[str] = Field(default_factory=list)
    skills_missing: list[str] = Field(default_factory=list)
    experience_fit: str = Field(description="'below', 'within' or 'above' the job's experience range, with a short note")
    explanation: str = Field(description="Two or three sentences a recruiter can read")
