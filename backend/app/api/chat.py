from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.llm import LLMUnavailableError, get_reply

router = APIRouter()


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)


class ChatResponse(BaseModel):
    reply: str


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    try:
        reply = await get_reply(request.message)
    except LLMUnavailableError as error:
        raise HTTPException(
            status_code=503,
            detail=(
                "Ollama is unreachable. Start Ollama on the host and verify "
                "that it is listening on port 11434."
            ),
        ) from error

    return ChatResponse(reply=reply)
