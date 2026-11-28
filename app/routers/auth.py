from datetime import timedelta

from fastapi import APIRouter, Depends, Request, Response

from app.db import today_start_iso
from app.errors import APIError
from app.routers.deps import (
    SESSION_COOKIE,
    ensure_user_api_key,
    get_session_user,
    require_session_user,
)
from app.security import (
    generate_api_key,
    generate_session_token,
    hash_key,
    hash_password,
    is_valid_email,
    key_prefix,
    normalize_email,
    verify_password,
)
from app.timeutil import iso_wib, now_wib, wib_midnight

router = APIRouter()
SESSION_DAYS = 14


def _public_user(row) -> dict:
    return {
        "id": row["id"],
        "email": row["email"],
        "name": row["name"],
        "role": row["role"],
        "active": bool(row["active"]),
        "created_at": row["created_at"],
        "last_login_at": row["last_login_at"],
    }


def _set_session_cookie(response: Response, request: Request, token: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        max_age=SESSION_DAYS * 24 * 3600,
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
        path="/",
    )


def _issue_session(response: Response, request: Request, user_id: int) -> None:
    token = generate_session_token()
    expires = iso_wib(now_wib() + timedelta(days=SESSION_DAYS))
    ua = request.headers.get("user-agent") or ""
    request.app.state.db.create_session(
        token_hash=hash_key(token),
        user_id=user_id,
        expires_at=expires,
        user_agent=ua,
    )
    request.app.state.db.touch_user_login(user_id)
    _set_session_cookie(response, request, token)


def _user_usage(request: Request, user) -> dict:
    db = request.app.state.db
    settings = request.app.state.settings
    key_row = ensure_user_api_key(db, user)
    quota = key_row["quota_chars_per_day"] or settings.quota_chars_per_day
    used = db.chars_used_since(key_row["id"], "tts", today_start_iso())
    rows = db.usage_for_key(key_row["id"], today_start_iso(), None)
    requests_today = sum(1 for row in rows if row["type"] == "tts")
    return {
        "prefix": key_row["prefix"],
        "quota_chars_per_day": quota,
        "chars_used_today": used,
        "chars_remaining": max(0, quota - used),
        "requests_today": requests_today,
        "reset_at": iso_wib(wib_midnight(1)),
    }


@router.get("/api/auth/status")
def auth_status(request: Request) -> dict:
    db = request.app.state.db
    settings = request.app.state.settings
    user = get_session_user(request)
    has_users = db.count_users() > 0
    registration_open = (not has_users) or bool(settings.allow_public_registration)
    return {
        "has_users": has_users,
        "registration_open": registration_open,
        "private_mode": bool(settings.private_mode),
        "authenticated": user is not None,
        "user": _public_user(user) if user is not None else None,
    }


@router.post("/api/auth/register")
def register(body: dict, request: Request, response: Response) -> dict:
    db = request.app.state.db
    settings = request.app.state.settings
    existing_count = db.count_users()
    if existing_count > 0 and not settings.allow_public_registration:
        raise APIError(
            403,
            "registration_closed",
            "Pendaftaran ditutup. Aplikasi ini dikunci khusus pemilik.",
        )

    email = normalize_email(str(body.get("email") or ""))
    name = str(body.get("name") or "").strip()
    password = str(body.get("password") or "")

    if not name or len(name) < 2 or len(name) > 80:
        raise APIError(400, "invalid_request", "Nama tampilan minimal 2 karakter dan maksimal 80 karakter.")
    if not is_valid_email(email):
        raise APIError(400, "invalid_request", "Format alamat email tidak valid.")
    if len(password) < 8:
        raise APIError(400, "invalid_request", "Kata sandi minimal 8 karakter.")
    if len(password) > 128:
        raise APIError(400, "invalid_request", "Kata sandi terlalu panjang.")
    if db.find_user_by_email(email) is not None:
        raise APIError(409, "email_taken", "Email ini sudah terdaftar. Silakan masuk saja.")

    role = "admin" if existing_count == 0 else "member"
    user_id = db.create_user(
        email=email,
        name=name,
        password_hash=hash_password(password),
        role=role,
    )
    full_key = generate_api_key()
    db.create_key(
        name=f"Studio · {name}",
        key_hash=hash_key(full_key),
        prefix=key_prefix(full_key),
        rate_limit_rpm=None,
        quota_chars_per_day=None,
        script_helper_allowed=(role == "admin"),
        user_id=user_id,
    )
    _issue_session(response, request, user_id)
    user = db.get_user(user_id)
    return {
        "user": _public_user(user),
        "usage": _user_usage(request, user),
        "initial_api_key": full_key,
    }


@router.post("/api/auth/login")
def login(body: dict, request: Request, response: Response) -> dict:
    db = request.app.state.db
    email = normalize_email(str(body.get("email") or ""))
    password = str(body.get("password") or "")
    if not email or not password:
        raise APIError(400, "invalid_request", "Email dan kata sandi wajib diisi.")

    user = db.find_user_by_email(email)
    if user is None or not verify_password(password, user["password_hash"]):
        raise APIError(401, "invalid_credentials", "Email atau kata sandi tidak cocok.")
    if not user["active"]:
        raise APIError(403, "account_disabled", "Akun ini dinonaktifkan oleh admin.")

    _issue_session(response, request, user["id"])
    refreshed = db.get_user(user["id"])
    return {
        "user": _public_user(refreshed),
        "usage": _user_usage(request, refreshed),
    }


@router.post("/api/auth/logout")
def logout(request: Request, response: Response) -> dict:
    raw = request.cookies.get(SESSION_COOKIE)
    if raw:
        request.app.state.db.delete_session(hash_key(raw))
    response.delete_cookie(key=SESSION_COOKIE, path="/")
    return {"ok": True}


@router.get("/api/auth/me")
def me(request: Request, user=Depends(require_session_user)) -> dict:
    db = request.app.state.db
    settings = request.app.state.settings
    ensure_user_api_key(db, user)
    keys = []
    for row in db.list_keys_for_user(user["id"]):
        used = db.chars_used_since(row["id"], "tts", today_start_iso())
        keys.append(
            {
                "id": row["id"],
                "name": row["name"],
                "prefix": row["prefix"],
                "active": bool(row["active"]) and not row["revoked_at"],
                "revoked_at": row["revoked_at"],
                "rate_limit_rpm": row["rate_limit_rpm"] or settings.rate_limit_rpm,
                "quota_chars_per_day": row["quota_chars_per_day"] or settings.quota_chars_per_day,
                "chars_used_today": used,
                "created_at": row["created_at"],
                "last_used_at": row["last_used_at"],
            }
        )
    return {
        "user": _public_user(user),
        "usage": _user_usage(request, user),
        "keys": keys,
    }


@router.patch("/api/auth/me")
def update_me(body: dict, request: Request, user=Depends(require_session_user)) -> dict:
    db = request.app.state.db
    fields: dict = {}
    if "name" in body:
        name = str(body.get("name") or "").strip()
        if len(name) < 2 or len(name) > 80:
            raise APIError(400, "invalid_request", "Nama tampilan harus 2–80 karakter.")
        fields["name"] = name
    if body.get("new_password"):
        current_pw = str(body.get("current_password") or "")
        new_pw = str(body.get("new_password") or "")
        if not verify_password(current_pw, user["password_hash"]):
            raise APIError(403, "invalid_credentials", "Kata sandi saat ini salah.")
        if len(new_pw) < 8 or len(new_pw) > 128:
            raise APIError(400, "invalid_request", "Kata sandi baru minimal 8 karakter.")
        fields["password_hash"] = hash_password(new_pw)
    if not fields:
        raise APIError(400, "invalid_request", "Tidak ada perubahan yang dikirim.")
    db.update_user(user["id"], fields)
    updated = db.get_user(user["id"])
    return {"user": _public_user(updated)}


@router.post("/api/auth/me/keys")
def create_my_key(body: dict, request: Request, user=Depends(require_session_user)) -> dict:
    db = request.app.state.db
    settings = request.app.state.settings
    name = str(body.get("name") or "").strip()
    if not name or len(name) > 60:
        raise APIError(400, "invalid_request", "Nama kunci wajib diisi (maks 60 karakter).")
    active_keys = [k for k in db.list_keys_for_user(user["id"]) if k["active"] and not k["revoked_at"]]
    if len(active_keys) >= 5:
        raise APIError(400, "invalid_request", "Batas 5 kunci aktif per akun tercapai. Cabut kunci lama dulu.")
    full = generate_api_key()
    key_id = db.create_key(
        name=name,
        key_hash=hash_key(full),
        prefix=key_prefix(full),
        rate_limit_rpm=None,
        quota_chars_per_day=None,
        script_helper_allowed=bool(user["role"] == "admin"),
        user_id=user["id"],
    )
    row = db.get_key(key_id)
    return {
        "id": row["id"],
        "name": row["name"],
        "prefix": row["prefix"],
        "active": True,
        "revoked_at": None,
        "rate_limit_rpm": row["rate_limit_rpm"] or settings.rate_limit_rpm,
        "quota_chars_per_day": row["quota_chars_per_day"] or settings.quota_chars_per_day,
        "chars_used_today": 0,
        "created_at": row["created_at"],
        "last_used_at": None,
        "key": full,
    }


@router.delete("/api/auth/me/keys/{key_id}")
def revoke_my_key(key_id: int, request: Request, user=Depends(require_session_user)) -> dict:
    db = request.app.state.db
    row = db.get_key(key_id)
    if row is None or row["user_id"] != user["id"]:
        raise APIError(404, "not_found", "Kunci tidak ditemukan.")
    db.update_key(key_id, {"active": 0, "revoked_at": iso_wib()})
    return {"id": key_id, "revoked": True}
