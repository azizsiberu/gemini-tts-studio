import hashlib
import json
import time
from pathlib import Path


class AudioCache:
    def __init__(self, directory: Path, max_mb: int, ttl_days: int, enabled: bool) -> None:
        self.directory = directory
        self.max_bytes = max(1, max_mb) * 1024 * 1024
        self.ttl_s = max(1, ttl_days) * 86400
        self.enabled = enabled
        if enabled:
            self.directory.mkdir(parents=True, exist_ok=True)

    def make_key(self, parts: list[str]) -> str:
        raw = "\n".join(parts)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _paths(self, key: str) -> tuple[Path, Path]:
        folder = self.directory / key[:2]
        return folder / f"{key}.bin", folder / f"{key}.json"

    def get(self, key: str) -> tuple[bytes, dict] | None:
        if not self.enabled:
            return None
        audio_path, meta_path = self._paths(key)
        if not audio_path.is_file() or not meta_path.is_file():
            return None
        age = time.time() - audio_path.stat().st_mtime
        if age > self.ttl_s:
            self._unlink(audio_path, meta_path)
            return None
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        audio_path.touch()
        meta_path.touch()
        return audio_path.read_bytes(), meta

    def put(self, key: str, audio: bytes, meta: dict) -> None:
        if not self.enabled:
            return
        audio_path, meta_path = self._paths(key)
        audio_path.parent.mkdir(parents=True, exist_ok=True)
        audio_path.write_bytes(audio)
        meta_path.write_text(json.dumps(meta), encoding="utf-8")
        self.cleanup()

    def cleanup(self) -> None:
        if not self.enabled or not self.directory.exists():
            return
        files = []
        total = 0
        now = time.time()
        for path in self.directory.glob("*/*"):
            if not path.is_file():
                continue
            stat = path.stat()
            if now - stat.st_mtime > self.ttl_s:
                path.unlink(missing_ok=True)
                continue
            files.append((stat.st_mtime, stat.st_size, path))
            total += stat.st_size
        files.sort()
        for mtime, size, path in files:
            if total <= self.max_bytes:
                break
            path.unlink(missing_ok=True)
            total -= size
            del mtime

    @staticmethod
    def _unlink(audio: Path, meta: Path) -> None:
        audio.unlink(missing_ok=True)
        meta.unlink(missing_ok=True)
