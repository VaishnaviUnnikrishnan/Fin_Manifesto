"""
indexing/qdrant_store.py — Qdrant vector store with larger batch sizes.
"""

import logging
import uuid
from typing import Optional

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance, VectorParams, PointStruct,
    Filter, FieldCondition, MatchValue, Range,
)

from config import QDRANT_HOST, QDRANT_PORT, QDRANT_COLLECTION, EMBEDDING_DIM
from indexing.embedder import embed, embed_one
from ingestion.parser import ParsedDocument

log = logging.getLogger(__name__)


def get_client() -> QdrantClient:
    return QdrantClient(host=QDRANT_HOST, port=QDRANT_PORT)


def ensure_collection(client: QdrantClient) -> None:
    existing = [c.name for c in client.get_collections().collections]
    if QDRANT_COLLECTION not in existing:
        client.create_collection(
            collection_name = QDRANT_COLLECTION,
            vectors_config  = VectorParams(size=EMBEDDING_DIM, distance=Distance.COSINE),
        )
        log.info("Created Qdrant collection: %s", QDRANT_COLLECTION)
    else:
        log.info("Qdrant collection exists: %s", QDRANT_COLLECTION)


def upsert_documents(docs: list, batch_size: int = 512) -> None:
    """
    Upsert all chunks into Qdrant.
    batch_size=512 → ~146 batches instead of 1170. Much faster.
    """
    client = get_client()
    ensure_collection(client)

    all_chunks = []
    for doc in docs:
        for chunk in doc.chunks:
            all_chunks.append((doc, chunk))

    total_batches = (len(all_chunks) + batch_size - 1) // batch_size
    log.info("Embedding %d chunks in %d batches...", len(all_chunks), total_batches)

    for i in range(0, len(all_chunks), batch_size):
        batch   = all_chunks[i: i + batch_size]
        texts   = [c.text for _, c in batch]
        vectors = embed(texts, batch_size=128)

        points = []
        for j, (doc, chunk) in enumerate(batch):
            points.append(PointStruct(
                id      = str(uuid.uuid5(uuid.NAMESPACE_DNS, chunk.chunk_id)),
                vector  = vectors[j].tolist(),
                payload = {
                    "chunk_id": chunk.chunk_id,
                    "doc_id":   doc.doc_id,
                    "company":  doc.company,
                    "year":     doc.year,
                    "quarter":  doc.quarter or "",
                    "form":     doc.form,
                    "section":  chunk.section,
                    "page":     chunk.page,
                    "is_table": chunk.is_table,
                    "source":   chunk.source,
                    "text":     chunk.text,
                },
            ))

        client.upsert(collection_name=QDRANT_COLLECTION, points=points)
        log.info("  Upserted batch %d/%d  (%d chunks)",
                 i // batch_size + 1, total_batches, len(batch))

    log.info("Qdrant indexing complete. Total: %d chunks", len(all_chunks))


def search(
    query:     str,
    top_k:     int           = 10,
    company:   Optional[str] = None,
    year_from: Optional[int] = None,
    year_to:   Optional[int] = None,
    section:   Optional[str] = None,
    form:      Optional[str] = None,
) -> list:
    client    = get_client()
    query_vec = embed_one(query)

    conditions = []
    if company:
        conditions.append(FieldCondition(key="company", match=MatchValue(value=company.upper())))
    if section:
        conditions.append(FieldCondition(key="section", match=MatchValue(value=section)))
    if form:
        conditions.append(FieldCondition(key="form", match=MatchValue(value=form.upper())))
    if year_from or year_to:
        conditions.append(FieldCondition(
            key="year",
            range=Range(gte=year_from or 2000, lte=year_to or 2100),
        ))
    query_filter = Filter(must=conditions) if conditions else None

    # qdrant-client >= 1.7 uses query_points; fallback to search for older versions
    try:
        from qdrant_client.models import QueryRequest
        results = client.query_points(
            collection_name = QDRANT_COLLECTION,
            query           = query_vec,
            limit           = top_k,
            query_filter    = query_filter,
            with_payload    = True,
        ).points
        return [{**hit.payload, "score": hit.score} for hit in results]
    except AttributeError:
        results = client.search(
            collection_name = QDRANT_COLLECTION,
            query_vector    = query_vec,
            limit           = top_k,
            query_filter    = query_filter,
            with_payload    = True,
        )
        return [{**hit.payload, "score": hit.score} for hit in results]


def search_temporal(query: str, company: str, year_from: int, year_to: int, top_k: int = 20) -> list:
    return search(query=query, company=company, year_from=year_from, year_to=year_to, top_k=top_k)


def search_peer(query: str, companies: list, year_from: Optional[int] = None,
                year_to: Optional[int] = None, top_k: int = 20) -> list:
    results = []
    per_company = max(top_k // len(companies), 3)
    for company in companies:
        results.extend(search(query=query, company=company,
                              year_from=year_from, year_to=year_to, top_k=per_company))
    results.sort(key=lambda x: x["score"], reverse=True)
    return results[:top_k]
