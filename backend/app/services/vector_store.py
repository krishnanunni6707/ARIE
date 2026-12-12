import asyncio
from functools import lru_cache
from uuid import UUID

from qdrant_client import AsyncQdrantClient, models

from app.config import get_settings
from app.services.embeddings import VECTOR_SIZE

COLLECTION_NAME = "arie_chunks"
_collection_lock = asyncio.Lock()
SPARSE_VECTOR_NAME = "bm25"
DENSE_VECTOR_NAME = "dense"


@lru_cache(maxsize=1)
def get_qdrant_client() -> AsyncQdrantClient:
    return AsyncQdrantClient(url=get_settings().qdrant_url)


async def ensure_collection() -> AsyncQdrantClient:
    client = get_qdrant_client()
    async with _collection_lock:
        collections = await client.get_collections()
        exists = any(item.name == COLLECTION_NAME for item in collections.collections)
        if exists:
            info = await client.get_collection(COLLECTION_NAME)
            if (
                not isinstance(info.config.params.vectors, dict)
                or DENSE_VECTOR_NAME not in info.config.params.vectors
            ):
                raise RuntimeError(
                    "The arie_chunks collection uses the legacy vector schema. "
                    "Run `python scripts/reindex.py` to rebuild it."
                )
            if SPARSE_VECTOR_NAME not in (info.config.params.sparse_vectors or {}):
                raise RuntimeError(
                    "The arie_chunks collection has no BM25 vector. "
                    "Run `python scripts/reindex.py` to rebuild it."
                )
        else:
            await _create_collection(client)
    return client


async def _create_collection(client: AsyncQdrantClient) -> None:
    await client.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config={
            DENSE_VECTOR_NAME: models.VectorParams(
                size=VECTOR_SIZE,
                distance=models.Distance.COSINE,
            )
        },
        sparse_vectors_config={
            SPARSE_VECTOR_NAME: models.SparseVectorParams(
                modifier=models.Modifier.IDF
            )
        },
    )
    await client.create_payload_index(
        collection_name=COLLECTION_NAME,
        field_name="project_id",
        field_schema=models.PayloadSchemaType.UUID,
    )


async def recreate_collection() -> AsyncQdrantClient:
    client = get_qdrant_client()
    async with _collection_lock:
        collections = await client.get_collections()
        if any(item.name == COLLECTION_NAME for item in collections.collections):
            await client.delete_collection(COLLECTION_NAME)
        await _create_collection(client)
    return client


async def upsert_document_vectors(
    project_id: UUID,
    document_id: UUID,
    chunk_ids: list[UUID],
    dense_vectors: list[list[float]],
    sparse_vectors: list[object],
) -> None:
    if len(chunk_ids) != len(dense_vectors) or len(chunk_ids) != len(sparse_vectors):
        raise ValueError("Each chunk must have one dense and one sparse vector.")
    client = await ensure_collection()
    points = [
        models.PointStruct(
            id=str(chunk_id),
            vector={
                DENSE_VECTOR_NAME: dense_vector,
                SPARSE_VECTOR_NAME: models.SparseVector(
                    indices=[int(index) for index in sparse_vector.indices],
                    values=[float(value) for value in sparse_vector.values],
                ),
            },
            payload={
                "project_id": str(project_id),
                "document_id": str(document_id),
            },
        )
        for chunk_id, dense_vector, sparse_vector in zip(
            chunk_ids, dense_vectors, sparse_vectors
        )
    ]
    await client.upsert(collection_name=COLLECTION_NAME, points=points, wait=True)


async def delete_vectors(chunk_ids: list[UUID]) -> None:
    if not chunk_ids:
        return
    client = get_qdrant_client()
    collections = await client.get_collections()
    if not any(item.name == COLLECTION_NAME for item in collections.collections):
        return
    await client.delete(
        collection_name=COLLECTION_NAME,
        points_selector=models.PointIdsList(
            points=[str(chunk_id) for chunk_id in chunk_ids]
        ),
        wait=True,
    )
