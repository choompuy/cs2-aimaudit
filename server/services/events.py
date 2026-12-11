"""Small thread-safe event fan-out used by SSE and background services."""

from __future__ import annotations

import asyncio
import json
import threading
from collections import deque


class EventHub:
    def __init__(self, history: int = 64):
        self._lock = threading.Lock()
        self._history: deque[dict] = deque(maxlen=history)
        self._subscribers: set[tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = set()

    def publish(self, event: str, data: dict) -> None:
        message = {"event": event, "data": data}
        with self._lock:
            self._history.append(message)
            subscribers = tuple(self._subscribers)
        for loop, queue in subscribers:
            def deliver(target=queue):
                try:
                    target.put_nowait(message)
                except asyncio.QueueFull:
                    try:
                        target.get_nowait()
                        target.put_nowait(message)
                    except (asyncio.QueueEmpty, asyncio.QueueFull):
                        pass

            try:
                loop.call_soon_threadsafe(deliver)
            except RuntimeError:
                # The subscriber's event loop is already closing.
                pass

    async def subscribe(self):
        queue: asyncio.Queue = asyncio.Queue(maxsize=32)
        subscriber = (asyncio.get_running_loop(), queue)
        with self._lock:
            self._subscribers.add(subscriber)
            history = tuple(self._history)
        try:
            for item in history:
                yield item
            while True:
                yield await queue.get()
        finally:
            with self._lock:
                self._subscribers.discard(subscriber)


def encode_sse(message: dict) -> str:
    return f"event: {message['event']}\ndata: {json.dumps(message['data'], ensure_ascii=False)}\n\n"
