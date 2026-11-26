from fastapi import APIRouter, Depends
from sqlalchemy import text

from app.api.deps import get_embedder, get_llm
from app.config import get_settings
from app.db import SessionLocal

router = APIRouter(tags=["health"])


@router.get("/health")
def health(embedder=Depends(get_embedder), llm=Depends(get_llm)):
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    return {
        "db": db_ok,
        "ollama": llm.is_available(),
        "embedder": embedder.loaded,
        "llm_model": get_settings().ollama_model,
    }
