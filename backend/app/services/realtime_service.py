"""Real-time WebSocket broadcast hub for live Employee and IT Support sync."""

import asyncio
from datetime import datetime, timezone
import json
import logging
import threading
from typing import Any, Dict, Optional, Set

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class RealtimeHub:
    """Thread-safe WebSocket manager broadcasting ticket and KB events in real time."""

    def __init__(self) -> None:
        self._connections: Set[WebSocket] = set()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._lock = threading.Lock()

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self._loop = asyncio.get_running_loop()
        with self._lock:
            self._connections.add(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        with self._lock:
            self._connections.discard(websocket)

    def connection_count(self) -> int:
        with self._lock:
            return len(self._connections)

    def publish(self, event_type: str, data: Dict[str, Any]) -> None:
        """Broadcast an event from either async handlers or FastAPI sync worker threads."""
        with self._lock:
            has_clients = bool(self._connections)
        if not has_clients:
            return

        payload = json.dumps(
            {
                "event": event_type,
                "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "data": data,
            }
        )

        loop = self._loop
        if loop is None or loop.is_closed():
            return

        try:
            running_loop = asyncio.get_running_loop()
        except RuntimeError:
            running_loop = None

        if running_loop is loop:
            loop.create_task(self._broadcast(payload))
        else:
            asyncio.run_coroutine_threadsafe(self._broadcast(payload), loop)

    async def _broadcast(self, message: str) -> None:
        with self._lock:
            targets = list(self._connections)

        stale: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_text(message)
            except Exception as exc:
                logger.debug("Removing closed WebSocket client (%s)", exc)
                stale.append(ws)

        if stale:
            with self._lock:
                for ws in stale:
                    self._connections.discard(ws)
