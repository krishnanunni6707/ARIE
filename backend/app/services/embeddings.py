from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

from app.services.chunking import ChunkData, chunk_segments
from app.services.parsing import parse_document

MODEL_NAME = "BAAI/bge-small-en-v1.5"
VECTOR_SIZE = 384
ENCODE_BATCH_SIZE = 16
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
BM25_MODEL_NAME = "Qdrant/bm25"


@lru_cache(maxsize=1)
def _load_tokenizer(hf_home: str) -> Any:
    from transformers import AutoTokenizer

    return AutoTokenizer.from_pretrained(MODEL_NAME, cache_dir=hf_home)


@lru_cache(maxsize=1)
def _load_model(hf_home: str) -> Any:
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(
        MODEL_NAME,
        device="cpu",
        cache_folder=hf_home,
    )


@lru_cache(maxsize=1)
def _load_sparse_model(hf_home: str) -> Any:
    from fastembed import SparseTextEmbedding

    return SparseTextEmbedding(model_name=BM25_MODEL_NAME, cache_dir=hf_home)


@lru_cache(maxsize=1)
def _load_reranker(hf_home: str) -> Any:
    from sentence_transformers import CrossEncoder

    return CrossEncoder(
        "cross-encoder/ms-marco-MiniLM-L-6-v2",
        device="cpu",
        cache_folder=hf_home,
    )


def embed_dense_texts(texts: list[str], hf_home: Path) -> np.ndarray:
    if not texts:
        return np.empty((0, VECTOR_SIZE), dtype=np.float32)
    model = _load_model(str(hf_home))
    vectors: Any = model.encode(
        texts,
        batch_size=ENCODE_BATCH_SIZE,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=False,
    )
    embeddings = np.asarray(vectors, dtype=np.float32)
    if embeddings.shape != (len(texts), VECTOR_SIZE):
        raise RuntimeError(
            f"Embedding model returned an unexpected shape: {embeddings.shape}."
        )
    if not np.isfinite(embeddings).all():
        raise RuntimeError("Embedding model returned a non-finite vector.")
    return embeddings


def embed_query(query: str, hf_home: Path) -> list[float]:
    embeddings = embed_dense_texts([BGE_QUERY_PREFIX + query], hf_home)
    return embeddings[0].tolist()


def embed_sparse_texts(texts: list[str], hf_home: Path) -> list[Any]:
    if not texts:
        return []
    model = _load_sparse_model(str(hf_home))
    return list(model.embed(texts, batch_size=ENCODE_BATCH_SIZE))


def embed_sparse_query(query: str, hf_home: Path) -> Any:
    model = _load_sparse_model(str(hf_home))
    return next(iter(model.query_embed(query)))


def rerank_texts(query: str, texts: list[str], hf_home: Path) -> list[float]:
    if not texts:
        return []
    model = _load_reranker(str(hf_home))
    scores: Any = model.predict(
        [(query, text) for text in texts],
        batch_size=ENCODE_BATCH_SIZE,
        show_progress_bar=False,
    )
    return [float(score) for score in scores]


def build_chunks_and_embeddings(
    path: Path, filename: str, hf_home: Path
) -> tuple[list[ChunkData], np.ndarray, int | None]:
    parsed = parse_document(path, filename)
    if not any(segment.text.strip() for segment in parsed.segments):
        raise ValueError("The document contains no extractable text.")

    tokenizer = _load_tokenizer(str(hf_home))
    chunks = chunk_segments(parsed.segments, tokenizer)
    if not chunks:
        raise ValueError("The document contains no text that can be chunked.")

    embeddings = embed_dense_texts([chunk.text for chunk in chunks], hf_home)
    return chunks, embeddings, parsed.page_count
