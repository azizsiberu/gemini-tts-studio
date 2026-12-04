import re

from fastapi import APIRouter, Depends, Request

from app.db import month_start_iso, today_start_iso
from app.errors import APIError
from app.modes import load_builtin_modes, load_modes
from app.normalizer import PROFILES
from app.pipeline import lexicon_entries
from app.presets import EXPRESSIONS, load_presets
from app.routers.deps import require_admin
from app.security import generate_api_key, hash_key, key_prefix
from app.timeutil import iso_wib

router = APIRouter(dependencies=[Depends(require_admin)])
_SLUG = re.compile(r"^[a-z][a-z0-9_]{1,40}$")
_LEX_TYPES = {"singkatan", "akronim", "istilah"}


def _key_payload(row, settings, db, include_usage: bool = True) -> dict:
    used = db.chars_used_since(row["id"], "tts", today_start_iso()) if include_usage else 0
    return {
        "id": row["id"],
        "name": row["name"],
        "prefix": row["prefix"],
        "active": bool(row["active"]) and not row["revoked_at"],
        "revoked_at": row["revoked_at"],
        "rate_limit_rpm": row["rate_limit_rpm"] or settings.rate_limit_rpm,
        "rate_limit_rpm_override": row["rate_limit_rpm"],
        "quota_chars_per_day": row["quota_chars_per_day"] or settings.quota_chars_per_day,
        "quota_chars_per_day_override": row["quota_chars_per_day"],
        "chars_used_today": used,
        "script_helper_allowed": bool(row["script_helper_allowed"]),
        "created_at": row["created_at"],
        "last_used_at": row["last_used_at"],
    }


@router.post("/api/keys")
def create_key(body: dict, request: Request) -> dict:
    name = str(body.get("name") or "").strip()
    if not name:
        raise APIError(400, "invalid_request", "Nama key wajib diisi.")
    settings = request.app.state.settings
    db = request.app.state.db
    full = generate_api_key()
    key_id = db.create_key(
        name=name,
        key_hash=hash_key(full),
        prefix=key_prefix(full),
        rate_limit_rpm=body.get("rate_limit_rpm"),
        quota_chars_per_day=body.get("quota_chars_per_day"),
        script_helper_allowed=bool(body.get("script_helper_allowed", False)),
    )
    row = db.get_key(key_id)
    payload = _key_payload(row, settings, db, include_usage=False)
    payload["key"] = full
    return payload


@router.get("/api/keys")
def list_keys(request: Request) -> dict:
    settings = request.app.state.settings
    db = request.app.state.db
    return {"keys": [_key_payload(row, settings, db) for row in db.list_keys()]}


@router.patch("/api/keys/{key_id}")
def patch_key(key_id: int, body: dict, request: Request) -> dict:
    db = request.app.state.db
    row = db.get_key(key_id)
    if row is None:
        raise APIError(400, "invalid_request", "Key tidak ditemukan.")
    if row["revoked_at"] and body.get("active") is True:
        raise APIError(400, "invalid_request", "Key yang sudah di-revoke tidak bisa diaktifkan lagi.")
    fields = {}
    if "name" in body:
        name = str(body.get("name") or "").strip()
        if not name:
            raise APIError(400, "invalid_request", "Nama key wajib diisi.")
        fields["name"] = name
    if "active" in body:
        fields["active"] = 1 if body.get("active") else 0
    if "rate_limit_rpm" in body:
        fields["rate_limit_rpm"] = body.get("rate_limit_rpm")
    if "quota_chars_per_day" in body:
        fields["quota_chars_per_day"] = body.get("quota_chars_per_day")
    if "script_helper_allowed" in body:
        fields["script_helper_allowed"] = 1 if body.get("script_helper_allowed") else 0
    db.update_key(key_id, fields)
    return _key_payload(db.get_key(key_id), request.app.state.settings, db)


@router.delete("/api/keys/{key_id}")
def delete_key(key_id: int, request: Request) -> dict:
    db = request.app.state.db
    row = db.get_key(key_id)
    if row is None:
        raise APIError(400, "invalid_request", "Key tidak ditemukan.")
    db.update_key(key_id, {"active": 0, "revoked_at": iso_wib()})
    return {"id": key_id, "revoked": True}


@router.get("/api/keys/{key_id}/usage")
def key_usage(key_id: int, request: Request, since: str | None = None, until: str | None = None) -> dict:
    db = request.app.state.db
    if db.get_key(key_id) is None:
        raise APIError(400, "invalid_request", "Key tidak ditemukan.")
    rows = db.usage_for_key(key_id, since, until)
    return {
        "usage": [
            {
                "id": row["id"],
                "ts": row["ts"],
                "type": row["type"],
                "chars": row["chars"],
                "chunks": row["chunks"],
                "model": row["model"],
                "voice": row["voice"],
                "mode": row["mode"],
                "format": row["format"],
                "cached": bool(row["cached"]),
                "status": row["status"],
                "duration_s": row["duration_s"],
                "cost_estimate_usd": row["cost_estimate_usd"],
                "request_id": row["request_id"],
            }
            for row in rows
        ]
    }


def _check_rules(rules) -> list[dict]:
    if rules is None:
        return []
    if not isinstance(rules, list):
        raise APIError(400, "invalid_request", "pause_rules harus berupa daftar.")
    cleaned = []
    for rule in rules:
        pattern = str(rule.get("pattern") or "")
        repl = str(rule.get("replace") or "")
        try:
            re.compile(pattern)
        except re.error as exc:
            raise APIError(400, "invalid_request", f"Regex jeda tidak valid: {exc}") from exc
        cleaned.append({"pattern": pattern, "replace": repl})
    return cleaned


def _mode_body(body: dict, settings) -> dict:
    mode_id = str(body.get("id") or "").strip()
    if not _SLUG.match(mode_id):
        raise APIError(400, "invalid_request", "id mode harus huruf kecil, angka, atau garis bawah.")
    name = str(body.get("name") or "").strip()
    if not name:
        raise APIError(400, "invalid_request", "Nama mode wajib diisi.")
    profile = body.get("normalizer_profile") or "umum"
    if profile not in PROFILES:
        raise APIError(400, "invalid_request", "Profil normalisasi tidak dikenal.")
    expression = body.get("default_expression") or "normal"
    if expression not in EXPRESSIONS:
        raise APIError(400, "invalid_request", "Ekspresi default tidak dikenal.")
    presets = load_presets(settings)
    voice = body.get("default_voice") or "dewasa_laki"
    if voice not in presets:
        raise APIError(400, "invalid_request", "Preset default tidak dikenal.")
    voice_2 = body.get("default_voice_2") or ""
    if voice_2 and voice_2 not in presets:
        raise APIError(400, "invalid_request", "Preset kedua tidak dikenal.")
    model = body.get("recommended_model") or settings.gemini_tts_model
    if model not in settings.model_allowlist():
        raise APIError(400, "invalid_request", "Model rekomendasi tidak diizinkan.")
    return {
        "id": mode_id,
        "name": name,
        "description": body.get("description") or "",
        "style": body.get("style") or "",
        "style_en": body.get("style_en") or "",
        "default_voice": voice,
        "default_voice_2": voice_2,
        "default_expression": expression,
        "paragraph_gap_ms": int(body.get("paragraph_gap_ms") or 0),
        "chapter_gap_ms": int(body.get("chapter_gap_ms") or 0),
        "pause_rules": _check_rules(body.get("pause_rules")),
        "normalizer_profile": profile,
        "recommended_model": model,
        "recommended_format": body.get("recommended_format") or "wav",
        "max_text_chars": body.get("max_text_chars"),
        "multi_speaker": bool(body.get("multi_speaker", False)),
        "sample_text": body.get("sample_text") or "",
        "chunking": body.get("chunking") or "sentence",
        "active": bool(body.get("active", True)),
    }


def _public_mode(item, settings) -> dict:
    return {
        "id": item.id,
        "name": item.name,
        "description": item.description,
        "style": item.style,
        "style_en": item.style_en,
        "default_voice": item.default_voice,
        "default_voice_2": item.default_voice_2 or None,
        "default_expression": item.default_expression,
        "paragraph_gap_ms": item.paragraph_gap_ms,
        "chapter_gap_ms": item.chapter_gap_ms,
        "pause_rules": item.pause_rules,
        "normalizer_profile": item.normalizer_profile,
        "recommended_model": item.recommended_model,
        "recommended_format": item.recommended_format,
        "max_text_chars": item.max_text_chars,
        "multi_speaker": item.multi_speaker,
        "sample_text": item.sample_text,
        "chunking": item.chunking,
        "active": item.active,
        "builtin": item.builtin,
    }


@router.get("/api/admin/modes")
def admin_modes(request: Request) -> dict:
    settings = request.app.state.settings
    modes = load_modes(settings, request.app.state.db)
    rows = [_public_mode(item, settings) for item in modes.values()]
    rows.sort(key=lambda row: (not row["builtin"], row["id"]))
    return {"modes": rows, "profiles": sorted(PROFILES)}


@router.post("/api/modes")
def create_mode(body: dict, request: Request) -> dict:
    settings = request.app.state.settings
    db = request.app.state.db
    payload = _mode_body(body, settings)
    builtin = load_builtin_modes(settings)
    if payload["id"] in builtin or db.get_custom_mode(payload["id"]):
        raise APIError(400, "invalid_request", "id mode sudah dipakai. Duplikasi memakai id baru.")
    db.insert_mode(payload)
    item = load_modes(settings, db)[payload["id"]]
    return _public_mode(item, settings)


@router.patch("/api/modes/{mode_id}")
def patch_mode(mode_id: str, body: dict, request: Request) -> dict:
    settings = request.app.state.settings
    db = request.app.state.db
    builtin = load_builtin_modes(settings)
    if mode_id in builtin:
        if set(body) - {"active"}:
            raise APIError(
                400,
                "invalid_request",
                "Mode bawaan tidak diubah di tempat. Nonaktifkan, atau duplikasi lalu ubah salinannya.",
            )
        if "active" not in body:
            raise APIError(400, "invalid_request", "Tidak ada perubahan.")
        db.set_mode_flag(mode_id, bool(body.get("active")))
    else:
        current = db.get_custom_mode(mode_id)
        if current is None:
            raise APIError(400, "invalid_request", "Mode tidak ditemukan.")
        merged = {
            "id": mode_id,
            "name": body.get("name", current["name"]),
            "description": body.get("description", current["description"]),
            "style": body.get("style", current["style"]),
            "style_en": body.get("style_en", current["style_en"]),
            "default_voice": body.get("default_voice", current["default_voice"]),
            "default_voice_2": body.get("default_voice_2", current["default_voice_2"]),
            "default_expression": body.get("default_expression", current["default_expression"]),
            "paragraph_gap_ms": body.get("paragraph_gap_ms", current["paragraph_gap_ms"]),
            "chapter_gap_ms": body.get("chapter_gap_ms", current["chapter_gap_ms"]),
            "pause_rules": body.get("pause_rules", __import__("json").loads(current["pause_rules"] or "[]")),
            "normalizer_profile": body.get("normalizer_profile", current["normalizer_profile"]),
            "recommended_model": body.get("recommended_model", current["recommended_model"]),
            "recommended_format": body.get("recommended_format", current["recommended_format"]),
            "max_text_chars": body.get("max_text_chars", current["max_text_chars"]),
            "multi_speaker": body.get("multi_speaker", bool(current["multi_speaker"])),
            "sample_text": body.get("sample_text", current["sample_text"]),
            "chunking": body.get("chunking", current["chunking"]),
            "active": body.get("active", bool(current["active"])),
        }
        checked = _mode_body(merged, settings)
        db.update_mode(mode_id, checked)
    item = load_modes(settings, db)[mode_id]
    return _public_mode(item, settings)


@router.delete("/api/modes/{mode_id}")
def delete_mode(mode_id: str, request: Request) -> dict:
    settings = request.app.state.settings
    if mode_id in load_builtin_modes(settings):
        raise APIError(400, "invalid_request", "Mode bawaan tidak bisa dihapus. Nonaktifkan saja.")
    db = request.app.state.db
    if db.get_custom_mode(mode_id) is None:
        raise APIError(400, "invalid_request", "Mode tidak ditemukan.")
    db.delete_mode(mode_id)
    return {"id": mode_id, "deleted": True}


@router.get("/api/lexicon")
def get_lexicon(request: Request) -> dict:
    entries = lexicon_entries(request.app.state.db)
    return {
        "entries": [
            {
                "id": item.id,
                "term": item.term,
                "replacement": item.replacement,
                "type": item.type,
                "mode_scope": item.mode_scope,
                "case_sensitive": item.case_sensitive,
                "source": item.source,
            }
            for item in entries
        ]
    }


@router.post("/api/lexicon")
def create_lexicon(body: dict, request: Request) -> dict:
    term = str(body.get("term") or "").strip()
    replacement = str(body.get("replacement") or "").strip()
    type_ = str(body.get("type") or "singkatan")
    if not term or not replacement:
        raise APIError(400, "invalid_request", "term dan replacement wajib diisi.")
    if type_ not in _LEX_TYPES:
        raise APIError(400, "invalid_request", "type harus singkatan, akronim, atau istilah.")
    entry_id = request.app.state.db.insert_lexicon(
        term=term,
        replacement=replacement,
        type_=type_,
        mode_scope=str(body.get("mode_scope") or ""),
        case_sensitive=bool(body.get("case_sensitive", False)),
    )
    row = request.app.state.db.get_lexicon(entry_id)
    return {
        "id": row["id"],
        "term": row["term"],
        "replacement": row["replacement"],
        "type": row["type"],
        "mode_scope": row["mode_scope"],
        "case_sensitive": bool(row["case_sensitive"]),
        "source": "custom",
    }


@router.patch("/api/lexicon/{entry_id}")
def patch_lexicon(entry_id: int, body: dict, request: Request) -> dict:
    db = request.app.state.db
    if db.get_lexicon(entry_id) is None:
        raise APIError(400, "invalid_request", "Entri kamus tidak ditemukan.")
    fields = {}
    for key in ("term", "replacement", "type", "mode_scope", "case_sensitive"):
        if key in body:
            fields[key] = body[key]
    if "type" in fields and fields["type"] not in _LEX_TYPES:
        raise APIError(400, "invalid_request", "type harus singkatan, akronim, atau istilah.")
    db.update_lexicon(entry_id, fields)
    row = db.get_lexicon(entry_id)
    return {
        "id": row["id"],
        "term": row["term"],
        "replacement": row["replacement"],
        "type": row["type"],
        "mode_scope": row["mode_scope"],
        "case_sensitive": bool(row["case_sensitive"]),
        "source": "custom",
    }


@router.delete("/api/lexicon/{entry_id}")
def delete_lexicon(entry_id: int, request: Request) -> dict:
    db = request.app.state.db
    if db.get_lexicon(entry_id) is None:
        raise APIError(400, "invalid_request", "Entri kamus tidak ditemukan.")
    db.delete_lexicon(entry_id)
    return {"id": entry_id, "deleted": True}


@router.get("/api/admin/usage")
def admin_usage(request: Request) -> dict:
    db = request.app.state.db
    settings = request.app.state.settings
    rows = db.usage_rows_since(month_start_iso())
    today = today_start_iso()

    def bucket(selected) -> dict:
        data = {"requests": 0, "tts_chars": 0, "script_chars": 0, "cost_estimate_usd": 0.0}
        for row in selected:
            if row["status"] != "ok":
                continue
            data["requests"] += 1
            if row["type"] == "script":
                data["script_chars"] += row["chars"]
            elif not row["cached"]:
                data["tts_chars"] += row["chars"]
            data["cost_estimate_usd"] += float(row["cost_estimate_usd"] or 0)
        data["cost_estimate_usd"] = round(data["cost_estimate_usd"], 6)
        return data

    today_rows = [row for row in rows if row["ts"] >= today]
    by_day: dict[str, dict] = {}
    by_key: dict[int | None, dict] = {}
    for row in rows:
        if row["status"] != "ok":
            continue
        day = row["ts"][:10]
        cell = by_day.setdefault(day, {"date": day, "requests": 0, "tts_chars": 0, "script_chars": 0, "cost_estimate_usd": 0.0})
        cell["requests"] += 1
        if row["type"] == "script":
            cell["script_chars"] += row["chars"]
        elif not row["cached"]:
            cell["tts_chars"] += row["chars"]
        cell["cost_estimate_usd"] += float(row["cost_estimate_usd"] or 0)
        key_cell = by_key.setdefault(
            row["key_id"],
            {"key_id": row["key_id"], "requests": 0, "tts_chars": 0, "script_chars": 0, "cost_estimate_usd": 0.0},
        )
        key_cell["requests"] += 1
        if row["type"] == "script":
            key_cell["script_chars"] += row["chars"]
        elif not row["cached"]:
            key_cell["tts_chars"] += row["chars"]
        key_cell["cost_estimate_usd"] += float(row["cost_estimate_usd"] or 0)
    for cell in list(by_day.values()) + list(by_key.values()):
        cell["cost_estimate_usd"] = round(cell["cost_estimate_usd"], 6)
    return {
        "today": bucket(today_rows),
        "month": bucket(rows),
        "by_day": [by_day[key] for key in sorted(by_day)],
        "by_key": list(by_key.values()),
        "cost_limit_usd": settings.cost_limit(),
        "currency_note": "Angka biaya adalah estimasi dari COST_PER_1M_CHARS_USD, bukan tagihan Google.",
        "gemini_queue": request.app.state.gemini_queue.stats(),
    }


@router.get("/api/admin/users")
def admin_users(request: Request) -> dict:
    db = request.app.state.db
    rows = db.list_users()
    return {
        "users": [
            {
                "id": row["id"],
                "email": row["email"],
                "name": row["name"],
                "role": row["role"],
                "active": bool(row["active"]),
                "created_at": row["created_at"],
                "last_login_at": row["last_login_at"],
                "keys_count": len(db.list_keys_for_user(row["id"])),
            }
            for row in rows
        ]
    }


@router.patch("/api/admin/users/{user_id}")
def admin_patch_user(user_id: int, body: dict, request: Request) -> dict:
    db = request.app.state.db
    row = db.get_user(user_id)
    if row is None:
        raise APIError(404, "not_found", "Akun tidak ditemukan.")
    fields: dict = {}
    if "active" in body:
        active = bool(body.get("active"))
        fields["active"] = 1 if active else 0
        if not active:
            db.delete_user_sessions(user_id)
    if "role" in body:
        role = str(body.get("role") or "").strip().lower()
        if role not in {"admin", "member"}:
            raise APIError(400, "invalid_request", "Role harus admin atau member.")
        fields["role"] = role
    if not fields:
        raise APIError(400, "invalid_request", "Tidak ada perubahan.")
    db.update_user(user_id, fields)
    updated = db.get_user(user_id)
    return {
        "id": updated["id"],
        "email": updated["email"],
        "name": updated["name"],
        "role": updated["role"],
        "active": bool(updated["active"]),
        "created_at": updated["created_at"],
        "last_login_at": updated["last_login_at"],
        "keys_count": len(db.list_keys_for_user(updated["id"])),
    }
