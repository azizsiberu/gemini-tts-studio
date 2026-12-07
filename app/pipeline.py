import logging
import re
import threading
import uuid
from dataclasses import dataclass

from app.audio import duration_seconds, join_pcm, pcm_to_wav, transcode
from app.cache import AudioCache
from app.chunker import Chunk, chunk_text
from app.config import Settings
from app.db import Database, today_start_iso
from app.errors import APIError, FatalUpstream, RetryableUpstream, retry_after_header
from app.gemini_client import GeminiTTSClient
from app.gemini_queue import bind_gemini_key, current_gemini_key
from app.modes import Mode, apply_pauses, build_style, load_modes
from app.normalizer import (
    apply_normalize_override,
    arabic_warning,
    normalize_text,
    profile_for,
)
from app.normalizer.lexicon import LexEntry, load_builtin, merge_lexicon
from app.presets import (
    EXPRESSIONS,
    Preset,
    is_designed_voice,
    is_prebuilt_voice,
    load_presets,
)
from app.security import text_fingerprint
from app.timeutil import seconds_until_pacific_midnight, seconds_until_wib_midnight

log = logging.getLogger("app.pipeline")

FORMATS = {"wav", "mp3", "ogg", "wav_8k_mulaw"}
SAMPLE_RATES = {8000, 16000, 24000}
_TURN_LINE = re.compile(r"^([^:\n]{1,40}):\s+(.+)$")


@dataclass
class SpeechPlan:
    raw_text: str
    normalized: str
    chars: int
    mode: Mode | None
    preset_id: str | None
    engine_voice: str
    expression: str | None
    style_used: str
    warnings: list[str]
    sample_rate: int
    fmt: str
    model: str
    turns: list[dict] | None
    chunks: list[Chunk]


def new_request_id() -> str:
    return "req_" + uuid.uuid4().hex[:26]


def lexicon_entries(db: Database) -> list[LexEntry]:
    custom = []
    for row in db.list_lexicon():
        custom.append(
            LexEntry(
                term=row["term"],
                replacement=row["replacement"],
                type=row["type"],
                mode_scope=row["mode_scope"] or "",
                case_sensitive=bool(row["case_sensitive"]),
                source="custom",
                id=row["id"],
            )
        )
    return merge_lexicon(load_builtin(), custom)


def _parse_turns(text: str) -> list[tuple[str, str]] | None:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) < 2:
        return None
    parsed: list[tuple[str, str]] = []
    for line in lines:
        match = _TURN_LINE.match(line)
        if not match:
            return None
        parsed.append((match.group(1).strip(), match.group(2).strip()))
    return parsed


def plan_speech(body: dict, settings: Settings, db: Database) -> SpeechPlan:
    presets = load_presets(settings)
    modes = load_modes(settings, db)
    mode_id = body.get("mode") or settings.default_mode or None
    mode: Mode | None = None
    if mode_id:
        mode = modes.get(mode_id)
        if mode is None or not mode.active:
            raise APIError(400, "invalid_mode", f"Mode '{mode_id}' tidak dikenal atau nonaktif.")

    explicit_turns = body.get("turns")
    text = body.get("text") or ""
    turns_in: list[tuple[str, str]] | None = None
    if explicit_turns:
        if not isinstance(explicit_turns, list) or not explicit_turns:
            raise APIError(400, "invalid_request", "turns harus berisi minimal satu giliran.")
        turns_in = []
        for item in explicit_turns:
            speaker = str(item.get("speaker") or "").strip()
            line = str(item.get("text") or "").strip()
            if not speaker or not line:
                raise APIError(400, "invalid_request", "Setiap giliran perlu speaker dan text.")
            turns_in.append((speaker, line))
    elif mode and mode.multi_speaker and text.strip():
        turns_in = _parse_turns(text)

    if turns_in is not None:
        speakers = []
        for speaker, _line in turns_in:
            if speaker not in speakers:
                speakers.append(speaker)
        if len(speakers) > 2:
            raise APIError(400, "too_many_speakers", "Multi speaker dibatasi 2 pembicara.")
        raw_text = "\n".join(f"{speaker}: {line}" for speaker, line in turns_in)
        chars = sum(len(line) for _speaker, line in turns_in)
    else:
        raw_text = text.strip()
        chars = len(text.strip())
        speakers = []

    if not raw_text:
        raise APIError(400, "invalid_request", "Teks kosong.")

    limit = settings.max_text_chars
    if mode and mode.max_text_chars:
        limit = mode.max_text_chars
    if chars > limit:
        raise APIError(
            413,
            "text_too_long",
            f"Teks {chars} karakter, batas mode ini {limit}.",
        )

    voice_name = (body.get("voice_name") or "").strip() or None
    if voice_name and not is_prebuilt_voice(voice_name):
        raise APIError(400, "invalid_request", "voice_name harus salah satu dari 30 suara prebuilt.")

    expression = body.get("expression")
    if expression and expression not in EXPRESSIONS:
        raise APIError(400, "invalid_request", "Ekspresi tidak dikenal.")

    explicit_style = body.get("style")
    if explicit_style is not None:
        explicit_style = str(explicit_style).strip()
        if len(explicit_style) > 300:
            raise APIError(400, "invalid_request", "Style custom maksimal 300 karakter.")
        if not explicit_style:
            explicit_style = None

    model = (body.get("model") or (mode.recommended_model if mode else None) or settings.gemini_tts_model).strip()
    if model not in settings.model_allowlist():
        raise APIError(400, "invalid_request", "Model tidak ada di ALLOWED_MODELS.")

    fmt = (body.get("format") or "wav").strip()
    if fmt not in FORMATS:
        raise APIError(400, "invalid_request", "Format harus wav, mp3, ogg, atau wav_8k_mulaw.")

    sample_rate = int(body.get("sample_rate") or 24000)
    if sample_rate not in SAMPLE_RATES:
        raise APIError(400, "invalid_request", "sample_rate harus 8000, 16000, atau 24000.")

    warnings: list[str] = []
    if arabic_warning(raw_text):
        warnings.append("arabic_script_detected")

    normalize_flag = body.get("normalize", True)
    profile = apply_normalize_override(
        profile_for(mode.normalizer_profile if mode else "umum"),
        normalize_flag,
    )
    entries = lexicon_entries(db)

    if turns_in is not None:
        voice_ids = body.get("voices") or []
        if voice_ids and len(voice_ids) < len(speakers):
            raise APIError(400, "invalid_request", "Jumlah voices kurang dari jumlah pembicara.")
        resolved_turns = []
        expr = None
        for index, (speaker, line) in enumerate(turns_in):
            speaker_idx = speakers.index(speaker)
            if voice_name and speaker_idx == 0:
                preset = None
                engine = voice_name
                preset_id = None
            else:
                chosen = None
                if voice_ids:
                    chosen = voice_ids[speaker_idx]
                elif speaker_idx == 0 and body.get("voice"):
                    chosen = body.get("voice")
                elif mode and speaker_idx == 0:
                    chosen = mode.default_voice
                elif mode and speaker_idx == 1:
                    chosen = mode.default_voice_2 or "dewasa_perempuan"
                else:
                    chosen = "dewasa_laki" if speaker_idx == 0 else "dewasa_perempuan"
                if chosen not in presets:
                    raise APIError(400, "invalid_request", f"Preset '{chosen}' tidak dikenal.")
                preset = presets[chosen]
                engine = preset.voice
                preset_id = preset.id
            if is_designed_voice(engine):
                raise APIError(
                    400,
                    "invalid_request",
                    "Suara voice design belum didukung untuk multi speaker di v1. Pakai suara prebuilt.",
                )
            if not is_prebuilt_voice(engine):
                raise APIError(400, "invalid_request", f"Suara '{engine}' bukan suara prebuilt.")
            paused = apply_pauses(line, mode)
            normalized = normalize_text(
                paused,
                profile=profile,
                entries=entries,
                mode_id=mode.id if mode else None,
                locale=settings.number_locale,
            )
            style, expr = build_style(
                preset=preset,
                mode=mode,
                expression=expression,
                explicit_style=explicit_style,
                voice_name=voice_name if index == 0 else None,
                locale=settings.style_locale,
            )
            resolved_turns.append(
                {
                    "speaker": speaker,
                    "text": normalized,
                    "style": style,
                    "voice": engine,
                    "preset_id": preset_id,
                }
            )
        style_used = resolved_turns[0]["style"]
        expression_used = expr
        normalized_all = "\n".join(
            f"{item['speaker']}: {item['text']}" for item in resolved_turns
        )
        plan_chunks = [
            Chunk(text=item["text"], gap_before_ms=0 if i == 0 else (mode.paragraph_gap_ms if mode else 250))
            for i, item in enumerate(resolved_turns)
        ]
        return SpeechPlan(
            raw_text=raw_text,
            normalized=normalized_all,
            chars=chars,
            mode=mode,
            preset_id=resolved_turns[0]["preset_id"],
            engine_voice=resolved_turns[0]["voice"],
            expression=expression_used,
            style_used=style_used,
            warnings=warnings,
            sample_rate=sample_rate,
            fmt=fmt,
            model=model,
            turns=resolved_turns,
            chunks=plan_chunks,
        )

    requested_voice = (body.get("voice") or "").strip() or None
    preset: Preset | None
    preset_id: str | None
    if voice_name:
        preset = None
        preset_id = None
        engine = voice_name
    else:
        preset_id = requested_voice or (mode.default_voice if mode else None) or "dewasa_laki"
        if preset_id not in presets:
            raise APIError(400, "invalid_request", f"Preset '{preset_id}' tidak dikenal.")
        preset = presets[preset_id]
        engine = preset.voice

    paused = apply_pauses(raw_text, mode)
    normalized = normalize_text(
        paused,
        profile=profile,
        entries=entries,
        mode_id=mode.id if mode else None,
        locale=settings.number_locale,
    )
    style_used, expression_used = build_style(
        preset=preset,
        mode=mode,
        expression=expression,
        explicit_style=explicit_style,
        voice_name=voice_name,
        locale=settings.style_locale,
    )
    chunks = chunk_text(normalized, mode, settings)
    return SpeechPlan(
        raw_text=raw_text,
        normalized=normalized,
        chars=chars,
        mode=mode,
        preset_id=preset_id,
        engine_voice=engine,
        expression=expression_used,
        style_used=style_used,
        warnings=warnings,
        sample_rate=sample_rate,
        fmt=fmt,
        model=model,
        turns=None,
        chunks=chunks,
    )


def cache_material(plan: SpeechPlan) -> list[str]:
    turn_sig = ""
    if plan.turns:
        turn_sig = "|".join(f"{item['speaker']}:{item['voice']}:{item['text']}" for item in plan.turns)
    return [
        plan.normalized,
        plan.engine_voice,
        plan.style_used,
        plan.model,
        plan.fmt,
        str(plan.sample_rate),
        plan.mode.id if plan.mode else "",
        turn_sig,
    ]


def _map_upstream(exc: Exception) -> APIError:
    if isinstance(exc, FatalUpstream):
        if exc.status == 503 and "belum terpasang" in (exc.message or ""):
            return APIError(503, "gemini_not_configured", "Gemini API Key belum terpasang.")
        return APIError(502, "upstream_error", "Gemini menolak atau gagal memproses audio.")
    if isinstance(exc, RetryableUpstream):
        if exc.timeout:
            return APIError(504, "upstream_timeout", "Gemini timeout setelah beberapa percobaan.")
        if exc.daily_quota:
            return daily_quota_error()
        return APIError(
            503,
            "upstream_unavailable",
            "Gemini sibuk setelah beberapa percobaan. Coba lagi sebentar.",
            {"Retry-After": retry_after_header(exc.retry_after)},
        )
    if isinstance(exc, RuntimeError):
        return APIError(502, "upstream_error", "Konversi audio gagal. Periksa ffmpeg.")
    return APIError(502, "upstream_error", "Gagal menyusun audio.")


def daily_quota_error() -> APIError:
    return APIError(
        429,
        "gemini_daily_quota",
        "Kuota harian Gemini untuk proyek ini habis. Coba lagi setelah reset tengah malam Pacific.",
        {"Retry-After": str(seconds_until_pacific_midnight())},
    )


def _synthesize_pcm(plan: SpeechPlan, client: GeminiTTSClient, settings: Settings) -> bytes:
    if plan.turns is not None:
        # Satu panggilan multi speaker untuk prebuilt. Kalau sangat panjang, pecah per kelompok.
        groups: list[list[dict]] = []
        current: list[dict] = []
        size = 0
        for turn in plan.turns:
            if current and size + len(turn["text"]) > settings.chunk_max_chars:
                groups.append(current)
                current = []
                size = 0
            current.append(turn)
            size += len(turn["text"])
        if current:
            groups.append(current)
        parts: list[tuple[bytes, int]] = []
        gap = plan.mode.paragraph_gap_ms if plan.mode else 250
        for index, group in enumerate(groups):
            pcm = client.synthesize_turns(
                model=plan.model,
                turns=group,
                sample_rate=plan.sample_rate,
            )
            parts.append((pcm, 0 if index == 0 else gap))
        return join_pcm(parts, plan.sample_rate)

    if not plan.chunks:
        raise APIError(400, "invalid_request", "Teks kosong setelah normalisasi.")

    results: list[bytes | None] = [None] * len(plan.chunks)
    error: dict[str, Exception] = {}
    lock = threading.Lock()
    sem = threading.Semaphore(max(1, settings.chunk_concurrency))
    # A new thread starts with an empty context. Bind the app key inside the
    # worker. One shared Context.run across these threads raises
    # "cannot enter context ... is already entered" once two chunks overlap.
    app_key = current_gemini_key()

    def work(index: int, chunk: Chunk) -> None:
        with bind_gemini_key(app_key):
            if error:
                return
            with sem:
                if error:
                    return
                try:
                    results[index] = client.synthesize(
                        model=plan.model,
                        text=chunk.text,
                        style=plan.style_used,
                        voice=plan.engine_voice,
                        sample_rate=plan.sample_rate,
                    )
                except Exception as exc:  # noqa: BLE001
                    with lock:
                        error.setdefault("exc", exc)

    threads = [
        threading.Thread(target=work, args=(index, chunk), daemon=True)
        for index, chunk in enumerate(plan.chunks)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    if error:
        raise error["exc"]
    parts = []
    for chunk, pcm in zip(plan.chunks, results, strict=True):
        if pcm is None:
            raise APIError(502, "upstream_error", "Sebuah potongan audio gagal.")
        parts.append((pcm, chunk.gap_before_ms))
    return join_pcm(parts, plan.sample_rate)


def render(plan: SpeechPlan, client: GeminiTTSClient, settings: Settings, cache: AudioCache) -> dict:
    key = cache.make_key(cache_material(plan))
    cached = cache.get(key)
    if cached is not None:
        audio, meta = cached
        return {
            "audio": audio,
            "mime": meta["mime"],
            "duration_s": meta["duration_s"],
            "chunks": meta["chunks"],
            "cached": True,
        }
    try:
        pcm = _synthesize_pcm(plan, client, settings)
    except APIError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise _map_upstream(exc) from exc
    duration = duration_seconds(pcm, plan.sample_rate)
    wav = pcm_to_wav(pcm, plan.sample_rate)
    try:
        audio, mime = transcode(wav, plan.fmt)
    except RuntimeError as exc:
        raise _map_upstream(exc) from exc
    chunk_count = len(plan.turns or []) or len(plan.chunks)
    cache.put(key, audio, {"mime": mime, "duration_s": duration, "chunks": chunk_count})
    return {
        "audio": audio,
        "mime": mime,
        "duration_s": duration,
        "chunks": chunk_count,
        "cached": False,
    }


def estimate_cost(settings: Settings, model: str, chars: int) -> float:
    rate = settings.cost_table().get(model, 0.0)
    return round(chars / 1_000_000 * rate, 6)


def enforce_quota(db: Database, settings: Settings, key_row, chars: int, type_: str = "tts") -> int:
    quota = key_row["quota_chars_per_day"] or (
        settings.quota_script_chars_per_day if type_ == "script" else settings.quota_chars_per_day
    )
    used = db.chars_used_since(key_row["id"], type_, today_start_iso())
    if used + chars > quota:
        retry = str(seconds_until_wib_midnight())
        label = "Script Helper" if type_ == "script" else "TTS"
        raise APIError(
            429,
            "quota_exceeded",
            f"Kuota harian {label} key ini habis. Reset pukul 00.00 WIB.",
            {"Retry-After": retry},
        )
    return max(0, quota - used - chars)


def enforce_cost(db: Database, settings: Settings) -> None:
    limit = settings.cost_limit()
    if limit is None:
        return
    spent = db.cost_since(today_start_iso())
    if spent >= limit * 0.8 and spent < limit:
        log.warning("global_cost_near_limit spent=%s limit=%s", round(spent, 4), limit)
    if spent >= limit:
        raise APIError(
            429,
            "cost_limit_reached",
            "Batas biaya harian global tercapai. Coba lagi setelah 00.00 WIB.",
            {"Retry-After": str(seconds_until_wib_midnight())},
        )


def log_text(prefix: str, text: str) -> None:
    log.info(
        "text_meta prefix=%s chars=%s sha=%s",
        prefix,
        len(text),
        text_fingerprint(text),
    )
