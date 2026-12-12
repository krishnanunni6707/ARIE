import asyncio
from collections.abc import Sequence

from qdrant_client import models
from sqlalchemy import func, select

from app.config import get_settings
from app.db import get_session_factory
from app.models import Chunk
from app.services.embeddings import embed_dense_texts, embed_sparse_texts
from app.services.vector_store import (
    COLLECTION_NAME,
    DENSE_VECTOR_NAME,
    SPARSE_VECTOR_NAME,
    recreate_collection,
)

BATCH_SIZE = 128


async def _reindex_batch(chunks: Sequence[Chunk], client) -> None:
    if not chunks:
        return
    settings = get_settings()
    texts = [chunk.text for chunk in chunks]
    dense_vectors, sparse_vectors = await asyncio.gather(
        asyncio.to_thread(embed_dense_texts, texts, settings.hf_home),
        asyncio.to_thread(embed_sparse_texts, texts, settings.hf_home),
    )
    points = [
        models.PointStruct(
            id=str(chunk.id),
            vector={
                DENSE_VECTOR_NAME: dense.tolist(),
                SPARSE_VECTOR_NAME: models.SparseVector(
                    indices=[int(index) for index in sparse.indices],
                    values=[float(value) for value in sparse.values],
                ),
            },
            payload={
                "project_id": str(chunk.project_id),
                "document_id": str(chunk.document_id),
            },
        )
        for chunk, dense, sparse in zip(chunks, dense_vectors, sparse_vectors)
    ]
    await client.upsert(collection_name=COLLECTION_NAME, points=points, wait=True)


async def reindex() -> int:
    async with get_session_factory()() as session:
        expected_count = await session.scalar(select(func.count()).select_from(Chunk))
    expected_count = expected_count or 0
    settings = get_settings()
    if expected_count:
        await asyncio.gather(
            asyncio.to_thread(embed_dense_texts, ["model warmup"], settings.hf_home),
            asyncio.to_thread(embed_sparse_texts, ["model warmup"], settings.hf_home),
        )

    client = await recreate_collection()
    total = 0
    async with get_session_factory()() as session:
        result = await session.stream_scalars(
            select(Chunk).order_by(Chunk.id).execution_options(yield_per=BATCH_SIZE)
        )
        batch: list[Chunk] = []
        async for chunk in result:
            batch.append(chunk)
            if len(batch) == BATCH_SIZE:
                await _reindex_batch(batch, client)
                total += len(batch)
                print(f"Reindexed {total} chunks")
                batch = []
        if batch:
            await _reindex_batch(batch, client)
            total += len(batch)

    count = await client.count(collection_name=COLLECTION_NAME, exact=True)
    if total != expected_count or count.count != total:
        raise RuntimeError(
            f"Reindex count mismatch: PostgreSQL expected {expected_count}, "
            f"processed {total}, Qdrant has {count.count}."
        )
    print(f"Reindex complete: PostgreSQL chunks={total}, Qdrant points={count.count}")
    return total


if __name__ == "__main__":
    asyncio.run(reindex())
