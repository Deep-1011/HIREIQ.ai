# HireIQ — AI hiring assistant

Recruiters drown in resumes. HireIQ turns a pile of PDFs into a searchable, ranked candidate pool:

1. **Upload resumes** → a background queue parses each one with Claude into a validated profile.
2. **Ask questions** like *"Who has Kafka and 3+ years of Node.js?"* → hybrid RAG answers with citations.
3. **Screen with an agent** → a LangGraph agent scores every candidate, **pauses for your approval**, then saves the shortlist through MCP tools.

Everything runs locally with one command. The only key you need is an Anthropic API key.

## Architecture

```mermaid
flowchart LR
  subgraph Browser
    W[Vue 3 SPA]
  end
  W -->|/api JWT| A[Node/Express API]
  A --> M[(MongoDB)]
  A -->|enqueue| R[(Redis / BullMQ)]
  R --> K[Node worker]
  K -->|/parse-resume /index-candidate| AI[Python FastAPI AI service]
  A -->|/ask SSE, /agent| AI
  AI -->|Claude| C[Anthropic API]
  AI --> Q[(Qdrant vectors)]
  AI -->|LangGraph agent tools| MCP[FastMCP server]
  MCP -->|/internal| A
  MCP -->|/search-candidates| AI
  AI -. traces .-> L[Langfuse optional]
```

| Service | Folder | What it does |
| --- | --- | --- |
| web | `web/` | Vue 3 + Vite. Login, jobs, upload with live parse status, RAG chat with clickable citations, screening review, LLM usage dashboard |
| api | `api/` | Express + Mongoose. JWT auth (recruiter/admin), Job CRUD, Multer PDF upload, BullMQ queue, rate limits, proxies AI features, internal routes for MCP |
| worker | `api/src/worker.js` | BullMQ worker: parse → store → index, 3 attempts with exponential backoff |
| ai | `ai/` | FastAPI. Claude structured parsing, guardrails, section chunking, hybrid search, cited `/ask` (SSE), LangGraph screening agent |
| mcp | `mcp/` | FastMCP server: `get_job`, `search_candidates`, `get_candidate_profile`, `save_shortlist` |
| infra | `docker-compose.yml` | MongoDB, Redis, Qdrant + all services |

## Run it (5 minutes)

You need Docker Desktop and an Anthropic API key from [console.anthropic.com](https://console.anthropic.com/).

```bash
git clone https://github.com/Deep-1011/HIREIQ.ai.git
cd HIREIQ.ai
cp .env.example .env          # paste your key into ANTHROPIC_API_KEY
docker compose up --build -d  # first build takes a few minutes
docker compose exec api node scripts/demo.js   # optional: 2 demo jobs + 30 resumes
```

Open **http://localhost:8080** and log in as `recruiter@hireiq.dev` / `recruiter1234` (admin: `admin@hireiq.dev` / `admin1234`).

No key yet? Set `LLM_PROVIDER=fake` in `.env` to run the whole app offline with keyword heuristics instead of Claude.

**Demo path:** open *Senior Node.js Backend Engineer* → watch the 30 resumes go `uploaded → parsing → parsed` → *Ask (RAG)*: "Who has Kafka and 3+ years of Node.js?" → click a citation → *Screen with AI* → approve the top candidates → *Save shortlist* → *LLM usage* shows cost per resume.

Useful commands (`Makefile`): `make up`, `make demo`, `make logs`, `make smoke` (end-to-end check), `make eval`, `make down`.

<details>
<summary>Run without Docker (for development)</summary>

Needs Node 22, Python 3.12, and MongoDB, Redis and Qdrant running (`docker compose up -d mongo redis qdrant`).

```bash
# AI service
cd ai && python -m venv .venv && source .venv/bin/activate && pip install -r requirements-dev.txt
export ANTHROPIC_API_KEY=... QDRANT_URL=http://localhost:6333
uvicorn app.main:app --reload --port 8000

# MCP server
cd mcp && pip install -r requirements.txt && python server.py         # http://localhost:8001/mcp

# API + worker
cd api && cp .env.example .env && npm install && npm run seed
npm run dev            # terminal 1
npm run worker         # terminal 2

# Web
cd web && npm install && npm run dev                                    # http://localhost:5173
```
</details>

## What's inside, week by week

**Week 1 — base.** JWT auth with recruiter/admin roles, Mongo models (User, Job, Candidate, Application), Job CRUD scoped per recruiter, PDF upload with Multer (signature-checked, random file names).

**Week 2 — queued AI parsing.** Upload enqueues a BullMQ job per resume. The worker sends the PDF to the AI service, which extracts text with `pypdf`, calls Claude with **structured outputs** bound to a Pydantic model (`ParsedResume`: name, skills, years_exp, education, companies, experience, projects), validates it with extra rules, and re-asks with the validation error on failure. Status `uploaded → parsing → parsed / failed` updates live in the UI. Every LLM call logs **tokens, cost and latency** to Mongo (`/usage` page).

**Week 3 — hybrid RAG.** Resumes are chunked **by section** (profile, summary, experience, skills, projects, education) with `candidate_id`, `job_ids` and `section` metadata. Retrieval fuses **BM25** and **dense vectors** (local `bge-small-en-v1.5` via fastembed, stored in Qdrant) with Reciprocal Rank Fusion, always filtered to one job. `/ask` streams Claude's answer over SSE with numbered citations you can click to see the source chunk.

**Week 4 — agent + MCP.** A LangGraph graph `load_job → retrieve_candidates → score_each → rank → human_review → save_shortlist`. All data access goes through the **FastMCP** server's tools. `human_review` is a LangGraph `interrupt`; state is **checkpointed to SQLite**, so a run waiting for approval survives restarts and resumes when the recruiter clicks *Save shortlist*. Each candidate gets a 0–100 score with skills matched, skills missing, experience fit and an explanation.

**Week 5 — production polish.**
- Guardrails: prompt-injection detection and stripping in resumes (two demo resumes contain an injection attempt and are flagged in the UI); resume text is always wrapped as untrusted data; the scorer **never sees name, email, phone, gender, age, DOB, nationality or other protected attributes**.
- Reliability: API rate limits (auth and AI routes), LLM timeouts with retries, queue retries with backoff, clean 503s when the AI service is down.
- Optional Langfuse tracing (set `LANGFUSE_*` in `.env`).
- Dockerfiles for every service, one `docker compose up`, `.env.example`.
- CI on every push: API tests (Jest + in-memory Mongo), Python tests + ruff, web build, and an **end-to-end job that builds all images and runs the full flow**.

## Tech choices and why

| Choice | Why |
| --- | --- |
| Claude structured outputs + Pydantic | Schema-constrained JSON, then our own validators (e.g. 0–60 years) with a retry that feeds the error back. No regex parsing of model output. |
| BullMQ worker | Parsing takes seconds per resume; a queue keeps uploads instant, retries failures and caps concurrency (cost control). |
| Hybrid BM25 + vectors with RRF | Skills are exact tokens ("Kafka", "C#") where BM25 shines; vectors catch paraphrases ("event streaming"). RRF needs no score calibration. |
| Section chunking with metadata | Citations point to "experience" or "skills" of a named candidate, and the job filter keeps pools separate. Contact headers are never indexed. |
| Local embeddings (fastembed) | No second API key, no per-query embedding cost, works offline. |
| LangGraph with `interrupt` + SQLite checkpointer | Human-in-the-loop is a first-class graph step, and long screenings survive restarts. |
| MCP for agent tools | The same tools work in the agent, Claude Desktop or MCP Inspector, and the agent never touches the database directly. |
| `LLM_PROVIDER=fake` | Deterministic heuristics so tests, CI and offline demos need no key. |

## Evals

Synthetic, fictional data lives in `ai/evals/data/`: 30 resume PDFs with expected fields, 20 RAG questions with the candidates that should be found, and a rubric ranking of 10 candidates for the Node.js job. Regenerate with `python ai/evals/generate_resumes.py`.

```bash
make eval        # runs all three with Claude (about $1 with claude-opus-5-5)
```

| Eval | Metrics |
| --- | --- |
| `run_parser_eval.py` | name / email accuracy, years within ±1, skills precision / recall / F1, companies recall, injection detection, **avg cost per resume**, latency |
| `run_rag_eval.py` | candidate recall@8, precision@8, MRR; with Claude as judge (RAGAS-style): **faithfulness**, **context precision**, answer recall, citation rate |
| `run_agent_eval.py` | Spearman correlation, top-3 overlap and NDCG@5 of the agent's ranking vs. the rubric ranking |

Results are written to `ai/evals/results/*.json`. Paste your numbers here after running:

| Metric | Result |
| --- | --- |
| Skills F1 (parser) | _run `make eval`_ |
| Cost per resume | _run `make eval`_ |
| RAG faithfulness / context precision | _run `make eval`_ |
| Agent vs rubric Spearman | _run `make eval`_ |

The synthetic resumes are templated, so a keyword baseline (`LLM_PROVIDER=fake`) also scores well on them; real-world resumes are where the LLM parser earns its keep. Add your own anonymised resumes to the eval set for a harder benchmark.

## Use the MCP server from Claude Desktop

```json
{
  "mcpServers": {
    "hireiq": {
      "command": "python",
      "args": ["/path/to/HIREIQ.ai/mcp/server.py", "--stdio"],
      "env": { "API_URL": "http://localhost:4000", "AI_URL": "http://localhost:8000", "SERVICE_KEY": "dev-service-key" }
    }
  }
}
```

Or point any MCP client at `http://localhost:8001/mcp`.

## Tests

```bash
make test        # api (Jest + in-memory Mongo), ai (pytest, fake LLM), mcp (pytest)
make smoke       # against a running stack: login → upload 5 → parse → ask → screen → approve → shortlist
```

## API reference

| Method | Path | Notes |
| --- | --- | --- |
| POST | `/api/auth/register`, `/api/auth/login` | Returns `{ token, user }` |
| GET/POST | `/api/jobs` | List with candidate counts / create |
| GET/PUT/DELETE | `/api/jobs/:id` | Recruiters see their own jobs; admins see all |
| POST | `/api/jobs/:id/resumes` | `multipart/form-data` field `resumes`, up to 20 PDFs |
| GET | `/api/jobs/:id/candidates` | With parse status, parsed profile, stage, score |
| POST | `/api/jobs/:id/ask` | `{ question }` → SSE: `sources`, `token`…, `usage`, `done` |
| POST | `/api/jobs/:id/screenings` | Start the agent → `{ thread_id, status }` |
| GET | `/api/jobs/:id/screenings/:threadId` | `running` / `awaiting_review` (with ranking) / `completed` |
| POST | `/api/jobs/:id/screenings/:threadId/review` | `{ decisions: { candidateId: "approve" \| "reject" } }` |
| GET | `/api/jobs/:id/shortlist` | Saved scores, ranks, stages and reasoning |
| POST | `/api/candidates/:id/reparse` | Re-queue a resume |
| GET | `/api/stats/llm` | Tokens, cost, latency per purpose; cost per resume |

## Limitations and next steps

- BM25 is computed per query over a job's chunks (fine for hundreds of resumes per job). At scale, move to Qdrant sparse vectors and server-side fusion.
- The agent runner keeps run threads in one AI-service process; for multiple replicas, move runs onto a queue and use a Postgres checkpointer.
- Uploads are stored on a local volume; swap `api/src/uploads.js` for Azure Blob / S3 in the cloud.
- Scanned (image-only) PDFs are rejected; adding OCR would cover them.
