import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self, clock=None) -> None:
        self._hits: dict[int, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._clock = clock or time.monotonic

    def check(self, key_id: int, rpm: int) -> tuple[bool, int]:
        if rpm <= 0:
            return True, 0
        now = self._clock()
        window = 60.0
        with self._lock:
            bucket = self._hits[key_id]
            while bucket and now - bucket[0] >= window:
                bucket.popleft()
            if len(bucket) >= rpm:
                retry = int(window - (now - bucket[0])) + 1
                return False, max(retry, 1)
            bucket.append(now)
            return True, 0
