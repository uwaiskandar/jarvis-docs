import os
import uuid

import pytest

os.environ.setdefault("PRELOAD_EMBEDDER", "false")


class FakeEmbedder:
    """Deterministic stand-in so API tests never download the real model."""

    dim = 768
    loaded = True

    def count_tokens(self, text):
        return len(text.split())

    def _vec(self, text):
        v = [0.0] * self.dim
        v[hash(text) % self.dim] = 1.0
        return v

    def embed_passages(self, texts):
        return [self._vec(t) for t in texts]

    def embed_query(self, text):
        return [1.0 / self.dim**0.5] * self.dim


@pytest.fixture
def fake_embedder():
    return FakeEmbedder()


@pytest.fixture(scope="session")
def db_engine():
    from sqlalchemy import text

    from app.db import engine
    from app.models import Base

    try:
        with engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        Base.metadata.create_all(engine)
    except Exception as exc:  # pragma: no cover - depends on environment
        pytest.skip(f"Postgres not reachable: {exc.__class__.__name__}")
    return engine


@pytest.fixture
def make_user(db_engine):
    from sqlalchemy import delete

    from app.db import SessionLocal
    from app.models import User
    from app.security import hash_password

    created = []

    def _make(password="pw"):
        with SessionLocal() as db:
            u = User(username=f"test-{uuid.uuid4().hex[:8]}", password_hash=hash_password(password))
            db.add(u)
            db.commit()
            db.refresh(u)
            created.append(u.id)
            return u

    yield _make
    with SessionLocal() as db:
        db.execute(delete(User).where(User.id.in_(created)))
        db.commit()
