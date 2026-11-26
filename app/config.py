from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


DEV_JWT_SECRET = "dev-only-secret-change-me-in-dot-env-0000"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://jarvis:jarvis@localhost:5433/jarvis"

    ollama_host: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b"
    ollama_num_ctx: int = 8192

    embedding_model: str = "intfloat/multilingual-e5-base"
    embedding_dim: int = 768
    embedding_device: str = "cpu"
    embedding_batch_size: int = 32
    preload_embedder: bool = True

    # e5 reads at most 512 tokens; 400 leaves room for the "passage: " prefix
    chunk_max_tokens: int = 400
    chunk_overlap_tokens: int = 60

    top_k: int = 5
    min_score: float = 0.0  # 0 = off; tune on real documents
    hnsw_ef_search: int = 100

    summary_budget_chars: int = 12000

    jwt_secret: str = DEV_JWT_SECRET
    jwt_expire_minutes: int = 1440

    max_upload_mb: int = 50
    upload_dir: str = "storage/uploads"


@lru_cache
def get_settings() -> Settings:
    return Settings()
