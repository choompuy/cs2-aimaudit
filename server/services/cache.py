"""Thread-safe TTL/LRU caches and a bounded cache for parsed Demo objects."""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Generic, TypeVar
from collections.abc import Callable

K = TypeVar("K")
V = TypeVar("V")


class TTLCache(Generic[K, V]):
    """Small process-local TTL/LRU cache; expired entries are removed on access."""

    def __init__(self, maxsize: int = 128, ttl: float = 2.0, clock: Callable[[], float] = time.monotonic):
        if maxsize < 1 or ttl <= 0:
            raise ValueError("maxsize and ttl must be positive")
        self.maxsize = maxsize
        self.ttl = ttl
        self._clock = clock
        self._lock = threading.RLock()
        self._items: OrderedDict[K, tuple[float, V]] = OrderedDict()

    def get(self, key: K, default=None):
        now = self._clock()
        with self._lock:
            item = self._items.get(key)
            if item is None:
                return default
            expires, value = item
            if expires <= now:
                del self._items[key]
                return default
            self._items.move_to_end(key)
            return value

    def set(self, key: K, value: V) -> None:
        with self._lock:
            self._items[key] = (self._clock() + self.ttl, value)
            self._items.move_to_end(key)
            while len(self._items) > self.maxsize:
                self._items.popitem(last=False)

    def get_or_create(self, key: K, factory: Callable[[], V]) -> V:
        marker = object()
        cached = self.get(key, marker)
        if cached is not marker:
            return cached
        value = factory()
        self.set(key, value)
        return value

    def clear(self) -> None:
        with self._lock:
            self._items.clear()


class DemoLRU:
    """LRU for parsed demos, keyed by a library ID plus file stat signature.

    The caller supplies a library ID, never a filesystem path. A two-worker pool avoids
    blocking the request loop during parsing; concurrent requests for one demo share a
    Future. Three parsed Demo instances are retained by default.
    """

    def __init__(self, maxsize: int = 3, workers: int = 2):
        if maxsize < 1 or workers < 1:
            raise ValueError("maxsize and workers must be positive")
        self.maxsize = maxsize
        self._lock = threading.RLock()
        self._cache: OrderedDict[tuple, object] = OrderedDict()
        self._inflight: dict[tuple, Future] = {}
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="aimaudit-demo")
        self._closed = False

    @staticmethod
    def _load(path: str, tag: str):
        import core
        from core.loader import load_demo_cached

        demo, _from_cache = load_demo_cached(core.decompressed_demo(path, tag=tag))
        return demo

    @staticmethod
    def _locate(demo_id: str) -> tuple[str, tuple]:
        """The demo file of a library ID and the key that changes when the file does."""
        import os
        import store

        entry = store.get_demo(str(demo_id))
        if entry is None:
            raise KeyError("demo_id is not in the library")
        path = store.demo_path(entry)
        try:
            stat = os.stat(path)
        except OSError as exc:
            raise FileNotFoundError("The library demo is missing") from exc
        return path, (str(demo_id), stat.st_size, stat.st_mtime_ns)

    def revision(self, demo_id: str) -> tuple:
        return self._locate(demo_id)[1]

    def submit(self, demo_id: str) -> Future:
        path, key = self._locate(demo_id)
        with self._lock:
            if self._closed:
                raise RuntimeError("DemoLRU is closed")
            cached = self._cache.get(key)
            if cached is not None:
                self._cache.move_to_end(key)
                done: Future = Future()
                done.set_result(cached)
                return done
            pending = self._inflight.get(key)
            if pending is not None:
                return pending
            future = self._pool.submit(self._load, path, str(demo_id)[:8])
            self._inflight[key] = future
            future.add_done_callback(lambda result, cache_key=key: self._remember(cache_key, result))
            return future

    def _remember(self, key: tuple, future: Future) -> None:
        with self._lock:
            self._inflight.pop(key, None)
            if future.cancelled() or future.exception() is not None:
                return
            self._cache[key] = future.result()
            self._cache.move_to_end(key)
            while len(self._cache) > self.maxsize:
                self._cache.popitem(last=False)

    def close(self, wait: bool = True) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
        self._pool.shutdown(wait=wait, cancel_futures=True)
