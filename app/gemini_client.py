import base64
import logging
import random
import time
from collections.abc import Callable

from app.audio import mock_pcm
from app.config import Settings
from app.errors import FatalUpstream, RetryableUpstream

log = logging.getLogger("app.gemini")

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
    ) -> None:
        self.settings = settings
        self.transport = transport
        self.text_transport = text_transport
        self.sleeper = sleeper or time.sleep
        self.rng = rng or random.random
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
        return self._with_retry(payload, fallback_text=text, sample_rate=sample_rate)

    def synthesize_turns(
        self,
        *,
        model: str,
        turns: list[dict],
        sample_rate: int,
    ) -> bytes:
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
        joined = " ".join(turn["text"] for turn in turns)
        return self._with_retry(payload, fallback_text=joined, sample_rate=sample_rate)

    def rewrite_script(self, source: str, instructions: str, model: str) -> str:
        if self.text_transport is not None:
            return self.text_transport(source, instructions)
        if self.settings.gemini_mock:
            cleaned = source.strip()
            if cleaned:
                cleaned = cleaned[0].upper() + cleaned[1:]
            return cleaned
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

    def _with_retry(self, payload: dict, fallback_text: str, sample_rate: int) -> bytes:
        attempts = max(1, self.settings.gemini_max_retries + 1)
        last: RetryableUpstream | None = None
        for attempt in range(attempts):
            try:
                return self._once(payload, fallback_text, sample_rate)
            except RetryableUpstream as exc:
                last = exc
                if attempt >= attempts - 1:
                    break
                delay = exc.retry_after
                if delay is None:
                    delay = float(2**attempt) + (self.rng() * 0.25)
                log.info(
                    "gemini_retry",
                    extra={"attempt": attempt + 1, "status": exc.status, "timeout": exc.timeout},
                )
                self.sleeper(delay)
            except FatalUpstream:
                raise
        assert last is not None
        raise last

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
            vertexai=False,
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
        if isinstance(exc, TimeoutError) or "timeout" in name:
            raise RetryableUpstream(timeout=True, message="timeout") from exc
        status = getattr(exc, "code", None)
        try:
            status_i = int(status) if status is not None else None
        except (TypeError, ValueError):
            status_i = None
        retry_after = _retry_after(exc)
        message = str(getattr(exc, "message", None) or exc)
        if status_i in {408, 429, 500, 502, 503, 504}:
            raise RetryableUpstream(status_i, retry_after=retry_after, message=message) from exc
        if status_i is None and "server" in name:
            raise RetryableUpstream(503, message=message) from exc
        raise FatalUpstream(status_i, message or "Gemini menolak permintaan") from exc


def _retry_after(exc: Exception) -> float | None:
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None) if response is not None else None
    if not headers:
        return None
    raw = None
    if hasattr(headers, "get"):
        raw = headers.get("retry-after") or headers.get("Retry-After")
    if raw is None:
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None
