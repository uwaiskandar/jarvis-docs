"""extract -> chunk -> embed -> store, leaving the document ready or failed (never stuck)."""

import logging
import uuid
from typing import Callable

from sqlalchemy import delete

from app.config import get_settings
from app.models import Chunk, Document
from app.services.chunker import chunk_pages
from app.services.pdf_extractor import extract_pages, has_text

log = logging.getLogger(__name__)

NO_TEXT_ERROR = "No extractable text (scanned PDF? OCR not supported yet)"


def ingest_document(
    db,
    doc,
    *,
    extract: Callable,
    embed: Callable[[list[str]], list[list[float]]],
    count_tokens: Callable[[str], int],
    max_tokens: int | None = None,
    overlap_tokens: int | None = None,
    batch_size: int | None = None,
) -> None:
    s = get_settings()
    max_tokens = max_tokens or s.chunk_max_tokens
    overlap_tokens = s.chunk_overlap_tokens if overlap_tokens is None else overlap_tokens
    batch_size = batch_size or s.embedding_batch_size
    try:
        doc.status, doc.error = "processing", None
        db.commit()

        pages = extract(doc.file_path)
        doc.page_count = len(pages)
        if not has_text(pages):
            doc.status, doc.error = "failed", NO_TEXT_ERROR
            db.commit()
            return

        chunks = chunk_pages(pages, count_tokens, max_tokens, overlap_tokens)
        vectors: list[list[float]] = []
        for i in range(0, len(chunks), batch_size):
            vectors.extend(embed([c.content for c in chunks[i : i + batch_size]]))

        db.execute(delete(Chunk).where(Chunk.document_id == doc.id))
        db.add_all(
            Chunk(document_id=doc.id, chunk_index=c.index, page_start=c.page_start, page_end=c.page_end,
                  content=c.content, token_count=c.token_count, embedding=v)
            for c, v in zip(chunks, vectors)
        )
        doc.status = "ready"
        db.commit()
        log.info("ingested %s: %d pages, %d chunks", doc.id, len(pages), len(chunks))
    except Exception as exc:
        log.exception("ingestion failed for %s", doc.id)
        db.rollback()
        doc.status, doc.error = "failed", f"{type(exc).__name__}: {exc}"[:1000]
        db.commit()


def run_ingestion(document_id: uuid.UUID, embedder) -> None:
    """Background-task entry point: own session, real extractor."""
    from app.db import SessionLocal

    with SessionLocal() as db:
        doc = db.get(Document, document_id)
        if doc is None:
            return
        ingest_document(db, doc, extract=extract_pages, embed=embedder.embed_passages,
                        count_tokens=embedder.count_tokens)
