from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from app.errors import APIError
from app.gemini_client import GeminiNotConfigured
from app.routers.tts import _actor

router = APIRouter()


class ScriptBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    text: str
    mode: str | None = None


@router.post("/api/script")
def script(body: ScriptBody, request: Request):
    settings = request.app.state.settings
    if not settings.script_helper_enabled:
        raise APIError(
            403,
            "script_helper_disabled",
            "Script Helper dimatikan di server.",
        )
    row_actor = _actor(request)
    db = request.app.state.db
    row = db.query_one("SELECT script_helper_allowed FROM api_keys WHERE id = ?", (row_actor.key_id,))
    if not row or not row["script_helper_allowed"]:
        raise APIError(
            403,
            "script_helper_disabled",
            "Script Helper tidak diizinkan untuk key ini.",
        )
    text = body.text.strip()
    if not text:
        raise APIError(400, "invalid_request", "Teks kosong.")
    if len(text) > settings.script_max_input_chars:
        raise APIError(
            413,
            "text_too_long",
            f"Teks melebihi batas {settings.script_max_input_chars} karakter.",
        )
    service = request.app.state.tts
    mode = service._mode(body.mode)
    service._rate_limit(row_actor)
    model = settings.script_model or settings.gemini_tts_model
    service._quota_and_cost(row_actor, len(text), model, "script")
    try:
        result = request.app.state.script_helper.rewrite(text, mode)
    except GeminiNotConfigured as exc:
        raise APIError(
            503,
            "gemini_not_configured",
            "Script Helper belum dikonfigurasi di server.",
        ) from exc
    from app.routers.tts import new_request_id

    service._log(
        row_actor,
        new_request_id(),
        "script",
        len(text),
        1,
        model,
        None,
        mode,
        None,
        False,
        "ok",
        0,
        service._estimate(len(text), model),
        text,
    )
    return {
        "script": result.script,
        "notes": result.notes,
        "warnings": result.warnings,
        "quota_remaining": service._remaining(row_actor, "script"),
    }
