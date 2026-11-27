import base64
import secrets

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict

from app.errors import APIError
from app.security import load_api_key_row
from app.timeutil import iso_wib, seconds_until_midnight, start_of_day_iso
from app.tts_service import Actor, TTSJob, TurnIn, _used_chars

router = APIRouter()


class TurnBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    speaker: str
    text: str


class NormalizeBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    text: str
    mode: str | None = None
    normalize: bool | dict | None = None


class TTSBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    text: str | None = None
    turns: list[TurnBody] | None = None
    mode: str | None = None
    voice: str | None = None
    voices: list[str] | None = None
    expression: str | None = None
    style: str | None = None
    voice_name: str | None = None
    model: str | None = None
    format: str = "wav"
    response: str = "audio"
    normalize: bool | dict | None = None
    sample_rate: int | None = None


def new_request_id() -> str:
    alphabet = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
    number = int(__import__("time").time() * 1000)
    chars = []
    for _ in range(10):
        chars.append(alphabet[number % 32])
        number //= 32
    return "req_" + "".join(reversed(chars)) + secrets.token_hex(3)


def _actor(request: Request) -> Actor:
    row = load_api_key_row(request.headers, request.app.state.db)
    request.app.state.db.execute(
        "UPDATE api_keys SET last_used_at = ? WHERE id = ?",
        (iso_wib(), row["id"]),
    )
    request.state.key_prefix = row["prefix"]
    return Actor(
        kind="key",
        key_id=row["id"],
        rpm=row["rate_limit_rpm"],
        quota=row["quota_chars_per_day"],
        prefix=row["prefix"],
    )


@router.post("/api/normalize")
def normalize(body: NormalizeBody, request: Request):
    if not body.text.strip():
        raise APIError(400, "invalid_request", "Teks kosong.")
    service = request.app.state.tts
    if request.headers.get("x-admin-secret"):
        from app.security import require_admin

        require_admin(request.headers, request.app.state.settings.admin_secret)
    else:
        _actor(request)
    mode = service._mode(body.mode)
    from app.pauses import apply_pauses

    paused = apply_pauses(body.text, mode.pause_rules if mode else [])
    text, warnings = service._normalize(paused, mode, body.normalize)
    return {"normalized_text": text, "warnings": warnings, "mode": mode.id if mode else None}


@router.get("/api/me/usage")
def my_usage(request: Request):
    actor = _actor(request)
    settings = request.app.state.settings
    db = request.app.state.db
    row = db.query_one("SELECT * FROM api_keys WHERE id = ?", (actor.key_id,))
    limit = row["quota_chars_per_day"] or settings.quota_chars_per_day
    used = _used_chars(db, actor.key_id, "tts")
    script_used = _used_chars(db, actor.key_id, "script")
    requests = db.query_one(
        """
        SELECT COUNT(*) AS n FROM usage_log
        WHERE key_id = ? AND type = 'tts' AND status = 'ok' AND ts >= ?
        """,
        (actor.key_id, start_of_day_iso()),
    )
    return {
        "prefix": row["prefix"],
        "name": row["name"],
        "quota_chars_per_day": limit,
        "used_chars_today": used,
        "remaining_chars": max(0, limit - used),
        "script_quota_chars_per_day": settings.quota_script_chars_per_day,
        "script_used_chars_today": script_used,
        "requests_today": int(requests["n"]),
        "rate_limit_rpm": row["rate_limit_rpm"] or settings.rate_limit_rpm,
        "script_helper_allowed": bool(row["script_helper_allowed"]),
        "resets_in_s": seconds_until_midnight(),
    }


@router.post("/api/tts")
def tts(body: TTSBody, request: Request):
    if body.response not in {"audio", "json"}:
        raise APIError(400, "invalid_request", "response harus audio atau json.")
    actor = _actor(request)
    job = TTSJob(
        text=body.text,
        turns=[TurnIn(item.speaker, item.text) for item in body.turns] if body.turns else None,
        mode=body.mode,
        voice=body.voice,
        voices=body.voices,
        expression=body.expression,
        style=body.style,
        voice_name=body.voice_name,
        model=body.model,
        format=body.format,
        normalize=body.normalize,
        sample_rate=body.sample_rate,
    )
    result = request.app.state.tts.synthesize(job, actor, new_request_id())
    headers = {
        "X-Request-Id": result.request_id,
        "X-Chars": str(result.chars),
        "X-Cached": "true" if result.cached else "false",
        "X-Quota-Remaining": "" if result.quota_remaining is None else str(result.quota_remaining),
    }
    if body.response == "audio":
        return Response(content=result.audio, media_type=result.mime, headers=headers)
    payload = {
        "id": result.request_id,
        "format": result.format,
        "duration_s": result.duration_s,
        "chars": result.chars,
        "chunks": result.chunks,
        "cached": result.cached,
        "model": result.model,
        "voice": result.voice,
        "mode": result.mode,
        "expression": result.expression,
        "style_used": result.style_used,
        "normalized_text": result.normalized_text,
        "warnings": result.warnings,
        "quota_remaining": result.quota_remaining,
        "audio_base64": base64.b64encode(result.audio).decode("ascii"),
    }
    return JSONResponse(payload, headers=headers)
