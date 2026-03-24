"""
ChromaDB helpers — local persistence under `./chroma_data`.

Used to store job text for embedding similarity during ranking. For JSearch,
ingest each fetched job into the collection with `upsert_jobs` after normalization.
"""

from __future__ import annotations

import logging
from typing import Any, Sequence

import chromadb
from chromadb.api.models.Collection import Collection

from app.config import settings

logger = logging.getLogger(__name__)


def get_collection(name: str | None = None) -> Collection:
    settings.chroma_path.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(settings.chroma_path))
    return client.get_or_create_collection(
        name=name or settings.chroma_collection_jobs,
        metadata={"description": "Normalized job postings for similarity search"},
    )


def upsert_jobs(collection: Collection, jobs: Sequence[dict[str, Any]], embeddings: Sequence[Sequence[float]]) -> None:
    if len(jobs) != len(embeddings):
        raise ValueError("jobs and embeddings length mismatch")
    if not jobs:
        return
    ids = [str(j.get("id") or f"idx-{i}") for i, j in enumerate(jobs)]
    documents = [
        f"{j.get('title','')}\n{j.get('company','')}\n{j.get('description','')}"[:8000]
        for j in jobs
    ]
    metadatas = [{"company": str(j.get("company") or ""), "title": str(j.get("title") or "")} for j in jobs]
    collection.upsert(ids=ids, documents=documents, embeddings=list(embeddings), metadatas=metadatas)


def query_similar(
    collection: Collection,
    query_embedding: Sequence[float],
    *,
    n_results: int = 5,
) -> list[str]:
    res = collection.query(query_embeddings=[list(query_embedding)], n_results=n_results)
    ids = (res.get("ids") or [[]])[0]
    return [str(i) for i in ids]
