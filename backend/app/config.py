from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(case_sensitive=False)

    postgres_host: str = "db"
    postgres_port: int = 5432
    postgres_db: str = "arie"
    postgres_user: str = "arie"
    postgres_password: SecretStr
    qdrant_url: str = "http://qdrant:6333"
    ollama_host: str = "http://host.docker.internal:11434"
    ollama_model: str = "qwen3.5:2b"
    upload_dir: Path = Path("/data/uploads")
    hf_home: Path = Path("/data/hfcache")
    rerank_score_threshold: float = 0.0
    openalex_api_key: SecretStr | None = None
    openalex_mailto: str | None = None
    scholar_rerank_enabled: bool = True

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+asyncpg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
