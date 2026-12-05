.PHONY: up down demo logs test eval smoke

up:            ## Build and start everything (http://localhost:8080)
	docker compose up --build -d
	@echo "Open http://localhost:8080  ·  recruiter@hireiq.dev / recruiter1234"

down:
	docker compose down

demo:          ## Create 2 demo jobs and upload the 30 synthetic resumes
	docker compose exec api node scripts/demo.js

logs:
	docker compose logs -f api worker ai mcp

smoke:         ## End-to-end check against the running stack
	node scripts/smoke.mjs

test:          ## Unit tests (needs Node 22 and Python 3.12 locally)
	cd api && npm test
	cd ai && LLM_PROVIDER=fake EMBEDDINGS=hash pytest -q
	cd mcp && pytest -q

eval:          ## Parser, RAG and screening evals with Claude (uses your ANTHROPIC_API_KEY, ~$1)
	docker compose run --rm -e QDRANT_URL=:memory: ai python evals/run_parser_eval.py
	docker compose run --rm -e QDRANT_URL=:memory: ai python evals/run_rag_eval.py
	docker compose run --rm -e QDRANT_URL=:memory: ai python evals/run_agent_eval.py
