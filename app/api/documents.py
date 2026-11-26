import logging
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_embedder, get_llm, get_owned_document
from app.config import get_settings
from app.db import get_db
from app.models import Chunk, Document, User
from app.schemas import DocumentOut, SummaryOut
from app.services.ingestion import run_ingestion
from app.services.summarizer import summarize

log = logging.getLogger(__name__)
router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def upload(
    file: UploadFile,
    background: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    embedder=Depends(get_embedder),
):
    s = get_settings()
    max_bytes = s.max_upload_mb * 1024 * 1024
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Only .pdf files are supported")
    data = file.file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"File is larger than {s.max_upload_mb} MB")
    if not data.startswith(b"%PDF"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "File is not a valid PDF")

    doc_id = uuid.uuid4()
    path = Path(s.upload_dir) / str(user.id) / f"{doc_id}.pdf"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)

    doc = Document(id=doc_id, user_id=user.id, filename=Path(file.filename).name, file_path=str(path),
                   status="pending")
    db.add(doc)
    db.commit()
    background.add_task(run_ingestion, doc.id, embedder)
    return doc


@router.get("", response_model=list[DocumentOut])
def list_documents(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(
        select(Document).where(Document.user_id == user.id).order_by(Document.created_at.desc())
    ).all()


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(doc: Document = Depends(get_owned_document), db: Session = Depends(get_db)):
    out = DocumentOut.model_validate(doc)
    out.chunk_count = db.scalar(select(func.count()).select_from(Chunk).where(Chunk.document_id == doc.id))
    return out


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(doc: Document = Depends(get_owned_document), db: Session = Depends(get_db)):
    path = Path(doc.file_path)
    db.delete(doc)
    db.commit()
    path.unlink(missing_ok=True)


@router.post("/{document_id}/reingest", response_model=DocumentOut)
def reingest(
    background: BackgroundTasks,
    doc: Document = Depends(get_owned_document),
    db: Session = Depends(get_db),
    embedder=Depends(get_embedder),
):
    if doc.status in ("pending", "processing"):
        raise HTTPException(status.HTTP_409_CONFLICT, "Document is already being processed")
    doc.status, doc.error, doc.summary = "pending", None, None
    db.commit()
    background.add_task(run_ingestion, doc.id, embedder)
    return doc


@router.post("/{document_id}/summary", response_model=SummaryOut)
def summary(
    refresh: bool = Query(False),
    doc: Document = Depends(get_owned_document),
    db: Session = Depends(get_db),
    llm=Depends(get_llm),
):
    if doc.status != "ready":
        raise HTTPException(status.HTTP_409_CONFLICT, "Document is not ready yet")
    if doc.summary and not refresh:
        return SummaryOut(document_id=doc.id, summary=doc.summary)
    texts = db.scalars(
        select(Chunk.content).where(Chunk.document_id == doc.id).order_by(Chunk.chunk_index)
    ).all()
    try:
        doc.summary = summarize(list(texts), llm.complete, get_settings().summary_budget_chars)
    except Exception as exc:
        log.exception("summary failed for %s", doc.id)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, f"LLM unavailable: {exc}")
    db.commit()
    return SummaryOut(document_id=doc.id, summary=doc.summary)
