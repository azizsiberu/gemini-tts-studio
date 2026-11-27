import shutil
from pathlib import Path

from fastapi import APIRouter, Request

from app import __version__
from app.presets import EXPRESSIONS, PREBUILT_VOICES
from app.security import require_admin

router = APIRouter()
ROOT = Path(__file__).resolve().parents[2]


def _sample(kind: str, item_id: str) -> str | None:
    path = ROOT / "static" / "samples" / kind / f"{item_id}.mp3"
    if path.is_file():
        return f"/static/samples/{kind}/{item_id}.mp3"
    return None


@router.get("/api/health")
def health(request: Request):
    settings = request.app.state.settings
    db_ok = "ok"
    try:
        request.app.state.db.query_one("SELECT 1 AS ok")
    except Exception:
        db_ok = "error"
    return {
        "status": "ok" if db_ok == "ok" else "degraded",
        "model": settings.gemini_tts_model,
        "gemini_configured": settings.gemini_configured,
        "gemini_mock": settings.gemini_mock,
        "db": db_ok,
        "ffmpeg": shutil.which("ffmpeg") is not None,
        "version": __version__,
        "script_helper_enabled": settings.script_helper_enabled,
    }


@router.get("/api/voices")
def voices(request: Request):
    settings = request.app.state.settings
    presets = [
        preset.public_dict(_sample("voices", preset.id))
        for preset in request.app.state.presets.values()
    ]
    expressions = [
        {"id": key, "name": value["name"], "style": value["style"]}
        for key, value in EXPRESSIONS.items()
    ]
    return {
        "presets": presets,
        "expressions": expressions,
        "models": settings.allowed_model_list,
        "default_model": settings.gemini_tts_model,
        "prebuilt_voices": PREBUILT_VOICES,
    }


@router.get("/api/modes")
def modes(request: Request, include_inactive: bool = False):
    if include_inactive:
        require_admin(request.headers, request.app.state.settings.admin_secret)
        found = request.app.state.modes.all()
    else:
        found = request.app.state.modes.active()
    return {"modes": [mode.public_dict(_sample("modes", mode.id)) for mode in found]}
