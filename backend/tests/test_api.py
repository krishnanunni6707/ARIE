import os
from unittest.mock import AsyncMock

os.environ.setdefault("POSTGRES_PASSWORD", "test-password")

from fastapi.testclient import TestClient

from app.api import chat, health
from app.main import app
from app.services import llm

client = TestClient(app)


async def healthy_database() -> str:
    return "ok"


async def healthy_http_service(url: str) -> str:
    return "ok"


def test_health_reports_each_service(monkeypatch) -> None:
    monkeypatch.setattr(health, "check_database", healthy_database)
    monkeypatch.setattr(health, "check_http_service", healthy_http_service)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "services": {"db": "ok", "qdrant": "ok", "ollama": "ok"},
    }


def test_health_returns_503_when_a_service_is_unavailable(monkeypatch) -> None:
    monkeypatch.setattr(health, "check_database", healthy_database)
    monkeypatch.setattr(
        health,
        "check_http_service",
        AsyncMock(side_effect=["error", "ok"]),
    )

    response = client.get("/health")

    assert response.status_code == 503
    assert response.json()["services"]["qdrant"] == "error"


def test_chat_uses_llm_service(monkeypatch) -> None:
    get_reply = AsyncMock(return_value="Hello from ARIE")
    monkeypatch.setattr(chat, "get_reply", get_reply)

    response = client.post("/chat", json={"message": "Hello"})

    assert response.status_code == 200
    assert response.json() == {"reply": "Hello from ARIE"}
    get_reply.assert_awaited_once_with("Hello")


def test_chat_reports_unreachable_ollama(monkeypatch) -> None:
    monkeypatch.setattr(
        chat,
        "get_reply",
        AsyncMock(side_effect=llm.LLMUnavailableError()),
    )

    response = client.post("/chat", json={"message": "Hello"})

    assert response.status_code == 503
    assert "Ollama is unreachable" in response.json()["detail"]
