import httpx
from ollama import AsyncClient, Options

from app.config import get_settings


class LLMUnavailableError(Exception):
    pass


async def get_reply(message: str) -> str:
    settings = get_settings()
    client = AsyncClient(host=settings.ollama_host)
    try:
        response = await client.chat(
            model=settings.ollama_model,
            messages=[{"role": "user", "content": message}],
            think=False,
            options=Options(num_ctx=8192),
        )
    except (ConnectionError, httpx.TransportError) as error:
        raise LLMUnavailableError from error
    finally:
        await client.close()

    return response.message.content


async def get_answer_reply(prompt: str) -> str:
    settings = get_settings()
    client = AsyncClient(host=settings.ollama_host)
    try:
        response = await client.chat(
            model=settings.ollama_model,
            messages=[{"role": "user", "content": prompt}],
            think=False,
            options=Options(num_ctx=8192, temperature=0.1),
        )
    except (ConnectionError, httpx.TransportError) as error:
        raise LLMUnavailableError from error
    finally:
        await client.close()

    return response.message.content
