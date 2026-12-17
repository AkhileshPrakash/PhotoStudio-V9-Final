"""Thread-safe byte-bounded LRU cache for thumbnails and scaled pixmaps."""
from __future__ import annotations

import threading
from collections import OrderedDict
from dataclasses import dataclass
from typing import Generic, TypeVar, Optional

K = TypeVar("K")
V = TypeVar("V")


@dataclass(frozen=True)
class CacheStats:
    entries: int
    current_bytes: int
    max_bytes: int
    hits: int
    misses: int
    evictions: int

    @property
    def hit_rate(self) -> float:
        total = self.hits + self.misses
        return (self.hits / total) if total else 0.0


class ByteBoundedLRUCache(Generic[K, V]):
    """In-memory LRU cache bounded strictly by estimated byte footprint."""

    def __init__(self, max_bytes: int = 256 * 1024 * 1024) -> None:
        if max_bytes <= 0:
            raise ValueError("max_bytes must be positive")
        self._max_bytes = max_bytes
        self._current_bytes = 0
        self._store: OrderedDict[K, tuple[V, int]] = OrderedDict()
        self._lock = threading.RLock()
        self._hits = 0
        self._misses = 0
        self._evictions = 0

    @property
    def max_bytes(self) -> int:
        return self._max_bytes

    def set_max_bytes(self, max_bytes: int) -> None:
        if max_bytes <= 0:
            raise ValueError("max_bytes must be positive")
        with self._lock:
            self._max_bytes = max_bytes
            self._evict_if_needed()

    def get(self, key: K) -> Optional[V]:
        with self._lock:
            item = self._store.get(key)
            if item is None:
                self._misses += 1
                return None
            self._store.move_to_end(key)
            self._hits += 1
            return item[0]

    def put(self, key: K, value: V, size_bytes: int) -> None:
        size_bytes = max(1, int(size_bytes))
        with self._lock:
            if key in self._store:
                _, old_size = self._store.pop(key)
                self._current_bytes -= old_size
            if size_bytes > self._max_bytes:
                return
            self._store[key] = (value, size_bytes)
            self._current_bytes += size_bytes
            self._evict_if_needed()

    def invalidate(self, key: K) -> bool:
        with self._lock:
            removed = self._store.pop(key, None)
            if removed is None:
                return False
            self._current_bytes -= removed[1]
            return True

    def clear(self) -> None:
        with self._lock:
            self._store.clear()
            self._current_bytes = 0

    def stats(self) -> CacheStats:
        with self._lock:
            return CacheStats(
                entries=len(self._store),
                current_bytes=self._current_bytes,
                max_bytes=self._max_bytes,
                hits=self._hits,
                misses=self._misses,
                evictions=self._evictions,
            )

    def _evict_if_needed(self) -> None:
        while self._current_bytes > self._max_bytes and self._store:
            _, (_, evicted_size) = self._store.popitem(last=False)
            self._current_bytes -= evicted_size
            self._evictions += 1
