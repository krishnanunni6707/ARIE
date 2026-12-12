import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any

import httpx


class ProviderRateLimiter:
    def __init__(
        self,
        interval: float,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.interval = interval
        self._clock = clock
        self._sleep = sleep
        self._last_request: float | None = None
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self._lock:
            now = self._clock()
            if self._last_request is not None:
                delay = self.interval - (now - self._last_request)
                if delay > 0:
                    await self._sleep(delay)
            self._last_request = self._clock()


RATE_LIMITERS = {
    "openalex": ProviderRateLimiter(0.1),
    "arxiv": ProviderRateLimiter(3.0),
    "semantic_scholar": ProviderRateLimiter(1.0),
}
BACKOFF_BASE_SECONDS = 0.25
MAX_ATTEMPTS = 3


async def _backoff(attempt: int) -> None:
    await asyncio.sleep(BACKOFF_BASE_SECONDS * (2**attempt))


async def request(
    provider: str,
    method: str,
    url: str,
    *,
    params: dict[str, str | int | bool] | None = None,
    headers: dict[str, str] | None = None,
    client: httpx.AsyncClient | None = None,
) -> httpx.Response:
    limiter = RATE_LIMITERS[provider]
    for attempt in range(MAX_ATTEMPTS):
        await limiter.acquire()
        owned_client = client is None
        request_client = client or httpx.AsyncClient(
            timeout=httpx.Timeout(10.0), follow_redirects=False
        )
        try:
            response = await request_client.request(
                method, url, params=params, headers=headers
            )
        finally:
            if owned_client:
                await request_client.aclose()

        if response.status_code == 429 or 500 <= response.status_code <= 599:
            if attempt < MAX_ATTEMPTS - 1:
                await _backoff(attempt)
                continue
        response.raise_for_status()
        return response
    raise RuntimeError("Provider request exhausted retries.")


async def request_json(
    provider: str,
    url: str,
    *,
    params: dict[str, str | int | bool] | None = None,
    headers: dict[str, str] | None = None,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    response = await request(
        provider, "GET", url, params=params, headers=headers, client=client
    )
    payload = response.json()
    if not isinstance(payload, dict):
        raise ValueError("Provider returned an unexpected response.")
    return payload
