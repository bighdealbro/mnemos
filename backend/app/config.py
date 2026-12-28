import os
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = Field(default="development", alias="APP_ENV")
    app_name: str = Field(default="Mnemos API", alias="APP_NAME")
    frontend_url: str = Field(default="http://localhost:3000", alias="FRONTEND_URL")

    # Supabase / Database
    supabase_url: str = Field(default="", alias="SUPABASE_URL")
    supabase_publishable_key: str = Field(default="", alias="SUPABASE_PUBLISHABLE_KEY")
    supabase_secret_key: str = Field(default="", alias="SUPABASE_SECRET_KEY")
    supabase_jwt_secret: str = Field(default="", alias="SUPABASE_JWT_SECRET")
    supabase_jwks_url: str = Field(default="", alias="SUPABASE_JWKS_URL")
    supabase_db_url: str = Field(default="sqlite:///./mnemos_dev.db", alias="SUPABASE_DB_URL")
    supabase_storage_bucket: str = Field(default="mnemos-documents", alias="SUPABASE_STORAGE_BUCKET")

    # Gemini (supports both AI Studio AIza... and Vertex Express AQ... keys)
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-2.5-flash", alias="GEMINI_MODEL")
    gemini_embedding_model: str = Field(default="gemini-embedding-001", alias="GEMINI_EMBEDDING_MODEL")
    embedding_dimension: int = Field(default=768, alias="EMBEDDING_DIMENSION")

    # Observability (LangSmith)
    langsmith_api_key: str = Field(default="", alias="LANGSMITH_API_KEY")
    langsmith_project: str = Field(default="mnemos", alias="LANGSMITH_PROJECT")
    langsmith_tracing: bool = Field(default=False, alias="LANGSMITH_TRACING")

    # Runtime controls
    allow_dev_auth: bool = Field(default=True, alias="ALLOW_DEV_AUTH")
    max_upload_size_mb: int = Field(default=25, alias="MAX_UPLOAD_SIZE_MB")
    local_storage_dir: str = Field(default="./storage", alias="LOCAL_STORAGE_DIR")

    # Retrieval defaults
    chunk_size_tokens: int = 480
    chunk_overlap_tokens: int = 80
    bm25_candidates: int = 18
    vector_candidates: int = 18
    final_retrieved_passages: int = 6
    conversation_history_window: int = 8
    graph_dedup_threshold: float = 0.86

    @property
    def cors_origins(self) -> List[str]:
        origins = [o.strip() for o in self.frontend_url.split(",") if o.strip()]
        if self.app_env == "development":
            for local in ("http://localhost:3000", "http://127.0.0.1:3000"):
                if local not in origins:
                    origins.append(local)
        return origins

    @property
    def is_postgres(self) -> bool:
        return self.supabase_db_url.startswith("postgresql") or self.supabase_db_url.startswith("postgres://")

    @property
    def is_vertex_express_key(self) -> bool:
        return self.gemini_api_key.startswith("AQ.")

    @property
    def resolved_jwks_url(self) -> str:
        if self.supabase_jwks_url:
            return self.supabase_jwks_url
        if self.supabase_url:
            return f"{self.supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"
        return ""

    @property
    def storage_path(self) -> Path:
        path = Path(self.local_storage_dir)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def configure_tracing_env(self) -> None:
        """Export LangSmith environment variables so LangChain and LangGraph trace automatically."""
        if self.langsmith_tracing and self.langsmith_api_key:
            os.environ["LANGSMITH_TRACING"] = "true"
            os.environ["LANGCHAIN_TRACING_V2"] = "true"
            os.environ["LANGSMITH_API_KEY"] = self.langsmith_api_key
            os.environ["LANGCHAIN_API_KEY"] = self.langsmith_api_key
            os.environ["LANGSMITH_PROJECT"] = self.langsmith_project
            os.environ["LANGCHAIN_PROJECT"] = self.langsmith_project


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.configure_tracing_env()
    return settings
