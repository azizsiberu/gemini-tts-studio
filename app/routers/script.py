from fastapi import APIRouter, Depends, Request

from app.db import today_start_iso
from app.errors import APIError, FatalUpstream, RetryableUpstream, retry_after_header
from app.gemini_queue import bind_gemini_key
from app.modes import load_modes
from app.pipeline import daily_quota_error, enforce_quota, log_text, new_request_id
from app.routers.deps import enforce_rate_limit, require_app_key
from app.script_helper import run_script

router = APIRouter()


@router.post("/api/script")
def script(body: dict, request: Request, key_row=Depends(require_app_key)) -> dict:
    settings = request.app.state.settings
    if not settings.script_helper_enabled:
        raise APIError(
            403,
            "script_helper_disabled",
            "Script Helper mati. Nyalakan lewat SCRIPT_HELPER_ENABLED setelah diuji.",
        )
    if not key_row["script_helper_allowed"]:
        raise APIError(
            403,
            "script_helper_disabled",
            "Key ini tidak diizinkan memakai Script Helper.",
        )
    enforce_rate_limit(request, key_row)
    text = str(body.get("text") or "").strip()
    if not text:
        raise APIError(400, "invalid_request", "Teks kosong.")
    if len(text) > settings.script_max_input_chars:
        raise APIError(
            413,
            "text_too_long",
            f"Teks {len(text)} karakter, batas Script Helper {settings.script_max_input_chars}.",
        )
    if not settings.gemini_mock and not settings.script_model:
        raise APIError(503, "gemini_not_configured", "SCRIPT_MODEL belum diisi.")
    if not settings.gemini_mock and not settings.gemini_configured():
        raise APIError(503, "gemini_not_configured", "Gemini API Key belum terpasang.")
    modes = load_modes(settings, request.app.state.db)
    mode_id = body.get("mode") or settings.default_mode or None
    mode = None
    if mode_id:
        mode = modes.get(mode_id)
        if mode is None or not mode.active:
            raise APIError(400, "invalid_mode", f"Mode '{mode_id}' tidak dikenal atau nonaktif.")
    enforce_quota(request.app.state.db, settings, key_row, len(text), "script")
    log_text(key_row["prefix"], text)
    try:
        with bind_gemini_key(key_row["prefix"]):
            result = run_script(source=text, mode=mode, settings=settings, client=request.app.state.tts)
    except FatalUpstream as exc:
        raise APIError(502, "upstream_error", "Script Helper gagal memanggil model.") from exc
    except RetryableUpstream as exc:
        if exc.timeout:
            raise APIError(
                504,
                "upstream_timeout",
                "Script Helper timeout setelah beberapa percobaan.",
            ) from exc
        if exc.daily_quota:
            raise daily_quota_error() from exc
        raise APIError(
            503,
            "upstream_unavailable",
            "Script Helper gagal setelah beberapa percobaan. Coba lagi sebentar.",
            {"Retry-After": retry_after_header(exc.retry_after)},
        ) from exc
    request_id = new_request_id()
    request.app.state.db.add_usage(
        key_id=key_row["id"],
        type_="script",
        chars=len(text),
        chunks=0,
        model=result["model"],
        voice=None,
        mode=mode.id if mode else None,
        format_=None,
        cached=False,
        status="ok",
        duration_s=None,
        cost_estimate_usd=0,
        request_id=request_id,
    )
    used = request.app.state.db.chars_used_since(key_row["id"], "script", today_start_iso())
    return {
        "id": request_id,
        "script": result["script"],
        "notes": result["notes"],
        "warnings": result["warnings"],
        "model": result["model"],
        "mode": mode.id if mode else None,
        "chars": len(text),
        "script_chars_remaining": max(0, settings.quota_script_chars_per_day - used),
    }
