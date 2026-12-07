from __future__ import annotations

import asyncio
from collections import defaultdict
from datetime import datetime, timezone
import json
from typing import Any

from app.core.config import settings
from app.core.logging import logger


class RealtimeEventBus:
    """
    Real-time operational event bus for SSE and WebSockets.
    Publishes to local asyncio subscriber queues immediately, and optionally mirrors to Redis PubSub.
    """

    def __init__(self) -> None:
        self._org_queues: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)
        self._loop: asyncio.AbstractEventLoop | None = None
        self._redis_client = None

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def _get_redis(self):
        if self._redis_client is not None:
            return self._redis_client
        try:
            import redis

            client = redis.Redis.from_url(settings.REDIS_URL, socket_connect_timeout=0.3, decode_responses=True)
            client.ping()
            self._redis_client = client
            return client
        except Exception:
            self._redis_client = False
            return None

    def subscribe(self, organization_id: str) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=200)
        self._org_queues[organization_id].add(queue)
        return queue

    def unsubscribe(self, organization_id: str, queue: asyncio.Queue[dict[str, Any]]) -> None:
        self._org_queues[organization_id].discard(queue)

    def publish(self, organization_id: str, event_type: str, data: dict[str, Any]) -> None:
        payload = {
            "event_type": event_type,
            "organization_id": organization_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "data": data,
        }

        redis_conn = self._get_redis()
        if redis_conn:
            try:
                redis_conn.publish(f"agentic_os:{organization_id}", json.dumps(payload, default=str))
            except Exception as exc:
                logger.warning(f"Redis publish failed, continuing local delivery: {exc}")

        queues = list(self._org_queues.get(organization_id, ()))
        if not queues:
            return

        def _enqueue() -> None:
            for q in queues:
                if q.full():
                    try:
                        q.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                try:
                    q.put_nowait(payload)
                except asyncio.QueueFull:
                    pass

        try:
            running_loop = asyncio.get_running_loop()
            running_loop.call_soon(_enqueue)
        except RuntimeError:
            if self._loop and self._loop.is_running():
                self._loop.call_soon_threadsafe(_enqueue)


event_bus = RealtimeEventBus()

