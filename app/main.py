import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import update

from app.api import auth, chat, documents, health
from app.config import DEV_JWT_SECRET, get_settings
from app.db import SessionLocal
from app.models import Document
from app.services.embedder import get_default_embedder

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("jarvis")


def recover_interrupted() -> None:
    """Documents left pending/processing by a crash or restart become failed, so they can be reingested."""
    try:
        with SessionLocal() as db:
            n = db.execute(
                update(Document)
                .where(Document.status.in_(["pending", "processing"]))
                .values(status="failed", error="interrupted")
            ).rowcount
            db.commit()
        if n:
            log.warning("marked %d interrupted document(s) as failed", n)
    except Exception as exc:
        log.warning("could not check for interrupted documents: %s", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    if s.jwt_secret == DEV_JWT_SECRET:
        log.warning("JWT_SECRET is the development default; set your own in .env")
    recover_interrupted()
    if s.preload_embedder:
        log.info("loading embedding model %s ...", s.embedding_model)
        get_default_embedder().model
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="Jarvis Docs", lifespan=lifespan)
    for r in (auth.router, documents.router, chat.router, health.router):
        app.include_router(r)
    return app


app = create_app()
