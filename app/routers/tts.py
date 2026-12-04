import base64

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import Response

from app.db import today_start_iso
from app.errors import APIError
from app.gemini_queue import bind_gemini_key
from app.pipeline import (
    cache_material,
    enforce_cost,
    enforce_quota,
    estimate_cost,
    log_text,
    new_request_id,
    plan_speech,
    render,
)
from app.routers.deps import enforce_rate_limit, require_app_key
from app.security import admin_secret_matches
from app.timeutil import iso_wib, wib_midnight

router = APIRouter()


def _remaining(request: Request, key_row, type_: str = "tts") -> int:
    settings = request.app.state.settings
    quota = key_row["quota_chars_per_day"] or (
        settings.quota_script_chars_per_day if type_ == "script" else settings.quota_chars_per_day
    )
    used = request.app.state.db.chars_used_since(key_row["id"], type_, today_start_iso())
    return max(0, quota - used)


@router.post("/api/normalize")
def normalize(
    body: dict,
    request: Request,
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
    x_admin_secret: str | None = Header(default=None),
) -> dict:
    if x_admin_secret and admin_secret_matches(x_admin_secret, request.app.state.settings.admin_secret):
        prefix = "admin"
    elif x_admin_secret:
        raise APIError(403, "invalid_admin_secret", "Admin secret salah.")
    else:
        key_row = require_app_key(request, x_api_key, authorization)
        enforce_rate_limit(request, key_row)
        prefix = key_row["prefix"]
    plan = plan_speech({**body, "format": "wav", "response": "json"}, request.app.state.settings, request.app.state.db)
    log_text(prefix, plan.raw_text)
    return {
        "normalized_text": plan.normalized,
        "warnings": plan.warnings,
        "mode": plan.mode.id if plan.mode else None,
        "style_used": plan.style_used,
        "expression": plan.expression,
        "chars": plan.chars,
    }


@router.post("/api/tts")
def tts(body: dict, request: Request, key_row=Depends(require_app_key)):
    enforce_rate_limit(request, key_row)
    settings = request.app.state.settings
    db = request.app.state.db
    if not settings.gemini_mock and not settings.gemini_configured():
        raise APIError(503, "gemini_not_configured", "Gemini API Key belum terpasang.")
    plan = plan_speech(body, settings, db)
    log_text(key_row["prefix"], plan.raw_text)
    request_id = new_request_id()
    request.state.request_id = request_id
    cache = request.app.state.cache
    hit = cache.get(cache.make_key(cache_material(plan)))
    cached = hit is not None
    if not cached:
        enforce_quota(db, settings, key_row, plan.chars, "tts")
        enforce_cost(db, settings)
    with bind_gemini_key(key_row["prefix"]):
        try:
            result = render(plan, request.app.state.tts, settings, cache) if not cached else {
                "audio": hit[0],
                "mime": hit[1]["mime"],
                "duration_s": hit[1]["duration_s"],
                "chunks": hit[1]["chunks"],
                "cached": True,
            }
        except APIError as exc:
            db.add_usage(
                key_id=key_row["id"],
                type_="tts",
                chars=0,
                chunks=len(plan.chunks),
                model=plan.model,
                voice=plan.preset_id or plan.engine_voice,
                mode=plan.mode.id if plan.mode else None,
                format_=plan.fmt,
                cached=False,
                status=exc.code,
                duration_s=None,
                cost_estimate_usd=0,
                request_id=request_id,
            )
            raise
    cost = 0.0 if result["cached"] else estimate_cost(settings, plan.model, plan.chars)
    db.add_usage(
        key_id=key_row["id"],
        type_="tts",
        chars=plan.chars,
        chunks=result["chunks"],
        model=plan.model,
        voice=plan.preset_id or plan.engine_voice,
        mode=plan.mode.id if plan.mode else None,
        format_=plan.fmt,
        cached=result["cached"],
        status="ok",
        duration_s=result["duration_s"],
        cost_estimate_usd=cost,
        request_id=request_id,
    )
    remaining = _remaining(request, key_row, "tts")
    response_mode = (body.get("response") or "audio").strip()
    headers = {
        "X-Request-Id": request_id,
        "X-Chars": str(plan.chars),
        "X-Cached": "true" if result["cached"] else "false",
        "X-Quota-Remaining": str(remaining),
    }
    if response_mode == "json":
        return {
            "id": request_id,
            "format": plan.fmt,
            "duration_s": result["duration_s"],
            "chars": plan.chars,
            "chunks": result["chunks"],
            "cached": result["cached"],
            "model": plan.model,
            "voice": plan.preset_id,
            "voice_name": plan.engine_voice,
            "mode": plan.mode.id if plan.mode else None,
            "expression": plan.expression,
            "style_used": plan.style_used,
            "normalized_text": plan.normalized,
            "warnings": plan.warnings,
            "audio_base64": base64.b64encode(result["audio"]).decode("ascii"),
            "quota_remaining": remaining,
            "cost_estimate_usd": cost,
        }
    if response_mode != "audio":
        raise APIError(400, "invalid_request", "response harus audio atau json.")
    return Response(content=result["audio"], media_type=result["mime"], headers=headers)


@router.get("/api/me/usage")
def my_usage(request: Request, key_row=Depends(require_app_key)) -> dict:
    enforce_rate_limit(request, key_row)
    settings = request.app.state.settings
    db = request.app.state.db
    quota = key_row["quota_chars_per_day"] or settings.quota_chars_per_day
    script_quota = settings.quota_script_chars_per_day
    used = db.chars_used_since(key_row["id"], "tts", today_start_iso())
    script_used = db.chars_used_since(key_row["id"], "script", today_start_iso())
    rows = db.usage_for_key(key_row["id"], today_start_iso(), None)
    requests_today = sum(1 for row in rows if row["type"] == "tts")
    return {
        "prefix": key_row["prefix"],
        "name": key_row["name"],
        "quota_chars_per_day": quota,
        "chars_used_today": used,
        "chars_remaining": max(0, quota - used),
        "script_quota_chars_per_day": script_quota,
        "script_chars_used_today": script_used,
        "requests_today": requests_today,
        "reset_at": iso_wib(wib_midnight(1)),
        "script_helper_allowed": bool(key_row["script_helper_allowed"]),
        "script_helper_enabled": bool(settings.script_helper_enabled),
    }
