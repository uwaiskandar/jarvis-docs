from app.config import Settings


def test_defaults_match_spec():
    s = Settings(_env_file=None)
    assert s.embedding_dim == 768
    assert s.chunk_max_tokens <= 480  # leaves room under e5's 512 limit for the prefix
    assert ":5433/" in s.database_url
    assert s.embedding_device == "cpu"
    assert s.min_score == 0.0


def test_env_override(monkeypatch):
    monkeypatch.setenv("OLLAMA_MODEL", "x")
    assert Settings(_env_file=None).ollama_model == "x"
