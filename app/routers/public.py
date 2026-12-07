import shutil
from pathlib import Path

from fastapi import APIRouter, Request

from app import __version__
from app.modes import load_modes
from app.presets import EXPRESSIONS, PREBUILT_VOICES, load_presets

router = APIRouter()
ROOT = Path(__file__).resolve().parent.parent.parent


@router.get("/api/health")
def health(request: Request) -> dict:
    settings = request.app.state.settings
    db = request.app.state.db
    try:
        db_ok = db.ping()
    except Exception:  # noqa: BLE001
        db_ok = False
    return {
        "status": "ok" if db_ok else "degraded",
        "model": settings.gemini_tts_model,
        "gemini_configured": settings.gemini_configured(),
        "gemini_mock": bool(settings.gemini_mock),
        "db": "ok" if db_ok else "error",
        "ffmpeg": shutil.which("ffmpeg") is not None,
        "version": __version__,
        "script_helper_enabled": bool(settings.script_helper_enabled),
        "gemini_queue": request.app.state.gemini_queue.stats(),
    }


@router.get("/api/voices")
def voices(request: Request) -> dict:
    settings = request.app.state.settings
    presets = load_presets(settings)
    return {
        "presets": [
            {
                "id": item.id,
                "name": item.name,
                "gender": item.gender,
                "age_group": item.age_group,
                "descriptor": item.descriptor,
                "description": item.description,
                "beta": item.beta,
                "source": "voice_design" if item.designed else "prebuilt",
                "sample_audio_url": _sample("presets", item.id),
            }
            for item in presets.values()
        ],
        "expressions": [
            {"id": key, "name": value["name"], "style": value["style"]}
            for key, value in EXPRESSIONS.items()
        ],
        "models": settings.model_allowlist(),
        "default_model": settings.gemini_tts_model,
        "prebuilt_voices": PREBUILT_VOICES,
    }


@router.get("/api/modes")
def modes(request: Request) -> dict:
    settings = request.app.state.settings
    found = load_modes(settings, request.app.state.db)
    visible = []
    for item in found.values():
        if not item.active:
            continue
        visible.append(
            {
                "id": item.id,
                "name": item.name,
                "description": item.description,
                "default_voice": item.default_voice,
                "default_voice_2": item.default_voice_2 or None,
                "default_expression": item.default_expression,
                "paragraph_gap_ms": item.paragraph_gap_ms,
                "chapter_gap_ms": item.chapter_gap_ms,
                "multi_speaker": item.multi_speaker,
                "recommended_model": item.recommended_model,
                "recommended_format": item.recommended_format,
                "normalizer_profile": item.normalizer_profile,
                "sample_text": item.sample_text,
                "sample_audio_url": _sample("modes", item.id),
                "builtin": item.builtin,
                "chunking": item.chunking,
                "max_text_chars": item.max_text_chars or settings.max_text_chars,
            }
        )
    return {"modes": visible}


def _sample(kind: str, item_id: str) -> str | None:
    for ext in ("mp3", "wav", "ogg"):
        path = ROOT / "static" / "samples" / kind / f"{item_id}.{ext}"
        if path.is_file():
            return f"/static/samples/{kind}/{item_id}.{ext}"
    return None
