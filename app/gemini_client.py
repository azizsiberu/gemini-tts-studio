import base64
import json
import logging
import random
import re
import time
from collections.abc import Callable
from typing import TypeVar

from app.audio import mock_pcm
from app.config import Settings
from app.errors import APIError, FatalUpstream, RetryableUpstream
from app.gemini_queue import GeminiQueue, current_gemini_key

log = logging.getLogger("app.gemini")
T = TypeVar("T")
_DELAY_KEYS = {"retrydelay", "retry_delay"}
_RETRY_TEXT = re.compile(
    r"(?:retry[\s_-]*delay|retry\sin|try again in)\s*[:=]?\s*([0-9]+(?:\.[0-9]+)?)s",
    re.IGNORECASE,
)

Transport = Callable[[dict], bytes]
TextTransport = Callable[[str, str], str]


class GeminiTTSClient:
    """Interactions API client. Style stays in speech_metadata, audio is audio/l16."""

    def __init__(
        self,
        settings: Settings,
        transport: Transport | None = None,
        text_transport: TextTransport | None = None,
        sleeper: Callable[[float], None] | None = None,
        rng: Callable[[], float] | None = None,
        queue: GeminiQueue | None = None,
    ) -> None:
        self.settings = settings
        self.transport = transport
        self.text_transport = text_transport
        self.sleeper = sleeper or time.sleep
        self.rng = rng or random.random
        self.queue = queue or GeminiQueue(settings)
        self._sdk = None

    def synthesize(
        self,
        *,
        model: str,
        text: str,
        style: str,
        voice: str,
        sample_rate: int,
    ) -> bytes:
        if self.transport is None and self.settings.gemini_mock:
            return mock_pcm(text, sample_rate)
        payload = {
            "model": model,
            "input": [
                {
                    "type": "user_input",
                    "content": [
                        {
                            "type": "text",
                            "text": text,
                            "annotations": [
                                {"type": "speech_metadata", "style": style},
                            ],
                        }
                    ],
                }
            ],
            "response_format": {
                "type": "audio",
                "mime_type": "audio/l16",
                "sample_rate": sample_rate,
            },
            "generation_config": {"speech_config": [{"voice": voice}]},
        }
        return self._call_with_retry(lambda: self._once(payload, text, sample_rate))

    def synthesize_turns(
        self,
        *,
        model: str,
        turns: list[dict],
        sample_rate: int,
    ) -> bytes:
        joined = " ".join(turn["text"] for turn in turns)
        if self.transport is None and self.settings.gemini_mock:
            return mock_pcm(joined, sample_rate)
        content = []
        speakers = []
        seen: set[str] = set()
        for turn in turns:
            content.append(
                {
                    "type": "text",
                    "text": turn["text"],
                    "annotations": [
                        {
                            "type": "speech_metadata",
                            "speaker": turn["speaker"],
                            "style": turn["style"],
                        }
                    ],
                }
            )
            if turn["speaker"] not in seen:
                seen.add(turn["speaker"])
                speakers.append({"speaker": turn["speaker"], "voice": turn["voice"]})
        payload = {
            "model": model,
            "input": [{"type": "user_input", "content": content}],
            "response_format": {
                "type": "audio",
                "mime_type": "audio/l16",
                "sample_rate": sample_rate,
            },
            "generation_config": {"speech_config": {"speakers": speakers}},
        }
        return self._call_with_retry(lambda: self._once(payload, joined, sample_rate))

    def rewrite_script(self, source: str, instructions: str, model: str) -> str:
        if self.settings.gemini_mock and self.text_transport is None:
            cleaned = source.strip()
            if cleaned:
                cleaned = cleaned[0].upper() + cleaned[1:]
            return cleaned
        return self._call_with_retry(lambda: self._text_once(source, instructions, model))

    def _text_once(self, source: str, instructions: str, model: str) -> str:
        if self.text_transport is not None:
            try:
                text = self.text_transport(source, instructions)
            except RetryableUpstream:
                raise
            except FatalUpstream:
                raise
            except TimeoutError as exc:
                raise RetryableUpstream(timeout=True, message="timeout") from exc
            except Exception as exc:  # noqa: BLE001
                self._raise_mapped(exc)
            if not isinstance(text, str) or not text.strip():
                raise FatalUpstream(None, "Model teks tidak mengembalikan naskah")
            return text
        if not self.settings.gemini_configured():
            raise FatalUpstream(None, "Gemini API Key belum terpasang")
        client = self._sdk_client()
        try:
            interaction = client.interactions.create(
                model=model,
                input=instructions,
                timeout=self.settings.gemini_timeout_s,
                api_version="v1beta",
            )
        except Exception as exc:  # noqa: BLE001
            self._raise_mapped(exc)
        text = getattr(interaction, "output_text", None) or ""
        if not text:
            raise FatalUpstream(None, "Model teks tidak mengembalikan naskah")
        return text

    def _call_with_retry(self, operation: Callable[[], T]) -> T:
        key = current_gemini_key()
        allowed = max(1, self.settings.gemini_max_retries + 1)
        total_wait = 0.0
        last: RetryableUpstream | None = None
        for attempt in range(allowed):
            try:
                waited = self.queue.acquire(key)
            except APIError:
                self._log_outcome(key, total_wait, attempt, "rejected")
                raise
            total_wait += waited
            delay: float | None = None
            try:
                try:
                    result = operation()
                except RetryableUpstream as exc:
                    last = exc
                    label = _status_label(exc)
                    if attempt >= allowed - 1:
                        self._log_outcome(key, total_wait, attempt + 1, label)
                        raise
                    self.queue.note_retry()
                    delay = self._backoff(exc, attempt)
                    log.info(
                        "gemini_retry key=%s attempt=%s status=%s backoff_s=%.2f",
                        key,
                        attempt + 1,
                        label,
                        delay,
                    )
                except FatalUpstream:
                    self._log_outcome(key, total_wait, attempt + 1, "fatal")
                    raise
                else:
                    self._log_outcome(key, total_wait, attempt + 1, "ok")
                    return result
            finally:
                self.queue.release(key)
            if delay is not None:
                self.sleeper(delay)
        assert last is not None
        raise last

    def _backoff(self, exc: RetryableUpstream, attempt: int) -> float:
        if exc.retry_after is not None and exc.retry_after > 0:
            return float(exc.retry_after)
        return float(2**attempt) + (self.rng() * 0.25)

    def _log_outcome(self, key: str, wait_s: float, attempts: int, status: str) -> None:
        log.info(
            "gemini_call key=%s wait_ms=%s attempts=%s status=%s",
            key,
            int(wait_s * 1000),
            attempts,
            status,
        )

    def _once(self, payload: dict, fallback_text: str, sample_rate: int) -> bytes:
        if self.transport is not None:
            try:
                data = self.transport(payload)
            except RetryableUpstream:
                raise
            except FatalUpstream:
                raise
            except TimeoutError as exc:
                raise RetryableUpstream(timeout=True, message=str(exc)) from exc
            except Exception as exc:  # noqa: BLE001
                self._raise_mapped(exc)
            if not isinstance(data, (bytes, bytearray)) or not data:
                raise FatalUpstream(None, "Gemini tidak mengembalikan audio")
            return bytes(data)
        if self.settings.gemini_mock:
            return mock_pcm(fallback_text, sample_rate)
        if not self.settings.gemini_configured():
            raise FatalUpstream(503, "Gemini API Key belum terpasang")
        return self._sdk_call(payload)

    def _sdk_call(self, payload: dict) -> bytes:
        client = self._sdk_client()
        try:
            interaction = client.interactions.create(
                model=payload["model"],
                input=payload["input"],
                response_format=payload["response_format"],
                generation_config=payload["generation_config"],
                timeout=self.settings.gemini_timeout_s,
                api_version="v1beta",
            )
        except Exception as exc:  # noqa: BLE001
            self._raise_mapped(exc)
        audio = getattr(interaction, "output_audio", None)
        data = getattr(audio, "data", None) if audio is not None else None
        if not data:
            raise FatalUpstream(None, "Gemini tidak mengembalikan audio")
        if isinstance(data, str):
            return base64.b64decode(data)
        return bytes(data)

    def _sdk_client(self):
        if self._sdk is not None:
            return self._sdk
        from google import genai

        self._sdk = genai.Client(
            api_key=self.settings.resolved_gemini_key(),
            http_options={
                "api_version": "v1beta",
                "timeout": int(self.settings.gemini_timeout_s * 1000),
                "retry_options": {"attempts": 1},
            },
        )
        return self._sdk

    def _raise_mapped(self, exc: Exception) -> None:
        if isinstance(exc, (RetryableUpstream, FatalUpstream)):
            raise exc
        name = type(exc).__name__.lower()
        status_i = _exception_status(exc)
        if status_i is None and (isinstance(exc, TimeoutError) or "timeout" in name):
            raise RetryableUpstream(timeout=True, message="timeout") from exc
        retry_after = _retry_after(exc)
        message = str(getattr(exc, "message", None) or exc)
        daily = _is_daily_quota(exc, message)
        if status_i is None and _is_resource_exhausted(exc, message):
            status_i = 429
        if status_i in {408, 429, 500, 502, 503, 504}:
            raise RetryableUpstream(
                status_i,
                retry_after=retry_after,
                message=message,
                daily_quota=daily and status_i == 429,
            ) from exc
        if status_i is None and "server" in name:
            raise RetryableUpstream(503, message=message) from exc
        raise FatalUpstream(status_i, message or "Gemini menolak permintaan") from exc


def _as_status(value) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value if 100 <= value <= 599 else None
    if isinstance(value, str) and value.strip().isdigit():
        number = int(value.strip())
        return number if 100 <= number <= 599 else None
    return None


def _exception_status(exc: BaseException | None, depth: int = 0) -> int | None:
    """HTTP status from classic ClientError.code or interactions status_code."""
    if depth > 3 or exc is None:
        return None
    for attr in ("code", "status_code"):
        found = _as_status(getattr(exc, attr, None))
        if found is not None:
            return found
    response = getattr(exc, "response", None)
    if response is not None:
        found = _as_status(getattr(response, "status_code", None))
        if found is not None:
            return found
    for attr in ("body", "details", "response_json"):
        found = _status_in_payload(getattr(exc, attr, None))
        if found is not None:
            return found
    cause = exc.__cause__
    if cause is not None and cause is not exc:
        return _exception_status(cause, depth + 1)
    return None


def _status_in_payload(value, depth: int = 0) -> int | None:
    if depth > 4 or value is None:
        return None
    if isinstance(value, dict):
        for key in ("code", "status_code"):
            found = _as_status(value.get(key))
            if found is not None:
                return found
        status = value.get("status")
        if isinstance(status, str) and status.strip().upper() == "RESOURCE_EXHAUSTED":
            return 429
        for item in value.values():
            found = _status_in_payload(item, depth + 1)
            if found is not None:
                return found
        return None
    if isinstance(value, (list, tuple)):
        for item in value:
            found = _status_in_payload(item, depth + 1)
            if found is not None:
                return found
    return None


def _is_resource_exhausted(exc: BaseException, message: str) -> bool:
    status = getattr(exc, "status", None)
    if isinstance(status, str) and status.strip().upper() == "RESOURCE_EXHAUSTED":
        return True
    blob = f"{message} {type(exc).__name__}".upper()
    if "RESOURCE_EXHAUSTED" in blob or type(exc).__name__ == "RateLimitError":
        return True
    for attr in ("body", "details", "response_json"):
        found = _status_in_payload(getattr(exc, attr, None))
        if found == 429:
            return True
    return False


def _is_daily_quota(exc: BaseException, message: str) -> bool:
    parts = [message]
    for attr in ("body", "details", "response_json"):
        value = getattr(exc, attr, None)
        if value is None:
            continue
        try:
            parts.append(json.dumps(value, default=str)[:4000])
        except TypeError:
            parts.append(str(value)[:4000])
    blob = " ".join(parts).lower()
    compact = blob.replace("_", "").replace("-", "").replace(" ", "")
    if "perday" in compact or "dailyquota" in compact:
        return True
    return "exceeded your current quota" in blob


def _status_label(exc: RetryableUpstream) -> str:
    if exc.timeout:
        return "timeout"
    if exc.status is None:
        return "error"
    return str(exc.status)


def _retry_after(exc: Exception) -> float | None:
    header = _header_retry_after(exc)
    if header is not None and header > 0:
        return header
    for attr in ("details", "response_json", "body", "error"):
        if hasattr(exc, attr):
            found = _find_retry_delay(getattr(exc, attr))
            if found is not None:
                return found
    response = getattr(exc, "response", None)
    body = getattr(response, "json", None) if response is not None else None
    if isinstance(body, dict):
        found = _find_retry_delay(body)
        if found is not None:
            return found
    message = getattr(exc, "message", None)
    text = message if isinstance(message, str) and message else ""
    match = _RETRY_TEXT.search(text)
    if not match:
        return None
    return _parse_delay(match.group(1) + "s")


def _header_retry_after(exc: Exception) -> float | None:
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None) if response is not None else None
    if not headers or not hasattr(headers, "get"):
        return None
    raw = headers.get("retry-after") or headers.get("Retry-After")
    if raw is None:
        return None
    return _parse_delay(raw)


def _find_retry_delay(value, depth: int = 0) -> float | None:
    if depth > 5 or value is None:
        return None
    if isinstance(value, dict):
        for key, item in value.items():
            normalized = str(key).replace("-", "_").lower()
            if normalized in _DELAY_KEYS:
                parsed = _parse_delay(item)
                if parsed is not None:
                    return parsed
            parsed = _find_retry_delay(item, depth + 1)
            if parsed is not None:
                return parsed
        return None
    if isinstance(value, (list, tuple)):
        for item in value:
            parsed = _find_retry_delay(item, depth + 1)
            if parsed is not None:
                return parsed
    return None


def _parse_delay(value) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        seconds = float(value)
        return seconds if seconds > 0 else None
    if isinstance(value, str):
        text = value.strip().lower()
        try:
            if text.endswith("ms"):
                seconds = float(text[:-2].strip()) / 1000
            elif text.endswith("s"):
                seconds = float(text[:-1].strip())
            else:
                seconds = float(text)
        except ValueError:
            return None
        return seconds if seconds > 0 else None
    if isinstance(value, dict) and ("seconds" in value or "nanos" in value):
        try:
            seconds = float(value.get("seconds") or 0) + float(value.get("nanos") or 0) / 1_000_000_000
        except (TypeError, ValueError):
            return None
        return seconds if seconds > 0 else None
    return None
