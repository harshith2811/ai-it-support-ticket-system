"""FastAPI application entrypoint."""

import asyncio
from contextlib import asynccontextmanager
import json
import logging
from typing import Any, List, Optional

from fastapi import Depends, FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import PROJECT_ROOT, Settings, get_settings
from .container import ServiceContainer, build_container, get_container
from .models import HealthResponse
from .routers import knowledge_base, tickets

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)


def create_app(custom_settings: Optional[Settings] = None) -> FastAPI:
    """Create and configure a FastAPI instance."""

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        settings = custom_settings or get_settings()
        if not getattr(application.state, "container", None):
            application.state.container = build_container(settings)
        application.state.container.realtime.set_loop(asyncio.get_running_loop())
        yield

    application = FastAPI(
        title="AI-Based IT Support Ticket Triage & RAG Response System",
        description=(
            "FastAPI backend integrating Google Gemini classification & grounded drafting, "
            "ChromaDB RAG retrieval, SQLite persistence, critical escalation, and human approval."
        ),
        version="1.0.0",
        lifespan=lifespan,
    )

    # Eagerly initialize state too so direct TestClient usage without lifespan works if needed
    application.state.container = build_container(custom_settings or get_settings())

    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.get("/api/health", response_model=HealthResponse, tags=["System"])
    def health_check(
        container: ServiceContainer = Depends(get_container),
    ) -> HealthResponse:
        sqlite_ok = container.db.check_health()
        docs_count = len(container.db.list_knowledge_documents())
        chunks_count = container.rag_service.count_chunks()
        return HealthResponse(
            status="ok" if sqlite_ok else "degraded",
            gemini_configured=container.settings.is_gemini_configured,
            gemini_model=container.settings.gemini_model,
            active_embedding_provider=container.embedding_service.provider,
            email_mode=container.settings.email_mode,
            sqlite_ok=sqlite_ok,
            kb_documents_count=docs_count,
            kb_chunks_count=chunks_count,
        )

    @application.get("/api/sample-tickets", tags=["System"])
    def get_sample_tickets() -> List[dict[str, Any]]:
        sample_path = PROJECT_ROOT / "sample_docs" / "sample_tickets.json"
        if not sample_path.exists():
            return []
        try:
            return json.loads(sample_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise HTTPException(
                status_code=500, detail=f"Failed to read sample_tickets.json: {exc}"
            ) from exc

    application.include_router(tickets.router)
    application.include_router(knowledge_base.router)

    @application.websocket("/ws/events")
    async def websocket_events(websocket: WebSocket) -> None:
        hub = application.state.container.realtime
        await hub.connect(websocket)
        try:
            await websocket.send_json({"event": "connected", "data": {"status": "live"}})
            while True:
                msg = await websocket.receive_text()
                if msg == "ping":
                    await websocket.send_json({"event": "pong", "data": {}})
        except WebSocketDisconnect:
            hub.disconnect(websocket)
        except Exception:
            hub.disconnect(websocket)

    web_dir = PROJECT_ROOT / "web"
    if web_dir.exists():
        application.mount("/static", StaticFiles(directory=str(web_dir)), name="static")

        @application.get("/", include_in_schema=False)
        @application.get("/employee", include_in_schema=False)
        def serve_employee_portal() -> FileResponse:
            return FileResponse(str(web_dir / "employee.html"))

        @application.get("/admin", include_in_schema=False)
        def serve_admin_portal() -> FileResponse:
            return FileResponse(str(web_dir / "admin.html"))

        @application.get("/testbench", include_in_schema=False)
        def serve_testbench_portal() -> FileResponse:
            return FileResponse(str(web_dir / "testbench.html"))

    return application


app = create_app()
