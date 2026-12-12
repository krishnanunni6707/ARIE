import asyncio
import logging
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import delete

from app.config import get_settings
from app.db import get_session_factory
from app.models import Chunk, Document
from app.services.embeddings import build_chunks_and_embeddings, embed_sparse_texts
from app.services.vector_store import delete_vectors, upsert_document_vectors

logger = logging.getLogger(__name__)
_document_locks: dict[UUID, asyncio.Lock] = {}


def document_source_path(document_id: UUID) -> Path:
    return get_settings().upload_dir / str(document_id) / "source"


def document_lock(document_id: UUID) -> asyncio.Lock:
    return _document_locks.setdefault(document_id, asyncio.Lock())


async def _mark_failed(document_id: UUID, message: str) -> None:
    async with get_session_factory()() as session:
        await session.execute(delete(Chunk).where(Chunk.document_id == document_id))
        document = await session.get(Document, document_id)
        if document is not None:
            document.status = "failed"
            document.error = message[:2000]
        await session.commit()


async def ingest_document(document_id: UUID) -> bool:
    async with document_lock(document_id):
        vector_ids: list[UUID] = []
        try:
            async with get_session_factory()() as session:
                document = await session.get(Document, document_id)
                if document is None:
                    return False
                document.status = "processing"
                document.error = None
                filename = document.filename
                project_id = document.project_id
                await session.commit()

            chunks, embeddings, page_count = await asyncio.to_thread(
                build_chunks_and_embeddings,
                document_source_path(document_id),
                filename,
                get_settings().hf_home,
            )
            sparse_vectors = await asyncio.to_thread(
                embed_sparse_texts,
                [chunk.text for chunk in chunks],
                get_settings().hf_home,
            )
            vector_ids = [uuid4() for _ in chunks]
            await upsert_document_vectors(
                project_id,
                document_id,
                vector_ids,
                embeddings.tolist(),
                sparse_vectors,
            )

            async with get_session_factory()() as session:
                document = await session.get(Document, document_id)
                if document is None:
                    await delete_vectors(vector_ids)
                    return
                session.add_all(
                    [
                        Chunk(
                            id=chunk_id,
                            document_id=document_id,
                            project_id=project_id,
                            chunk_index=chunk.chunk_index,
                            section=chunk.section,
                            page_start=chunk.page_start,
                            page_end=chunk.page_end,
                            text=chunk.text,
                            token_count=chunk.token_count,
                        )
                        for chunk_id, chunk in zip(vector_ids, chunks)
                    ]
                )
                document.page_count = page_count
                document.status = "ready"
                document.error = None
                await session.commit()
            return True
        except Exception as error:
            logger.exception("Document ingestion failed for %s", document_id)
            failure_message = str(error).strip() or type(error).__name__
            if vector_ids:
                try:
                    await delete_vectors(vector_ids)
                except Exception as cleanup_error:
                    logger.exception(
                        "Could not remove partial vectors for %s", document_id
                    )
                    failure_message = (
                        f"{failure_message}; vector cleanup also failed: "
                        f"{cleanup_error}"
                    )
            try:
                await _mark_failed(document_id, failure_message)
            except Exception:
                logger.exception("Could not mark document %s as failed", document_id)
            return False
