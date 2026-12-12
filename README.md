# ARIE

ARIE is a local research assistant foundation. It includes service health
checks, an Ollama-backed chat endpoint, project-based document ingestion, and
project-scoped hybrid retrieval with cited answers. Agents and query rewriting
are not included.

## Requirements

- Docker Desktop with Docker Compose
- Python 3.12 in the backend image
- Node.js 20.9 or newer and npm
- Ollama running natively on Windows with `qwen3.5:2b` available

## Run locally

From the repository root in PowerShell:

```powershell
Copy-Item .env.example .env
Set-Content frontend/.env.local "NEXT_PUBLIC_API_URL=http://localhost:8000"
ollama pull qwen3.5:2b
docker compose up --build
```

Replace the example PostgreSQL password in `.env` before using this beyond
local development. Backend startup applies the Alembic migrations. The first
document ingestion downloads and caches the CPU embedding model. In a second
terminal:

```powershell
Set-Location frontend
npm install
npm run dev
```

Open [http://localhost:3000](http://localhost:3000) to create/select a project,
upload and inspect documents, ask cited questions, and view service health.
The API is at
[http://localhost:8000](http://localhost:8000), with health status at
[http://localhost:8000/health](http://localhost:8000/health). Uploads and the
Hugging Face model cache persist in Docker volumes. Backend and data-service
ports are published only on the local machine.

## Tests and checks

Run the API tests in the backend container:

```powershell
docker compose exec backend pytest
```

The database schema is managed with Alembic. To apply migrations manually:

```powershell
docker compose exec backend alembic -c alembic.ini upgrade head
```

After upgrading to named dense and BM25 vectors, rebuild Qdrant from the
PostgreSQL chunks:

```powershell
docker compose exec backend python -m scripts.reindex
```

Reindexing recreates `arie_chunks`; run it with ingestion paused.

Check the frontend TypeScript types:

```powershell
Set-Location frontend
npm run typecheck
```

## Retrieval evaluation

Add reviewed exact-quote evidence and `answerable` labels to
`eval/questions.csv`. Evidence annotations are drafts until
`evidence_review` is changed from `needs_review`. Start the Compose services,
then run all retrieval modes against a project:

```powershell
docker compose exec -T backend python /eval/run_eval.py --project-id <project-uuid> --modes dense,hybrid,hybrid_rerank
```

Add `--no-llm` for a retrieval-only run. Each run writes `details.csv`,
`summary.md`, and `config.json` under `eval/results/<timestamp>/`. After filling
the `manual_correct` column, summarize reviewed accuracy with:

```powershell
docker compose exec -T backend python /eval/summarize_manual.py /eval/results/<timestamp>/details.csv
```

## Configuration

`docker-compose.yml` reads the PostgreSQL settings from `.env`.
`frontend/.env.local` sets `NEXT_PUBLIC_API_URL` for the native Next.js app.
The backend reads its service configuration from environment variables.
`RERANK_SCORE_THRESHOLD` sets the minimum cross-encoder score accepted for an
answer; the default is `0.0`.
