# HireIQ

AI hiring assistant: recruiters post jobs, upload resumes, and (coming weeks) get LLM-parsed profiles,
RAG search over the candidate pool with citations, and a LangGraph screening agent with human approval.

## Architecture

```
web (Vue 3 + Vite)  →  api (Node/Express + MongoDB, JWT)  →  ai (Python FastAPI: parsing, RAG, agent)
                                                          →  mcp (FastMCP tools for the agent)
```

| Folder | What it is | Status |
| --- | --- | --- |
| `web/` | Vue 3 SPA: login, jobs list, create/edit job, resume upload | Week 1 ✅ |
| `api/` | Express API: JWT auth (recruiter/admin), Job CRUD, PDF upload (Multer), Mongo models | Week 1 ✅ |
| `ai/` | FastAPI service, `/parse-resume` contract stubbed | Week 2 |
| `mcp/` | FastMCP server for the screening agent | Week 4 |

## Run it locally

Needs Node 22+ and MongoDB (Docker is easiest).

```bash
docker compose up -d mongo          # or point MONGO_URI at your own Mongo / Atlas

cd api
cp .env.example .env
npm install
npm run seed                        # admin@hireiq.dev / admin1234, recruiter@hireiq.dev / recruiter1234
npm run dev                         # http://localhost:4000

cd ../web
npm install
npm run dev                         # http://localhost:5173
```

Log in, create a job, open it and drop in some PDF resumes.

Optional AI service: `cd ai && pip install -r requirements.txt && uvicorn app.main:app --reload`.

## API (week 1)

| Method | Path | Notes |
| --- | --- | --- |
| POST | `/api/auth/register` | Creates a recruiter |
| POST | `/api/auth/login` | Returns `{ token, user }` |
| GET | `/api/auth/me` | Current user |
| GET/POST | `/api/jobs` | List (with candidate counts) / create |
| GET/PUT/DELETE | `/api/jobs/:id` | Recruiters only see their own jobs; admins see all |
| POST | `/api/jobs/:id/resumes` | `multipart/form-data`, field `resumes`, up to 20 PDFs, 5 MB each |
| GET | `/api/jobs/:id/candidates` | Candidates applied to the job |
| GET | `/api/candidates/:id/resume` | Streams the PDF |

Uploads are checked for the `%PDF-` signature, not just the file extension, and stored under `api/uploads/`
with random names.

## Tests

```bash
cd api && npm test   # spins up an in-memory MongoDB; covers login → create job → upload 5 resumes
```

## Roadmap

1. ✅ Base, auth, Job CRUD, resume upload
2. Queued LLM resume parsing (BullMQ + FastAPI + Pydantic), live status in the UI
3. Hybrid RAG search with citations + RAGAS evals
4. LangGraph screening agent with human review + MCP tools
5. Langfuse tracing, guardrails, Docker, CI, deploy
