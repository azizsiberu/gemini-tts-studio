from fastapi import Header, Request

from app.errors import APIError
from app.ratelimit import SlidingWindowLimiter
from app.security import admin_secret_matches, hash_key
from app.timeutil import seconds_until_wib_midnight


def extract_api_key(
    x_api_key: str | None,
    authorization: str | None,
) -> str | None:
    if x_api_key and x_api_key.strip():
        return x_api_key.strip()
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
        if token:
            return token
    return None


def require_app_key(
    request: Request,
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
):
    token = extract_api_key(x_api_key, authorization)
    if not token:
        raise APIError(
            401,
            "missing_api_key",
            "App API Key wajib. Kirim header X-API-Key atau Authorization Bearer.",
        )
    row = request.app.state.db.find_key_by_hash(hash_key(token))
    if row is None:
        raise APIError(403, "invalid_api_key", "App API Key tidak dikenal.")
    if not row["active"] or row["revoked_at"]:
        raise APIError(403, "key_disabled", "App API Key ini nonaktif.")
    request.app.state.db.touch_key(row["id"])
    request.state.api_key = row
    request.state.key_prefix = row["prefix"]
    return row


def enforce_rate_limit(request: Request, key_row) -> None:
    settings = request.app.state.settings
    limiter: SlidingWindowLimiter = request.app.state.limiter
    rpm = key_row["rate_limit_rpm"] or settings.rate_limit_rpm
    ok, retry = limiter.check(key_row["id"], rpm)
    if not ok:
        raise APIError(
            429,
            "rate_limited",
            f"Terlalu banyak permintaan untuk key ini. Coba lagi dalam {retry} detik.",
            {"Retry-After": str(retry or seconds_until_wib_midnight())},
        )


def require_admin(
    request: Request,
    x_admin_secret: str | None = Header(default=None),
) -> None:
    if not x_admin_secret:
        raise APIError(
            401,
            "missing_api_key",
            "Header X-Admin-Secret wajib untuk endpoint admin.",
        )
    if not admin_secret_matches(x_admin_secret, request.app.state.settings.admin_secret):
        raise APIError(403, "invalid_admin_secret", "Admin secret salah.")
