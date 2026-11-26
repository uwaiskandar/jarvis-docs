import json
import logging

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_embedder, get_llm
from app.config import get_settings
from app.db import get_db
from app.models import User
from app.schemas import ChatRequest
from app.services.rag import answer_stream
from app.services.vector_store import search

log = logging.getLogger(__name__)
router = APIRouter(tags=["chat"])


@router.post("/chat")
def chat(
    req: ChatRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    embedder=Depends(get_embedder),
    llm=Depends(get_llm),
):
    s = get_settings()
    hits = search(db, user.id, embedder.embed_query(req.question), req.top_k or s.top_k,
                  req.document_ids, s.hnsw_ef_search)
    log.info("retrieval scores for user %s: %s", user.id, [h.score for h in hits])

    def ndjson():
        try:
            for event in answer_stream(req.question, hits, llm.stream, s.min_score):
                yield json.dumps(event) + "\n"
        except Exception as exc:
            log.exception("chat generation failed")
            yield json.dumps({"type": "error", "message": f"LLM unavailable: {exc}"}) + "\n"

    return StreamingResponse(ndjson(), media_type="application/x-ndjson")
