"""Thread-safe in-memory TTL cache for cohort analytics."""

import threading
import time
from typing import Any


class TTLCache:
    """Simple thread-safe TTL key-value cache with prefix invalidation."""

    def __init__(self, default_ttl_seconds: int = 45) -> None:
        self._store: dict[str, tuple[float, Any]] = {}
        self._lock = threading.RLock()
        self._default_ttl = default_ttl_seconds

    def get(self, key: str) -> Any | None:
        """Return cached value if present and unexpired, else None."""
        now = time.monotonic()
        with self._lock:
            item = self._store.get(key)
            if item is None:
                return None
            expires_at, value = item
            if now >= expires_at:
                self._store.pop(key, None)
                return None
            return value

    def set(self, key: str, value: Any, ttl_seconds: int | None = None) -> None:
        """Store a value with a time-to-live."""
        ttl = ttl_seconds if ttl_seconds is not None else self._default_ttl
        with self._lock:
            self._store[key] = (time.monotonic() + ttl, value)

    def invalidate_prefix(self, prefix: str) -> None:
        """Remove all cached entries whose keys start with prefix."""
        with self._lock:
            keys = [k for k in self._store if k.startswith(prefix)]
            for key in keys:
                self._store.pop(key, None)

    def clear(self) -> None:
        """Clear all entries from the cache."""
        with self._lock:
            self._store.clear()


analytics_cache = TTLCache()
