import uuid

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Document, User
from app.security import TokenError, decode_token
from app.services.embedder import get_default_embedder
from app.services.llm import get_default_llm

bearer = OAuth2PasswordBearer(tokenUrl="/auth/login")


def get_embedder():
    return get_default_embedder()


def get_llm():
    return get_default_llm()


def get_current_user(token: str = Depends(bearer), db: Session = Depends(get_db)) -> User:
    unauthorized = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token",
                                 headers={"WWW-Authenticate": "Bearer"})
    try:
        user_id = decode_token(token)
    except TokenError:
        raise unauthorized
    user = db.get(User, user_id)
    if user is None:
        raise unauthorized
    return user


def get_owned_document(
    document_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> Document:
    """The only way routes load a document. Another user's id looks exactly like a missing one (404)."""
    doc = db.scalar(select(Document).where(Document.id == document_id, Document.user_id == user.id))
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    return doc
