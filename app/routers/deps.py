from datetime import datetime

from fastapi import Header, Request

from app.errors import APIError
from app.ratelimit import SlidingWindowLimiter
from app.security import admin_secret_matches, generate_api_key, hash_key, key_prefix
from app.timeutil import now_wib, seconds_until_wib_midnight

SESSION_COOKIE = "gtts_session"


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


def get_session_user(request: Request):
    raw = request.cookies.get(SESSION_COOKIE)
    if not raw:
        return None
    db = request.app.state.db
    token_hash = hash_key(raw)
    session = db.find_session(token_hash)
    if session is None:
        return None
    try:
        expires = datetime.fromisoformat(session["expires_at"])
        if expires <= now_wib():
            db.delete_session(token_hash)
            return None
    except ValueError:
        db.delete_session(token_hash)
        return None
    user = db.get_user(session["user_id"])
    if user is None or not user["active"]:
        return None
    request.state.user = user
    return user


def require_session_user(request: Request):
    user = get_session_user(request)
    if user is None:
        raise APIError(401, "unauthenticated", "Sesi tidak aktif. Silakan masuk terlebih dahulu.")
    return user


def ensure_user_api_key(db, user):
    existing = db.find_active_key_for_user(user["id"])
    if existing is not None:
        return existing
    full = generate_api_key()
    key_id = db.create_key(
        name=f"Studio · {user['name']}",
        key_hash=hash_key(full),
        prefix=key_prefix(full),
        rate_limit_rpm=None,
        quota_chars_per_day=None,
        script_helper_allowed=bool(user["role"] == "admin"),
        user_id=user["id"],
    )
    return db.get_key(key_id)


def require_app_key(
    request: Request,
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
):
    token = extract_api_key(x_api_key, authorization)
    if token:
        row = request.app.state.db.find_key_by_hash(hash_key(token))
        if row is None:
            raise APIError(403, "invalid_api_key", "App API Key tidak dikenal.")
        if not row["active"] or row["revoked_at"]:
            raise APIError(403, "key_disabled", "App API Key ini nonaktif.")
        request.app.state.db.touch_key(row["id"])
        request.state.api_key = row
        request.state.key_prefix = row["prefix"]
        return row

    user = get_session_user(request)
    if user is not None:
        row = ensure_user_api_key(request.app.state.db, user)
        request.app.state.db.touch_key(row["id"])
        request.state.api_key = row
        request.state.key_prefix = row["prefix"]
        return row

    raise APIError(
        401,
        "missing_api_key",
        "Masuk ke akun terlebih dahulu atau kirim header X-API-Key / Authorization Bearer.",
    )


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
    if x_admin_secret:
        if not admin_secret_matches(x_admin_secret, request.app.state.settings.admin_secret):
            raise APIError(403, "invalid_admin_secret", "Admin secret salah.")
        return
    user = get_session_user(request)
    if user is not None:
        if user["role"] == "admin":
            return
        raise APIError(403, "forbidden", "Akun ini tidak memiliki hak akses admin.")
    raise APIError(
        401,
        "missing_api_key",
        "Masuk dengan akun admin atau kirim header X-Admin-Secret.",
    )
