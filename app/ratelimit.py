import threading
import time
from collections import defaultdict, deque


class SlidingWindowLimiter:
    """In-memory sliding window. Enough for one process."""

    def __init__(self) -> None:
        self._hits: dict[int, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key_id: int, rpm: int, now: float | None = None) -> tuple[bool, int]:
        if rpm <= 0:
            return True, 0
        moment = time.monotonic() if now is None else now
        window = 60.0
        with self._lock:
            bucket = self._hits[key_id]
            while bucket and moment - bucket[0] >= window:
                bucket.popleft()
            if len(bucket) >= rpm:
                retry = max(1, int(window - (moment - bucket[0])) + 1)
                return False, retry
            bucket.append(moment)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
