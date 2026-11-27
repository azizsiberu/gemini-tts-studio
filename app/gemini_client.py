"""Panggilan Gemini TTS lewat Interactions API (v1beta).

Dokumen: https://ai.google.dev/gemini-api/docs/speech-generation
Teks dibaca verbatim. Gaya ada di speech_metadata.style.
Suara ada di generation_config.speech_config.
Potongan diminta sebagai audio/l16 supaya bisa digabung tanpa header.
"""

from __future__ import annotations

import base64
import math
import random
import struct
import time
from dataclasses import dataclass, field

from app.config import Settings


class GeminiNotConfigured(Exception):
    pass


class RetryableGeminiError(Exception):
    def __init__(self, status: int, retry_after: float | None = None, timeout: bool = False) -> None:
        super().__init__(f"gemini {status}")
        self.status = status
        self.retry_after = retry_after
        self.timeout = timeout


class FatalGeminiError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


class UpstreamFailure(Exception):
    pass


class UpstreamTimeoutError(Exception):
    pass


@dataclass
class SpeechTurn:
    speaker: str
    text: str
    style: str
    voice: str


@dataclass
class SpeechRequest:
    model: str
    sample_rate: int
    text: str = ""
    style: str = ""
    voice: str = ""
    turns: list[SpeechTurn] | None = None


@dataclass
class SpeechResult:
    pcm: bytes
    usage: dict | None = None


@dataclass
class GeminiTTSClient:
    settings: Settings
    transport: callable | None = None
    sleeper: callable = time.sleep
    jitter: callable = field(default=lambda: random.random() * 0.25)
    calls: int = 0

    def synthesize_pcm(self, request: SpeechRequest) -> SpeechResult:
        if (
            self.transport is None
            and not self.settings.gemini_mock
            and not self.settings.gemini_configured
        ):
            raise GeminiNotConfigured()
        attempts = max(1, self.settings.gemini_max_retries + 1)
        last_timeout = False
        for index in range(attempts):
            try:
                pcm, usage = self._once(request)
                self.calls += 1
                return SpeechResult(pcm=pcm, usage=usage)
            except FatalGeminiError as exc:
                self.calls += 1
                raise UpstreamFailure(exc.message or "Gemini menolak permintaan") from exc
            except RetryableGeminiError as exc:
                self.calls += 1
                last_timeout = exc.timeout
                if index >= attempts - 1:
                    if exc.timeout:
                        raise UpstreamTimeoutError() from exc
                    raise UpstreamFailure("Gemini gagal setelah percobaan ulang") from exc
                delay = exc.retry_after if exc.retry_after is not None else float(2**index)
                self.sleeper(max(0.0, delay + self.jitter()))
            except TimeoutError as exc:
                self.calls += 1
                last_timeout = True
                if index >= attempts - 1:
                    raise UpstreamTimeoutError() from exc
                self.sleeper(float(2**index) + self.jitter())
        if last_timeout:
            raise UpstreamTimeoutError()
        raise UpstreamFailure("Gemini gagal setelah percobaan ulang")

    def _once(self, request: SpeechRequest) -> tuple[bytes, dict | None]:
        if self.transport is not None:
            produced = self.transport(request)
            if isinstance(produced, tuple):
                return produced
            return produced, None
        if self.settings.gemini_mock:
            return _mock_pcm(request), None
        return self._sdk(request)

    def _sdk(self, request: SpeechRequest) -> tuple[bytes, dict | None]:
        from google import genai
        from google.genai._gaos.errors.genaierror import GenAiError

        client = genai.Client(
            api_key=self.settings.resolved_gemini_key(),
            http_options={"api_version": "v1beta"},
        )
        try:
            interaction = client.interactions.create(
                api_version="v1beta",
                model=request.model,
                input=_input_payload(request),
                response_format={
                    "type": "audio",
                    "mime_type": "audio/l16",
                    "sample_rate": request.sample_rate,
                },
                generation_config={"speech_config": _speech_config(request)},
                timeout=self.settings.gemini_timeout_s,
            )
        except GenAiError as exc:
            _raise_from_http(exc)
            raise
        except TimeoutError:
            raise
        except Exception as exc:
            if "timeout" in str(exc).lower() or "timed out" in str(exc).lower():
                raise TimeoutError(str(exc)) from exc
            raise RetryableGeminiError(503) from exc
        audio = getattr(interaction, "output_audio", None)
        data = getattr(audio, "data", None) if audio is not None else None
        if not data:
            raise FatalGeminiError(502, "Gemini tidak mengembalikan audio")
        pcm = base64.b64decode(data) if isinstance(data, str) else bytes(data)
        usage = _usage_dict(interaction)
        return pcm, usage


def _input_payload(request: SpeechRequest) -> list[dict]:
    if request.turns:
        content = [
            {
                "type": "text",
                "text": turn.text,
                "annotations": [
                    {
                        "type": "speech_metadata",
                        "speaker": turn.speaker,
                        "style": turn.style,
                    }
                ],
            }
            for turn in request.turns
        ]
    else:
        content = [
            {
                "type": "text",
                "text": request.text,
                "annotations": [{"type": "speech_metadata", "style": request.style}],
            }
        ]
    return [{"type": "user_input", "content": content}]


def _speech_config(request: SpeechRequest):
    if request.turns:
        seen: list[tuple[str, str]] = []
        for turn in request.turns:
            pair = (turn.speaker, turn.voice)
            if pair not in seen:
                seen.append(pair)
        return {"speakers": [{"speaker": name, "voice": voice} for name, voice in seen]}
    return [{"voice": request.voice}]


def _raise_from_http(exc: Exception) -> None:
    status = int(getattr(exc, "status_code", 500) or 500)
    headers = getattr(exc, "headers", None)
    retry_after = None
    if headers is not None:
        raw = headers.get("retry-after") or headers.get("Retry-After")
        if raw:
            try:
                retry_after = float(raw)
            except ValueError:
                retry_after = None
    if status in {429, 500, 503}:
        raise RetryableGeminiError(status, retry_after) from exc
    if status in {408, 504}:
        raise RetryableGeminiError(status, retry_after, timeout=True) from exc
    raise FatalGeminiError(status, "Gemini menolak permintaan") from exc


def _usage_dict(interaction) -> dict | None:
    usage = getattr(interaction, "usage", None) or getattr(interaction, "usage_metadata", None)
    if usage is None:
        return None
    if isinstance(usage, dict):
        return usage
    data = {}
    for name in ("input_tokens", "output_tokens", "total_tokens", "prompt_token_count"):
        if hasattr(usage, name):
            data[name] = getattr(usage, name)
    return data or None


def _mock_pcm(request: SpeechRequest) -> bytes:
    text = request.text or " ".join(turn.text for turn in request.turns or [])
    duration = min(6.0, max(0.4, len(text) * 0.04))
    rate = request.sample_rate or 24000
    count = int(rate * duration)
    freq = 196.0
    amp = 7000
    frames = bytearray()
    for index in range(count):
        second = index / rate
        envelope = 0.25 + 0.75 * abs(math.sin(2 * math.pi * 1.7 * second))
        envelope *= 0.55 + 0.45 * math.sin(2 * math.pi * 0.45 * second + 0.4)
        sample = int(amp * envelope * math.sin(2 * math.pi * freq * second))
        frames += struct.pack("<h", max(-32767, min(32767, sample)))
    return bytes(frames)
