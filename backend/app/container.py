"""Dependency injection container for FastAPI routes."""

from dataclasses import dataclass

from fastapi import Request

from .config import Settings, get_settings
from .database import DatabaseManager
from .services.email_service import EmailService
from .services.embedding_service import EmbeddingService
from .services.gemini_service import GeminiService
from .services.rag_service import RAGService
from .services.realtime_service import RealtimeHub
from .services.ticket_service import TicketService


@dataclass
class ServiceContainer:
    settings: Settings
    db: DatabaseManager
    embedding_service: EmbeddingService
    rag_service: RAGService
    gemini_service: GeminiService
    email_service: EmailService
    ticket_service: TicketService
    realtime: RealtimeHub


def build_container(settings: Settings | None = None) -> ServiceContainer:
    """Instantiate all core services cleanly."""
    cfg = settings or get_settings()
    cfg.uploads_path.mkdir(parents=True, exist_ok=True)
    db = DatabaseManager(cfg.sqlite_path)
    embedding_service = EmbeddingService(cfg)
    rag_service = RAGService(db=db, settings=cfg, embedding_service=embedding_service)
    gemini_service = GeminiService(cfg)
    email_service = EmailService(db=db, settings=cfg)
    ticket_service = TicketService(
        db=db,
        rag=rag_service,
        gemini=gemini_service,
        email_service=email_service,
        settings=cfg,
    )
    realtime = RealtimeHub()
    return ServiceContainer(
        settings=cfg,
        db=db,
        embedding_service=embedding_service,
        rag_service=rag_service,
        gemini_service=gemini_service,
        email_service=email_service,
        ticket_service=ticket_service,
        realtime=realtime,
    )


def get_container(request: Request) -> ServiceContainer:
    """FastAPI dependency returning the app's ServiceContainer."""
    return request.app.state.container
