import asyncio

import asyncpg
import httpx
from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.config import get_settings

router = APIRouter()


async def check_database() -> str:
    settings = get_settings()
    try:
        connection = await asyncpg.connect(
            host=settings.postgres_host,
            port=settings.postgres_port,
            database=settings.postgres_db,
            user=settings.postgres_user,
            password=settings.postgres_password.get_secret_value(),
            timeout=2,
        )
        try:
            await connection.fetchval("SELECT 1")
        finally:
            await connection.close()
    except (asyncpg.PostgresError, OSError, asyncio.TimeoutError):
        return "error"
    return "ok"


async def check_http_service(url: str) -> str:
    try:
        async with httpx.AsyncClient(timeout=2) as client:
            response = await client.get(url)
            response.raise_for_status()
    except httpx.HTTPError:
        return "error"
    return "ok"


@router.get("/health")
async def health() -> JSONResponse:
    settings = get_settings()
    db_status, qdrant_status, ollama_status = await asyncio.gather(
        check_database(),
        check_http_service(f"{settings.qdrant_url.rstrip('/')}/healthz"),
        check_http_service(f"{settings.ollama_host.rstrip('/')}/api/tags"),
    )
    services = {
        "db": db_status,
        "qdrant": qdrant_status,
        "ollama": ollama_status,
    }
    all_healthy = all(status == "ok" for status in services.values())
    return JSONResponse(
        status_code=200 if all_healthy else 503,
        content={
            "status": "ok" if all_healthy else "error",
            "services": services,
        },
    )
