"""Application configuration from environment variables (.env supported). See .env.example."""
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

Csv = Annotated[list[str], NoDecode]

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(REPO_ROOT / ".env"), extra="ignore")

    app_env: str = "development"
    app_name: str = "Sonali Bank AI Assistant"
    log_level: str = "INFO"
    enable_api_docs: bool = True

    jwt_secret: str = Field(min_length=32)
    database_url: str
    test_database_url: str | None = None
    redis_url: str = "redis://localhost:6379/0"
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection_alias: str = "sbl_kb"
    ollama_base_url: str = "http://localhost:11434"

    llm_model: str = "qwen3:8b"
    embedding_model: str = "bge-m3"
    embedding_dim: int = 1024
    reranker_enabled: bool = True
    reranker_model: str = "BAAI/bge-reranker-v2-m3"
    llm_temperature: float = 0.1
    llm_num_ctx: int = 8192
    llm_max_tokens: int = 900
    llm_keep_alive: str = "30m"
    llm_timeout_seconds: float = 120
    llm_max_concurrency: int = 2

    retrieval_top_n: int = 30
    rerank_candidates: int = 12
    rerank_top_k: int = 5
    rerank_min_score: float = 0.05
    dense_min_score: float = 0.45
    context_token_budget: int = 3000
    answer_cache_ttl: int = 3600

    cors_origins: Csv = ["http://localhost:5173"]
    cookie_secure: bool = False
    access_token_minutes: int = 15
    session_absolute_hours: int = 8
    trusted_proxies: Csv = ["127.0.0.1"]
    chat_rate_per_minute: int = 20
    chat_rate_per_day: int = 300
    login_rate_per_minute: int = 10
    chat_retention_days: int = 30
    max_upload_mb: int = 25

    collector_allowed_hosts: Csv = ["www.sonalibank.com.bd", "sonalibank.com.bd"]
    collector_delay_seconds: float = 2.0
    collector_max_pages: int = 300
    collector_max_depth: int = 2
    data_dir: Path = REPO_ROOT / "data"

    official_hotline: str = "16639"
    official_hotline_intl: str = "+880 9610016639"
    official_website: str = "https://www.sonalibank.com.bd"

    @field_validator("cors_origins", "trusted_proxies", "collector_allowed_hosts", mode="before")
    @classmethod
    def _split_csv(cls, v):
        if isinstance(v, str) and not v.strip().startswith("["):
            return [x.strip() for x in v.split(",") if x.strip()]
        return v

    @field_validator("data_dir", mode="after")
    @classmethod
    def _abs_data_dir(cls, v: Path) -> Path:
        return v if v.is_absolute() else (REPO_ROOT / v).resolve()

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
