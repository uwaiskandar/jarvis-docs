"""Similarity search over chunks, always scoped to one user's ready documents."""

import uuid
from dataclasses import dataclass

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import Chunk, Document


@dataclass
class Hit:
    chunk_id: int
    document_id: uuid.UUID
    filename: str
    page_start: int
    page_end: int
    content: str
    score: float


def search(
    db: Session,
    user_id: int,
    query_vec: list[float],
    top_k: int,
    document_ids: list[uuid.UUID] | None = None,
    ef_search: int = 100,
) -> list[Hit]:
    # HNSW applies WHERE filters after the index scan. Iterative scanning (pgvector >= 0.8) keeps
    # scanning until top_k rows pass the user/document filters, in exact distance order.
    db.execute(text(f"SET LOCAL hnsw.ef_search = {int(ef_search)}"))
    db.execute(text("SET LOCAL hnsw.iterative_scan = strict_order"))
    distance = Chunk.embedding.cosine_distance(query_vec)
    stmt = (
        select(Chunk.id, Chunk.document_id, Document.filename, Chunk.page_start, Chunk.page_end,
               Chunk.content, distance.label("distance"))
        .join(Document, Chunk.document_id == Document.id)
        .where(Document.user_id == user_id, Document.status == "ready")
    )
    if document_ids:
        stmt = stmt.where(Chunk.document_id.in_(document_ids))
    rows = db.execute(stmt.order_by(distance).limit(top_k)).all()
    return [
        Hit(chunk_id=r.id, document_id=r.document_id, filename=r.filename, page_start=r.page_start,
            page_end=r.page_end, content=r.content, score=round(1.0 - float(r.distance), 4))
        for r in rows
    ]
