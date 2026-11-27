import hashlib
import time
from pathlib import Path

from app.config import Settings


class AudioCache:
    def __init__(self, settings: Settings) -> None:
        self.enabled = settings.cache_enabled
        self.max_bytes = max(1, settings.cache_max_mb) * 1024 * 1024
        self.ttl_seconds = max(1, settings.cache_ttl_days) * 86400
        self.root = settings.cache_dir

    def make_key(
        self,
        *,
        normalized_text: str,
        voice: str,
        style: str,
        model: str,
        fmt: str,
        sample_rate: int,
    ) -> str:
        raw = "\n".join([normalized_text, voice, style, model, fmt, str(sample_rate)])
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _path(self, key: str) -> Path:
        return self.root / key[:2] / f"{key}.bin"

    def get(self, key: str) -> bytes | None:
        if not self.enabled:
            return None
        path = self._path(key)
        if not path.is_file():
            return None
        age = time.time() - path.stat().st_mtime
        if age > self.ttl_seconds:
            path.unlink(missing_ok=True)
            return None
        path.touch()
        return path.read_bytes()

    def put(self, key: str, data: bytes) -> None:
        if not self.enabled:
            return
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        self.cleanup()

    def cleanup(self) -> int:
        if not self.root.exists():
            return 0
        files = [path for path in self.root.rglob("*.bin") if path.is_file()]
        now = time.time()
        removed = 0
        kept: list[Path] = []
        for path in files:
            if now - path.stat().st_mtime > self.ttl_seconds:
                path.unlink(missing_ok=True)
                removed += 1
            else:
                kept.append(path)
        kept.sort(key=lambda item: item.stat().st_mtime)
        total = sum(path.stat().st_size for path in kept)
        while kept and total > self.max_bytes:
            oldest = kept.pop(0)
            total -= oldest.stat().st_size
            oldest.unlink(missing_ok=True)
            removed += 1
        return removed
