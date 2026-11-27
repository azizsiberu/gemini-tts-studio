from __future__ import annotations

import logging
from dataclasses import dataclass, field

from app.audio import concat_pcm, duration_seconds, encode_audio, silence
from app.cache import AudioCache
from app.chunker import Chunk, chunk_text
from app.config import Settings
from app.db import Database
from app.errors import APIError
from app.gemini_client import (
    GeminiNotConfigured,
    GeminiTTSClient,
    SpeechRequest,
    SpeechTurn,
    UpstreamFailure,
    UpstreamTimeoutError,
)
from app.modes import (
    CUSTOM_STYLE_LIMIT,
    ContentMode,
    ModeStore,
    compose_style,
    effective_expression,
)
from app.normalizer import normalize_text
from app.normalizer.lexicon import Lexicon
from app.pauses import apply_pauses
from app.presets import EXPRESSIONS, Preset, is_designed, is_prebuilt
from app.ratelimit import RateLimiter
from app.security import text_fingerprint
from app.timeutil import iso_wib, seconds_until_midnight, start_of_day_iso

logger = logging.getLogger("studio")

FORMATS = {"wav", "mp3", "ogg", "wav_8k_mulaw"}
SAMPLE_RATES = {8000, 16000, 24000}


@dataclass
class TurnIn:
    speaker: str
    text: str


@dataclass
class TTSJob:
    text: str | None = None
    turns: list[TurnIn] | None = None
    mode: str | None = None
    voice: str | None = None
    voices: list[str] | None = None
    expression: str | None = None
    style: str | None = None
    voice_name: str | None = None
    model: str | None = None
    format: str = "wav"
    normalize: bool | dict | None = None
    sample_rate: int | None = None


@dataclass
class Actor:
    kind: str
    key_id: int | None = None
    rpm: int | None = None
    quota: int | None = None
    prefix: str = ""


@dataclass
class TTSResult:
    request_id: str
    audio: bytes
    mime: str
    format: str
    duration_s: float
    chars: int
    chunks: int
    cached: bool
    model: str
    voice: str
    mode: str | None
    expression: str | None
    style_used: str
    normalized_text: str
    warnings: list[str] = field(default_factory=list)
    quota_remaining: int | None = None


class TTSService:
    def __init__(
        self,
        settings: Settings,
        db: Database,
        presets: dict[str, Preset],
        modes: ModeStore,
        lexicon: Lexicon,
        cache: AudioCache,
        gemini: GeminiTTSClient,
        limiter: RateLimiter,
    ) -> None:
        self.settings = settings
        self.db = db
        self.presets = presets
        self.modes = modes
        self.lexicon = lexicon
        self.cache = cache
        self.gemini = gemini
        self.limiter = limiter

    def synthesize(self, job: TTSJob, actor: Actor, request_id: str) -> TTSResult:
        mode = self._mode(job.mode)
        custom = (job.style or "").strip()
        if len(custom) > CUSTOM_STYLE_LIMIT:
            raise APIError(400, "invalid_request", "Style melebihi 300 karakter.")
        if job.format not in FORMATS:
            raise APIError(400, "invalid_request", "Format audio tidak dikenal.")
        sample_rate = job.sample_rate or 24000
        if sample_rate not in SAMPLE_RATES:
            raise APIError(400, "invalid_request", "Sample rate harus 8000, 16000, atau 24000.")
        expression_id = self._expression(job.expression, mode, custom)
        model = self._model(job.model, mode)
        turns = self._resolve_turns(job, mode)
        source_text, char_count = self._source(job, turns)
        self._check_length(char_count, mode)
        if actor.kind == "key":
            self._rate_limit(actor)

        if turns is not None:
            prepared, warnings, style_used, voice_label = self._prepare_turns(
                turns, job, mode, expression_id, custom
            )
            normalized = "\n".join(f"{item.speaker}: {item.text}" for item in prepared)
            voice_key = "+".join(dict.fromkeys(item.voice for item in prepared))
        else:
            paused = apply_pauses(source_text, mode.pause_rules if mode else [])
            normalized, warnings = self._normalize(paused, mode, job.normalize)
            preset, gemini_voice, voice_label = self._single_voice(job, mode)
            base = None if job.voice_name else (preset.base_style if preset else None)
            expr_style = EXPRESSIONS[expression_id]["style"] if expression_id else None
            style_used = compose_style(base, mode.style if mode else None, expr_style, custom or None)
            prepared = None
            voice_key = gemini_voice

        cache_key = self.cache.make_key(
            normalized_text=normalized,
            voice=voice_key,
            style=style_used,
            model=model,
            fmt=job.format,
            sample_rate=sample_rate,
        )
        cached_audio = self.cache.get(cache_key)
        cached = cached_audio is not None
        if cached_audio is None:
            self._quota_and_cost(actor, char_count, model, kind="tts")
            try:
                pcm, chunk_count = self._render(
                    prepared=prepared,
                    normalized=normalized,
                    style_used=style_used,
                    voice_key=voice_key,
                    mode=mode,
                    model=model,
                    sample_rate=sample_rate,
                )
            except GeminiNotConfigured as exc:
                raise APIError(
                    503,
                    "gemini_not_configured",
                    "Gemini API key belum terpasang di server.",
                ) from exc
            except UpstreamTimeoutError as exc:
                self._log(actor, request_id, "tts", 0, 0, model, voice_label, mode, job.format, False, "error", 0, 0, source_text)
                raise APIError(504, "upstream_timeout", "Gemini tidak merespons tepat waktu.") from exc
            except UpstreamFailure as exc:
                self._log(actor, request_id, "tts", 0, 0, model, voice_label, mode, job.format, False, "error", 0, 0, source_text)
                raise APIError(502, "upstream_error", "Gemini gagal memproses permintaan ini.") from exc
            except RuntimeError as exc:
                raise APIError(502, "upstream_error", "Gagal mengonversi audio.") from exc
            try:
                audio, mime = encode_audio(pcm, sample_rate, job.format)
            except RuntimeError as exc:
                raise APIError(502, "upstream_error", "Gagal mengonversi audio.") from exc
            self.cache.put(cache_key, audio)
            duration = duration_seconds(pcm, sample_rate)
        else:
            audio = cached_audio
            mime = _mime(job.format)
            chunk_count = 1
            duration = 0.0
            pcm = b""

        cost = 0.0 if cached else self._estimate(char_count, model)
        self._log(
            actor,
            request_id,
            "tts",
            char_count,
            chunk_count,
            model,
            voice_label,
            mode,
            job.format,
            cached,
            "ok",
            duration,
            cost,
            source_text,
        )
        self._warn_cost()
        remaining = self._remaining(actor, "tts")
        return TTSResult(
            request_id=request_id,
            audio=audio,
            mime=mime,
            format=job.format,
            duration_s=duration,
            chars=char_count,
            chunks=chunk_count,
            cached=cached,
            model=model,
            voice=voice_label,
            mode=mode.id if mode else None,
            expression=expression_id,
            style_used=style_used,
            normalized_text=normalized,
            warnings=warnings,
            quota_remaining=remaining,
        )

    def _render(self, prepared, normalized, style_used, voice_key, mode, model, sample_rate):
        if prepared is not None:
            groups = _group_turns(prepared, self.settings.chunk_max_chars)
            pieces: list[bytes] = []
            for index, group in enumerate(groups):
                result = self.gemini.synthesize_pcm(
                    SpeechRequest(
                        model=model,
                        sample_rate=sample_rate,
                        turns=[
                            SpeechTurn(item.speaker, item.text, item.style, item.voice) for item in group
                        ],
                    )
                )
                pieces.append(result.pcm)
                if index < len(groups) - 1:
                    gap = mode.paragraph_gap_ms if mode else 250
                    pieces.append(silence(gap, sample_rate))
            return concat_pcm(pieces), len(groups)

        chunks = chunk_text(
            normalized,
            strategy=mode.chunk_by if mode else "sentence",
            max_chars=self.settings.chunk_max_chars,
            chunk_gap_ms=self.settings.chunk_gap_ms,
            paragraph_gap_ms=mode.paragraph_gap_ms if mode else 0,
            chapter_gap_ms=mode.chapter_gap_ms if mode else 0,
        )
        if not chunks:
            raise APIError(400, "invalid_request", "Teks kosong.")
        pcms = _map_chunks(
            chunks,
            self.settings.chunk_concurrency,
            lambda chunk: self.gemini.synthesize_pcm(
                SpeechRequest(
                    model=model,
                    sample_rate=sample_rate,
                    text=chunk.text,
                    style=style_used,
                    voice=voice_key,
                )
            ).pcm,
        )
        parts: list[bytes] = []
        for chunk, pcm in zip(chunks, pcms, strict=True):
            parts.append(pcm)
            if chunk.gap_after_ms:
                parts.append(silence(chunk.gap_after_ms, sample_rate))
        return concat_pcm(parts), len(chunks)

    def _mode(self, mode_id: str | None) -> ContentMode | None:
        chosen = (mode_id or self.settings.default_mode or "").strip()
        if not chosen:
            return None
        mode = self.modes.get(chosen)
        if mode is None or not mode.active:
            raise APIError(400, "invalid_mode", "Mode tidak dikenal atau nonaktif.")
        return mode

    def _expression(self, requested, mode, custom) -> str | None:
        if requested and requested not in EXPRESSIONS:
            raise APIError(400, "invalid_request", "Ekspresi tidak dikenal.")
        return effective_expression(requested, mode, custom)

    def _model(self, requested: str | None, mode: ContentMode | None) -> str:
        if requested:
            model = requested
        elif mode and mode.recommended_model in self.settings.allowed_model_list:
            model = mode.recommended_model
        else:
            model = self.settings.gemini_tts_model
        if model not in self.settings.allowed_model_list:
            raise APIError(400, "invalid_request", "Model tidak diizinkan.")
        return model

    def _source(self, job: TTSJob, turns: list | None) -> tuple[str, int]:
        if turns is not None:
            text = "\n".join(f"{item.speaker}: {item.text}" for item in turns)
            return text, sum(len(item.text) for item in turns)
        text = (job.text or "").strip()
        if not text:
            raise APIError(400, "invalid_request", "Teks kosong.")
        return text, len(text)

    def _check_length(self, count: int, mode: ContentMode | None) -> None:
        limit = self.settings.max_text_chars
        if mode and mode.id == "audiobook":
            limit = self.settings.mode_max_text_chars_audiobook
        elif mode and mode.max_text_chars:
            limit = int(mode.max_text_chars)
        if count > limit:
            raise APIError(413, "text_too_long", f"Teks melebihi batas {limit} karakter.")

    def _rate_limit(self, actor: Actor) -> None:
        rpm = actor.rpm if actor.rpm is not None else self.settings.rate_limit_rpm
        allowed, retry = self.limiter.check(actor.key_id or 0, rpm)
        if not allowed:
            raise APIError(
                429,
                "rate_limited",
                "Terlalu banyak permintaan. Coba lagi beberapa detik lagi.",
                {"Retry-After": str(retry)},
            )

    def _quota_and_cost(self, actor: Actor, chars: int, model: str, kind: str) -> None:
        if actor.kind != "key" or actor.key_id is None:
            self._global_cost(chars, model)
            return
        limit = actor.quota if actor.quota is not None else self.settings.quota_chars_per_day
        if kind == "script":
            limit = self.settings.quota_script_chars_per_day
        used = _used_chars(self.db, actor.key_id, kind)
        if used + chars > limit:
            message = (
                "Kuota harian Script Helper untuk key ini habis. Reset pukul 00.00 WIB."
                if kind == "script"
                else "Kuota harian key ini habis. Reset pukul 00.00 WIB."
            )
            raise APIError(
                429,
                "quota_exceeded",
                message,
                {"Retry-After": str(seconds_until_midnight())},
            )
        self._global_cost(chars, model)

    def _global_cost(self, chars: int, model: str) -> None:
        limit = self.settings.global_daily_cost_limit_usd
        if limit is None:
            return
        estimate = self._estimate(chars, model)
        if _used_cost(self.db) + estimate > limit:
            raise APIError(
                429,
                "cost_limit_reached",
                "Batas biaya harian global tercapai.",
                {"Retry-After": str(seconds_until_midnight())},
            )

    def _estimate(self, chars: int, model: str) -> float:
        rate = self.settings.cost_table.get(model, 0.0)
        return round(chars / 1_000_000 * rate, 6)

    def _remaining(self, actor: Actor, kind: str) -> int | None:
        if actor.kind != "key" or actor.key_id is None:
            return None
        if kind == "script":
            limit = self.settings.quota_script_chars_per_day
        else:
            limit = actor.quota if actor.quota is not None else self.settings.quota_chars_per_day
        return max(0, limit - _used_chars(self.db, actor.key_id, kind))

    def _normalize(self, text: str, mode: ContentMode | None, flag) -> tuple[str, list[str]]:
        enabled = True
        overlay = None
        if flag is False:
            enabled = False
        elif isinstance(flag, dict):
            overlay = flag
        profile = mode.normalizer_profile if mode else "umum"
        return normalize_text(
            text,
            profile=profile,
            mode_id=mode.id if mode else None,
            lexicon=self.lexicon,
            locale=self.settings.number_locale,
            overlay=overlay,
            enabled=enabled,
        )

    def _single_voice(self, job: TTSJob, mode: ContentMode | None):
        if job.voice_name:
            if not is_prebuilt(job.voice_name):
                raise APIError(400, "invalid_request", "voice_name harus salah satu dari 30 suara bawaan.")
            return None, job.voice_name, job.voice_name
        preset_id = job.voice or (mode.default_voice if mode else None) or "dewasa_laki"
        preset = self.presets.get(preset_id)
        if preset is None:
            raise APIError(400, "invalid_request", "Preset suara tidak dikenal.")
        return preset, preset.voice, preset.id

    def _resolve_turns(self, job: TTSJob, mode: ContentMode | None) -> list[_Prepared] | None:
        raw_turns = job.turns
        if raw_turns is None and mode and mode.multi_speaker and job.text:
            parsed = _parse_dialogue(job.text)
            if parsed:
                raw_turns = [TurnIn(speaker, text) for speaker, text in parsed]
        if not raw_turns:
            return None
        speakers: list[str] = []
        for item in raw_turns:
            if not item.speaker.strip() or not item.text.strip():
                raise APIError(400, "invalid_request", "Setiap giliran perlu nama dan teks.")
            if item.speaker not in speakers:
                speakers.append(item.speaker)
        if len(speakers) > 2:
            raise APIError(400, "too_many_speakers", "Mode ini paling banyak dua pembicara.")
        voice_ids = list(job.voices or [])
        if not voice_ids:
            if job.voice:
                voice_ids.append(job.voice)
            elif mode:
                voice_ids.append(mode.default_voice)
                if mode.default_voice_2:
                    voice_ids.append(mode.default_voice_2)
            else:
                voice_ids.append("dewasa_laki")
        if len(speakers) == 2 and len(voice_ids) < 2:
            raise APIError(400, "invalid_request", "Perlu dua suara untuk dua pembicara.")
        resolved = []
        for index, speaker in enumerate(speakers):
            preset = self.presets.get(voice_ids[index])
            if preset is None:
                raise APIError(400, "invalid_request", "Preset suara tidak dikenal.")
            if is_designed(preset.voice):
                raise APIError(
                    400,
                    "invalid_request",
                    "Suara hasil voice design belum bisa dipakai untuk multi-speaker di versi ini.",
                )
            if not is_prebuilt(preset.voice):
                raise APIError(400, "invalid_request", "Multi-speaker di versi ini hanya untuk suara bawaan.")
            resolved.append((speaker, preset))
        return [
            _Prepared(item.speaker, item.text.strip(), "", resolved[_index(speakers, item.speaker)][1])
            for item in raw_turns
        ]

    def _prepare_turns(self, prepared, job, mode, expression_id, custom):
        warnings: list[str] = []
        styles = []
        expr_style = EXPRESSIONS[expression_id]["style"] if expression_id else None
        ready = []
        for item in prepared:
            paused = apply_pauses(item.text, mode.pause_rules if mode else [])
            normalized, found = self._normalize(paused, mode, job.normalize)
            warnings.extend(found)
            style = compose_style(
                None if job.voice_name else item.preset.base_style,
                mode.style if mode else None,
                expr_style,
                custom or None,
            )
            styles.append(style)
            ready.append(
                SpeechTurn(speaker=item.speaker, text=normalized, style=style, voice=item.preset.voice)
            )
        # SpeechTurn is the runtime object. Keep preset voice label from first presets.
        voice_label = "+".join(dict.fromkeys(item.preset.id for item in prepared))
        style_used = styles[0] if len(set(styles)) == 1 else " / ".join(dict.fromkeys(styles))
        if len(style_used) > 500:
            style_used = style_used[:500].rstrip()
        return ready, _dedupe(warnings), style_used, voice_label

    def _log(
        self,
        actor,
        request_id,
        kind,
        chars,
        chunks,
        model,
        voice,
        mode,
        fmt,
        cached,
        status,
        duration,
        cost,
        source_text,
    ) -> None:
        self.db.execute(
            """
            INSERT INTO usage_log (
                key_id, ts, type, chars, chunks, model, voice, mode, format, cached,
                status, duration_s, cost_estimate_usd, request_id, text_len, text_hash
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                actor.key_id,
                iso_wib(),
                kind,
                chars,
                chunks,
                model,
                voice,
                mode.id if mode else None,
                fmt,
                int(bool(cached)),
                status,
                duration,
                cost,
                request_id,
                len(source_text or ""),
                text_fingerprint(source_text or "")[:16],
            ),
        )

    def _warn_cost(self) -> None:
        limit = self.settings.global_daily_cost_limit_usd
        if not limit:
            return
        used = _used_cost(self.db)
        if used >= 0.8 * limit:
            logger.warning(
                "pemakaian mendekati batas biaya harian",
                extra={"extra_data": {"used_usd": used, "limit_usd": limit}},
            )


@dataclass
class _Prepared:
    speaker: str
    text: str
    style: str
    preset: Preset


def _index(speakers: list[str], name: str) -> int:
    return speakers.index(name)


def _parse_dialogue(text: str) -> list[tuple[str, str]] | None:
    rows = []
    lines = [line for line in text.splitlines() if line.strip()]
    if len(lines) < 2:
        return None
    for line in lines:
        if ":" not in line:
            return None
        name, rest = line.split(":", 1)
        name = name.strip()
        rest = rest.strip()
        if not name or not rest or len(name) > 40:
            return None
        rows.append((name, rest))
    return rows


def _group_turns(turns: list[SpeechTurn], max_chars: int) -> list[list[SpeechTurn]]:
    groups: list[list[SpeechTurn]] = []
    current: list[SpeechTurn] = []
    size = 0
    for turn in turns:
        if current and size + len(turn.text) > max_chars:
            groups.append(current)
            current = []
            size = 0
        current.append(turn)
        size += len(turn.text)
    if current:
        groups.append(current)
    return groups


def _map_chunks(chunks: list[Chunk], concurrency: int, worker):
    if concurrency <= 1 or len(chunks) <= 1:
        return [worker(chunk) for chunk in chunks]
    from concurrent.futures import ThreadPoolExecutor, as_completed

    results: list = [None] * len(chunks)
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = {pool.submit(worker, chunk): index for index, chunk in enumerate(chunks)}
        try:
            for future in as_completed(futures):
                results[futures[future]] = future.result()
        except Exception:
            pool.shutdown(wait=False, cancel_futures=True)
            raise
    return results


def _used_chars(db: Database, key_id: int, kind: str) -> int:
    row = db.query_one(
        """
        SELECT COALESCE(SUM(chars), 0) AS n FROM usage_log
        WHERE key_id = ? AND type = ? AND status = 'ok' AND cached = 0 AND ts >= ?
        """,
        (key_id, kind, start_of_day_iso()),
    )
    return int(row["n"])


def _used_cost(db: Database) -> float:
    row = db.query_one(
        """
        SELECT COALESCE(SUM(cost_estimate_usd), 0) AS n FROM usage_log
        WHERE status = 'ok' AND ts >= ?
        """,
        (start_of_day_iso(),),
    )
    return float(row["n"])


def _mime(fmt: str) -> str:
    return {
        "wav": "audio/wav",
        "mp3": "audio/mpeg",
        "ogg": "audio/ogg",
        "wav_8k_mulaw": "audio/wav",
    }[fmt]


def _dedupe(items: list[str]) -> list[str]:
    seen = []
    for item in items:
        if item not in seen:
            seen.append(item)
    return seen
