import math
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable
from contextlib import contextmanager
from contextvars import ContextVar

from app.config import Settings
from app.errors import APIError

_gemini_key: ContextVar[str] = ContextVar("gemini_app_key", default="local")


def safe_key_label(key: str | None) -> str:
    """Label aman untuk log dan statistik. Bukan secret, bukan teks pengguna."""
    label = (key or "").strip() or "local"
    if label.startswith("AIza") or label.startswith("gtts_sess_"):
        return "redacted"
    if label.startswith("gtts_") and len(label) > 8:
        return label[:8]
    if len(label) > 32:
        return "redacted"
    return label


def current_gemini_key() -> str:
    return safe_key_label(_gemini_key.get())


@contextmanager
def bind_gemini_key(key: str):
    token = _gemini_key.set(key or "local")
    try:
        yield
    finally:
        _gemini_key.reset(token)


class _Waiter:
    def __init__(self, key: str) -> None:
        self.key = key
        self.granted = False


class _QueueWaitExceeded(Exception):
    pass


class GeminiQueue:
    """Antrean proses: konkurensi global, RPM, dan batas per app key.

    Permintaan menunggu slot. Antrean penuh atau menunggu terlalu lama
    menghasilkan HTTP 429, bukan kegagalan upstream.
    """

    def __init__(self, settings: Settings, clock: Callable[[], float] | None = None) -> None:
        self.max_concurrency = max(1, int(settings.gemini_max_concurrency))
        self.per_key = max(1, int(settings.gemini_per_key_concurrency))
        self.rpm = int(settings.gemini_rpm)
        self.queue_timeout_s = float(settings.gemini_queue_timeout_s)
        self.max_queue = max(0, int(settings.gemini_max_queue))
        self._clock = clock or time.monotonic
        self._cv = threading.Condition()
        self._in_flight = 0
        self._in_flight_by_key: dict[str, int] = defaultdict(int)
        self._waiters = 0
        self._queues: dict[str, deque[_Waiter]] = defaultdict(deque)
        self._ring: deque[str] = deque()
        self._rpm_marks: deque[float] = deque()
        self._rejects = 0
        self._retries = 0

    def stats(self) -> dict:
        with self._cv:
            per_key: dict[str, dict[str, int]] = {}
            keys = set(self._in_flight_by_key) | set(self._queues)
            for key in sorted(keys):
                inflight = self._in_flight_by_key.get(key, 0)
                queued = len(self._queues.get(key, ()))
                if inflight or queued:
                    per_key[key] = {"in_flight": inflight, "queued": queued}
            return {
                "queued": self._waiters,
                "in_flight": self._in_flight,
                "per_key": per_key,
                "rejects": self._rejects,
                "retries": self._retries,
            }

    def note_retry(self) -> None:
        with self._cv:
            self._retries += 1

    def acquire(self, key: str) -> float:
        """Block until a Gemini slot is free. Returns seconds spent queued."""
        label = safe_key_label(key)
        start = self._clock()
        with self._cv:
            now = start
            if self._waiters == 0 and self._can_admit(label, now):
                self._take_slot(label, now)
                return 0.0
            if self._waiters >= self.max_queue:
                self._rejects += 1
                raise self._busy("full", now)
            waiter = _Waiter(label)
            self._enqueue(waiter)
            self._waiters += 1
            parked = True
            try:
                while not waiter.granted:
                    now = self._clock()
                    self._grant(now)
                    if waiter.granted:
                        break
                    if now - start >= self.queue_timeout_s:
                        raise _QueueWaitExceeded()
                    remaining = self.queue_timeout_s - (now - start)
                    rpm_wait = self._seconds_until_rpm(now)
                    park_for = min(remaining, rpm_wait) if rpm_wait > 0 else remaining
                    if park_for > 0:
                        self._park(park_for)
                self._waiters -= 1
                parked = False
                return self._clock() - start
            except _QueueWaitExceeded:
                self._drop(waiter)
                parked = False
                self._rejects += 1
                raise self._busy("timeout", self._clock()) from None
            except BaseException:
                if parked:
                    self._drop(waiter)
                raise

    def release(self, key: str) -> None:
        label = safe_key_label(key)
        with self._cv:
            self._in_flight = max(0, self._in_flight - 1)
            current = self._in_flight_by_key.get(label, 0) - 1
            if current <= 0:
                self._in_flight_by_key.pop(label, None)
            else:
                self._in_flight_by_key[label] = current
            self._grant(self._clock())
            self._cv.notify_all()

    def _park(self, timeout: float) -> None:
        self._cv.wait(timeout)

    def _can_admit(self, key: str, now: float) -> bool:
        if self._in_flight >= self.max_concurrency:
            return False
        if self._in_flight_by_key.get(key, 0) >= self.per_key:
            return False
        return self._rpm_available(now)

    def _take_slot(self, key: str, now: float) -> None:
        self._in_flight += 1
        self._in_flight_by_key[key] += 1
        if self.rpm > 0:
            self._rpm_marks.append(now)

    def _enqueue(self, waiter: _Waiter) -> None:
        bucket = self._queues[waiter.key]
        bucket.append(waiter)
        if len(bucket) == 1:
            self._ring.append(waiter.key)

    def _drop(self, waiter: _Waiter) -> None:
        if waiter.granted:
            return
        bucket = self._queues.get(waiter.key)
        if not bucket:
            return
        try:
            bucket.remove(waiter)
        except ValueError:
            return
        self._waiters = max(0, self._waiters - 1)
        if bucket:
            return
        self._queues.pop(waiter.key, None)
        try:
            self._ring.remove(waiter.key)
        except ValueError:
            pass

    def _grant(self, now: float) -> None:
        if not self._ring:
            return
        scanned = 0
        ring_size = len(self._ring)
        granted = False
        while scanned < ring_size and self._in_flight < self.max_concurrency:
            if not self._rpm_available(now):
                break
            key = self._ring.popleft()
            bucket = self._queues.get(key)
            if not bucket:
                scanned += 1
                ring_size = len(self._ring)
                continue
            if self._in_flight_by_key.get(key, 0) >= self.per_key:
                self._ring.append(key)
                scanned += 1
                continue
            waiter = bucket.popleft()
            if bucket:
                self._ring.append(key)
            else:
                self._queues.pop(key, None)
            self._take_slot(key, now)
            waiter.granted = True
            granted = True
            scanned = 0
            ring_size = len(self._ring)
        if granted:
            self._cv.notify_all()

    def _expire_rpm(self, now: float) -> None:
        if self.rpm <= 0:
            return
        while self._rpm_marks and now - self._rpm_marks[0] >= 60.0:
            self._rpm_marks.popleft()

    def _rpm_available(self, now: float) -> bool:
        if self.rpm <= 0:
            return True
        self._expire_rpm(now)
        return len(self._rpm_marks) < self.rpm

    def _seconds_until_rpm(self, now: float) -> float:
        if self.rpm <= 0:
            return 0.0
        self._expire_rpm(now)
        if len(self._rpm_marks) < self.rpm:
            return 0.0
        return max(0.0, 60.0 - (now - self._rpm_marks[0]))

    def _retry_after(self, now: float) -> int:
        delay = self._seconds_until_rpm(now)
        if delay <= 0:
            delay = (60 / self.rpm) if self.rpm > 0 else 1
        return max(1, math.ceil(delay))

    def _busy(self, reason: str, now: float) -> APIError:
        retry_after = str(self._retry_after(now))
        if reason == "full":
            return APIError(
                429,
                "gemini_queue_full",
                "Antrean Gemini penuh. Coba lagi sebentar.",
                {"Retry-After": retry_after},
            )
        return APIError(
            429,
            "gemini_queue_timeout",
            "Menunggu slot Gemini terlalu lama. Coba lagi sebentar.",
            {"Retry-After": retry_after},
        )
