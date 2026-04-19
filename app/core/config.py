from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = Field(alias="DATABASE_URL")
    api_token: str | None = Field(default=None, alias="API_TOKEN")
    openai_api_key: str | None = Field(default=None, alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-5.4", alias="OPENAI_MODEL")
    betsapi_base_url: str = Field(default="https://api.b365api.com", alias="BETSAPI_BASE_URL")
    live_cache_ttl_seconds: int = Field(default=20, alias="LIVE_CACHE_TTL_SECONDS")
    live_analysis_sqlite_path: str = Field(
        default="artifacts/live_analysis_history.sqlite3",
        alias="LIVE_ANALYSIS_SQLITE_PATH",
    )
    live_narration_timeout_seconds: float = Field(default=45.0, alias="LIVE_NARRATION_TIMEOUT_SECONDS")
    live_narration_reasoning_effort: str = Field(default="low", alias="LIVE_NARRATION_REASONING_EFFORT")
    live_narration_retry_attempts: int = Field(default=2, alias="LIVE_NARRATION_RETRY_ATTEMPTS")
    dataset_root: str | None = Field(default=None, alias="DATASET_ROOT")
    dataset_search_root: str = Field(default=".", alias="DATASET_SEARCH_ROOT")
    model_artifacts_dir: str = Field(default="artifacts", alias="MODEL_ARTIFACTS_DIR")
    app_log_level: str = Field(default="INFO", alias="APP_LOG_LEVEL")
    import_shard_index: int = Field(default=0, alias="IMPORT_SHARD_INDEX")
    import_shard_count: int = Field(default=1, alias="IMPORT_SHARD_COUNT")

    @property
    def sqlalchemy_database_url(self) -> str:
        if self.database_url.startswith("postgres://"):
            return self.database_url.replace("postgres://", "postgresql+psycopg://", 1)
        return self.database_url

    @property
    def resolved_dataset_search_root(self) -> Path:
        return Path(self.dataset_search_root).expanduser().resolve()

    @property
    def resolved_dataset_root(self) -> Path | None:
        if not self.dataset_root:
            return None
        return Path(self.dataset_root).expanduser().resolve()

    @property
    def resolved_model_artifacts_dir(self) -> Path:
        return Path(self.model_artifacts_dir).expanduser().resolve()

    @property
    def resolved_live_analysis_sqlite_path(self) -> Path:
        return Path(self.live_analysis_sqlite_path).expanduser().resolve()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
