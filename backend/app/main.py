from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import chat, health, ingestion, retrieval

app = FastAPI(title="ARIE API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type"],
)
app.include_router(health.router)
app.include_router(chat.router)
app.include_router(ingestion.router)
app.include_router(retrieval.router)
