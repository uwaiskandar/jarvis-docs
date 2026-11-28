from app.config import get_settings
from app.models import Base, Chunk, Document


def test_tables_exist():
    assert {"users", "documents", "chunks"} <= set(Base.metadata.tables)


def test_embedding_dim_matches_settings():
    assert Chunk.__table__.c.embedding.type.dim == get_settings().embedding_dim


def test_documents_belong_to_users():
    fks = {fk.target_fullname for fk in Document.__table__.c.user_id.foreign_keys}
    assert fks == {"users.id"}
    assert not Document.__table__.c.user_id.nullable


def test_chunks_cascade_with_document():
    (fk,) = Chunk.__table__.c.document_id.foreign_keys
    assert fk.ondelete == "CASCADE"
