"""HireIQ AI service: resume parsing, hybrid RAG search/ask, and the LangGraph screening agent.

Only the Node API (and the MCP server) call this service; every route except /health requires the
shared X-Service-Key header.
"""

import logging
from collections.abc import Iterator

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from . import llm
from .agent.runner import get_runner
from .config import settings
from .parser import parse_pdf
from .pdf import PdfError
from .rag.answer import answer, sse
from .rag.chunking import chunk_resume
from .rag.search import hybrid_search, search_candidates
from .rag.store import get_store
from .schemas import ParsedResume, ParseResult
from .tracing import flush, tracing_enabled
from .usage import Usage

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
app = FastAPI(title="HireIQ AI service", version="1.0.0")


def require_service_key(x_service_key: str = Header(default="")) -> None:
    if x_service_key != settings.service_key:
        raise HTTPException(status_code=401, detail="Invalid service key")


auth = [Depends(require_service_key)]


@app.get("/health")
def health() -> dict:
    return {
        "ok": True,
        "service": "ai",
        "llm_provider": settings.llm_provider,
        "model": settings.llm_model if settings.llm_provider != "fake" else "fake",
        "embeddings": settings.embeddings,
        "tracing": tracing_enabled(),
    }


@app.post("/parse-resume", response_model=ParseResult, dependencies=auth)
async def parse_resume(file: UploadFile = File(...), candidate_id: str | None = Form(default=None)) -> ParseResult:
    data = await file.read()
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(413, "File too large")
    try:
        from starlette.concurrency import run_in_threadpool

        return await run_in_threadpool(parse_pdf, data, candidate_id)
    except PdfError as e:
        raise HTTPException(422, str(e)) from e
    except llm.LLMError as e:
        raise HTTPException(502, str(e)) from e
    finally:
        flush()


class IndexRequest(BaseModel):
    candidate_id: str
    name: str
    job_ids: list[str]
    parsed: ParsedResume
    text: str


@app.post("/index-candidate", dependencies=auth)
def index_candidate(req: IndexRequest) -> dict:
    chunks = chunk_resume(req.candidate_id, req.name, req.job_ids, req.parsed, req.text)
    return {"chunks": get_store().upsert(chunks), "sections": sorted({c.section for c in chunks})}


@app.delete("/candidates/{candidate_id}", dependencies=auth)
def delete_candidate(candidate_id: str) -> dict:
    get_store().delete_candidate(candidate_id)
    return {"ok": True}


class SearchRequest(BaseModel):
    query: str
    job_id: str | None = None
    k: int = Field(default=8, ge=1, le=50)


@app.post("/search", dependencies=auth)
def search(req: SearchRequest) -> dict:
    return {"results": hybrid_search(req.query, req.job_id, k=req.k)}


@app.post("/search-candidates", dependencies=auth)
def search_cands(req: SearchRequest) -> dict:
    return {"results": search_candidates(req.query, req.job_id, limit=req.k)}


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    job_id: str


@app.post("/ask", dependencies=auth)
def ask(req: AskRequest) -> StreamingResponse:
    sources, stream = answer(req.question, req.job_id)

    def events() -> Iterator[str]:
        yield sse("sources", sources)
        try:
            for part in stream:
                if isinstance(part, Usage):
                    yield sse("usage", part.__dict__)
                else:
                    yield sse("token", part)
        except Exception as e:  # stream errors become an SSE event the UI can show
            logging.exception("ask failed")
            yield sse("error", {"message": f"Answer failed: {type(e).__name__}"})
        yield sse("done", {})
        flush()

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


class ScreenRequest(BaseModel):
    job_id: str


class ResumeRequest(BaseModel):
    decisions: dict[str, str]


@app.post("/agent/screenings", dependencies=auth)
def start_screening(req: ScreenRequest) -> dict:
    return get_runner().start(req.job_id)


@app.get("/agent/screenings/{thread_id}", dependencies=auth)
def screening_status(thread_id: str) -> dict:
    status = get_runner().status(thread_id)
    if status["status"] == "not_found":
        raise HTTPException(404, "Screening not found")
    return status


@app.post("/agent/screenings/{thread_id}/resume", dependencies=auth)
def resume_screening(thread_id: str, req: ResumeRequest) -> dict:
    bad = {v for v in req.decisions.values()} - {"approve", "reject"}
    if bad:
        raise HTTPException(400, f"Decisions must be approve or reject, got {bad}")
    try:
        return get_runner().resume(thread_id, req.decisions)
    except ValueError as e:
        raise HTTPException(409, str(e)) from e
