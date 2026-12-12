from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    chat,
    discover,
    drafts,
    extraction,
    health,
    ingestion,
    papers,
    planning,
    retrieval,
)

app = FastAPI(title="ARIE API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type"],
)
app.include_router(health.router)
app.include_router(chat.router)
app.include_router(ingestion.router)
app.include_router(retrieval.router)
app.include_router(extraction.router)
app.include_router(discover.router)
app.include_router(papers.router)
app.include_router(drafts.router)
app.include_router(planning.router)
