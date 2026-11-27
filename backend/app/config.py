"""Application configuration loaded from environment variables and `.env`."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

# Project root: .../it_support_ticket_system
PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Typed application configuration."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Google Gemini API
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_embedding_model: str = "gemini-embedding-001"
    gemini_embedding_dim: int = 768

    # Embedding provider: "gemini" or "local"
    embedding_provider: Literal["gemini", "local"] = "gemini"

    # Server URLs & ports
    backend_host: str = "127.0.0.1"
    backend_port: int = 8000
    backend_url: str = "http://127.0.0.1:8000"
    frontend_port: int = 8501

    # Storage paths
    sqlite_db_path: str = "data/support_tickets.db"
    chroma_db_path: str = "data/chroma_db"
    upload_dir: str = "data/uploads"

    # RAG chunking & retrieval
    chunk_size: int = 700
    chunk_overlap: int = 120
    rag_top_k: int = 4
    rag_min_relevance_score: float = 0.35

    # Email settings
    email_mode: Literal["simulated", "smtp"] = "simulated"
    smtp_host: str = "smtp.example.com"
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = "it-support@example.com"
    smtp_use_tls: bool = True

    # Escalation routing
    senior_engineering_email: str = "senior-it-escalation@example.com"

    def resolve_path(self, raw_path: str) -> Path:
        """Resolve a relative path against PROJECT_ROOT."""
        path = Path(raw_path)
        if path.is_absolute():
            return path
        return (PROJECT_ROOT / path).resolve()

    @property
    def sqlite_path(self) -> Path:
        return self.resolve_path(self.sqlite_db_path)

    @property
    def chroma_path(self) -> Path:
        return self.resolve_path(self.chroma_db_path)

    @property
    def uploads_path(self) -> Path:
        return self.resolve_path(self.upload_dir)

    @property
    def is_gemini_configured(self) -> bool:
        key = (self.gemini_api_key or "").strip()
        return bool(key) and key != "your_gemini_api_key_here"

    @property
    def active_embedding_provider(self) -> Literal["gemini", "local"]:
        if self.embedding_provider == "gemini" and self.is_gemini_configured:
            return "gemini"
        return "local"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
