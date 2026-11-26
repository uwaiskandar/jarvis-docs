import uuid

import pytest
from types import SimpleNamespace

from app.models import Chunk
from app.services.embedder import Embedder
from app.services.ingestion import NO_TEXT_ERROR, ingest_document


class FakeSession:
    def __init__(self):
        self.added, self.executed, self.commits = [], [], 0

    def add_all(self, objs):
        self.added.extend(objs)

    def execute(self, stmt):
        self.executed.append(stmt)

    def commit(self):
        self.commits += 1

    def rollback(self):
        pass


def _doc():
    return SimpleNamespace(id=uuid.uuid4(), file_path="x.pdf", status="pending", error=None, page_count=None)


def words(t):
    return len(t.split())


def test_no_text_marks_failed():
    doc, db = _doc(), FakeSession()
    ingest_document(db, doc, extract=lambda p: [(1, ""), (2, " ")], embed=lambda t: [], count_tokens=words)
    assert doc.status == "failed"
    assert doc.error == NO_TEXT_ERROR
    assert doc.page_count == 2


def test_embedding_error_marks_failed():
    def boom(texts):
        raise RuntimeError("model exploded")

    doc, db = _doc(), FakeSession()
    ingest_document(db, doc, extract=lambda p: [(1, "Some text here.")], embed=boom, count_tokens=words)
    assert doc.status == "failed"
    assert "model exploded" in doc.error


def test_happy_path_stores_chunks_and_marks_ready():
    seen = []

    def embed(texts):
        seen.extend(texts)
        return [[0.1] * 3 for _ in texts]

    doc, db = _doc(), FakeSession()
    ingest_document(
        db, doc,
        extract=lambda p: [(1, "First page text."), (2, "Second page text.")],
        embed=embed, count_tokens=words, max_tokens=3, overlap_tokens=0, batch_size=1,
    )
    assert doc.status == "ready" and doc.error is None
    chunks = [o for o in db.added if isinstance(o, Chunk)]
    assert [c.content for c in chunks] == seen == ["First page text.", "Second page text."]
    assert all(c.document_id == doc.id and c.embedding == [0.1] * 3 for c in chunks)
    assert db.executed, "old chunks must be deleted before insert (reingest)"


class FakeModel:
    def __init__(self):
        self.calls = []

    def encode(self, texts, **kw):
        self.calls.append((texts, kw))
        return [[1.0, 0.0] for _ in texts]


def test_embedder_adds_e5_prefixes_and_normalises():
    m = FakeModel()
    e = Embedder(model=m)
    e.embed_passages(["a"])
    e.embed_query("b")
    assert m.calls[0][0] == ["passage: a"]
    assert m.calls[1][0] == ["query: b"]
    assert all(kw.get("normalize_embeddings") for _, kw in m.calls)


@pytest.mark.db
def test_search_never_returns_other_users_chunks(make_user, fake_embedder):
    from app.db import SessionLocal
    from app.models import Document
    from app.services.vector_store import search

    a, b = make_user(), make_user()
    with SessionLocal() as db:
        doc = Document(user_id=a.id, filename="a.pdf", file_path="a.pdf", status="pending")
        db.add(doc)
        db.commit()
        ingest_document(db, doc, extract=lambda p: [(1, "Private text of user A.")],
                        embed=fake_embedder.embed_passages, count_tokens=words)
        q = fake_embedder.embed_query("private")
        assert [h.filename for h in search(db, a.id, q, 5)] == ["a.pdf"]
        assert search(db, b.id, q, 5) == []
        assert search(db, b.id, q, 5, document_ids=[doc.id]) == []


class RecordingSession:
    def __init__(self):
        self.statements = []

    def execute(self, stmt):
        self.statements.append(str(stmt))
        return SimpleNamespace(all=lambda: [])


def test_search_uses_iterative_hnsw_scan_so_filters_keep_top_k():
    from app.services.vector_store import search

    db = RecordingSession()
    search(db, 1, [0.0] * 768, 5, document_ids=[uuid.uuid4()])
    assert any("hnsw.iterative_scan" in s for s in db.statements)


@pytest.mark.db
def test_selected_small_document_found_among_many_decoys(make_user):
    from app.db import SessionLocal
    from app.models import Chunk, Document
    from app.services.vector_store import search

    u = make_user()
    near, far = [1.0] + [0.0] * 767, [0.0] * 767 + [1.0]
    with SessionLocal() as db:
        big = Document(user_id=u.id, filename="big.pdf", file_path="b", status="ready")
        small = Document(user_id=u.id, filename="small.pdf", file_path="s", status="ready")
        db.add_all([big, small])
        db.flush()
        db.add_all(Chunk(document_id=big.id, chunk_index=i, page_start=1, page_end=1, content=f"d{i}",
                         token_count=1, embedding=near) for i in range(2000))
        db.add(Chunk(document_id=small.id, chunk_index=0, page_start=1, page_end=1, content="answer",
                     token_count=1, embedding=far))
        db.commit()
        hits = search(db, u.id, near, 1, document_ids=[small.id])
        assert [h.content for h in hits] == ["answer"]
