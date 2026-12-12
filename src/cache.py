from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any, TypeVar

from cachetools import TTLCache

logger = logging.getLogger(__name__)
T = TypeVar("T")


class NamedTTLCache:
    """Small thread-safe wrapper around cachetools.TTLCache with hit/miss logs."""

    def __init__(self, name: str, ttl_seconds: int, maxsize: int = 256) -> None:
        self.name = name
        self._cache: TTLCache[Any, Any] = TTLCache(maxsize=maxsize, ttl=ttl_seconds)
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0

    def get_or_set(self, key: Any, factory: Callable[[], T]) -> T:
        with self._lock:
            if key in self._cache:
                self.hits += 1
                logger.info("CACHE_HIT cache=%s key=%r", self.name, key)
                return self._cache[key]
            self.misses += 1
            logger.info("CACHE_MISS cache=%s key=%r", self.name, key)
        value = factory()
        with self._lock:
            self._cache[key] = value
        return value

    def stats(self) -> dict[str, int]:
        return {"hits": self.hits, "misses": self.misses}
