"""Bus de eventos asíncrono (pub/sub) para desacoplar audio, cerebro, plugins y HUD."""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

logger = logging.getLogger(__name__)

EventHandler = Callable[["Event"], Awaitable[None]]


@dataclass(slots=True)
class Event:
    """Evento inmutable que circula por el bus interno de J.A.R.V.I.S."""

    type: str
    payload: dict[str, Any] = field(default_factory=dict)
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.type,
            "payload": self.payload,
            "timestamp": self.timestamp,
        }


class EventBus:
    """Bus de eventos pub/sub compatible con asyncio y llamadas desde hilos de audio."""

    def __init__(self) -> None:
        self._subscribers: dict[str, list[EventHandler]] = defaultdict(list)
        self._wildcard: list[EventHandler] = []
        self._loop: asyncio.AbstractEventLoop | None = None

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        """Asocia el event loop principal para permitir `publish_threadsafe`."""
        self._loop = loop

    def subscribe(self, event_type: str, handler: EventHandler) -> None:
        """Suscribe un handler a un tipo de evento o a `*` para todos."""
        if event_type == "*":
            self._wildcard.append(handler)
        else:
            self._subscribers[event_type].append(handler)

    def unsubscribe(self, event_type: str, handler: EventHandler) -> None:
        target = self._wildcard if event_type == "*" else self._subscribers.get(event_type, [])
        if handler in target:
            target.remove(handler)

    async def publish(self, event_type: str, payload: dict[str, Any] | None = None) -> Event:
        """Publica un evento y notifica de forma segura a todos los suscriptores."""
        event = Event(type=event_type, payload=payload or {})
        handlers = list(self._subscribers.get(event_type, ())) + list(self._wildcard)
        if not handlers:
            return event

        results = await asyncio.gather(
            *(self._safe_invoke(h, event) for h in handlers),
            return_exceptions=False,
        )
        _ = results
        return event

    def publish_threadsafe(self, event_type: str, payload: dict[str, Any] | None = None) -> None:
        """Publica un evento desde un hilo secundario (ej. callback de sounddevice)."""
        if self._loop is None or self._loop.is_closed():
            return
        asyncio.run_coroutine_threadsafe(self.publish(event_type, payload), self._loop)

    @staticmethod
    async def _safe_invoke(handler: EventHandler, event: Event) -> None:
        try:
            await handler(event)
        except Exception:
            logger.exception("Error ejecutando suscriptor para evento %s", event.type)
