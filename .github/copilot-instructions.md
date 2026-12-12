# ARIE Copilot Instructions

## Stack and environment

- Backend: Python 3.12, FastAPI, Pydantic Settings, asyncpg, and the Ollama
  Python client.
- Data services: PostgreSQL 17 and Qdrant in Docker Compose.
- Model runtime: Ollama on the Windows host, using `qwen3.5:2b`.
- Frontend: Next.js, TypeScript, React, and Tailwind CSS, run natively with npm.
- Development hardware: RTX 3050 with 4 GB VRAM and 16 GB system RAM. Keep the
  local model and context configuration within these limits.

## Folder structure

- `backend/app/main.py`: FastAPI app and middleware.
- `backend/app/config.py`: environment-backed settings.
- `backend/app/api/`: HTTP endpoints.
- `backend/app/services/`: service integrations such as Ollama.
- `backend/tests/`: backend API tests.
- `frontend/app/`: Next.js page, layout, and styles.
- `docker-compose.yml`: local backend and data-service orchestration.

## Coding rules

- Add type hints to functions and data structures.
- Use async endpoints and async I/O for backend service calls.
- Keep modules small and focused; route all model inference through
  `backend/app/services/llm.py`.
- Read configuration from environment variables; never commit secrets.
- Pin runtime and development dependency versions.
- Add focused tests for new behavior and run relevant checks before finishing.
