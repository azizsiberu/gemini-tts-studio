import json
import re

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from app.errors import APIError
from app.normalizer import PROFILES
from app.presets import EXPRESSIONS
from app.routers.tts import new_request_id
from app.security import generate_api_key, require_admin
from app.timeutil import iso_wib, start_of_day_iso
from app.tts_service import Actor, TTSJob, _used_chars

router = APIRouter()
_MODE_ID = re.compile(r"^[a-z][a-z0-9_]{1,40}$")


def _admin(request: Request) -> None:
    require_admin(request.headers, request.app.state.settings.admin_secret)


class KeyCreate(BaseModel):
    model_config = ConfigDict(extra="ignore")
    name: str
    rate_limit_rpm: int | None = None
    quota_chars_per_day: int | None = None
    script_helper_allowed: bool = False


class KeyPatch(BaseModel):
    model_config = ConfigDict(extra="ignore")
    name: str | None = None
    active: bool | None = None
    rate_limit_rpm: int | None = None
    quota_chars_per_day: int | None = None
    script_helper_allowed: bool | None = None


class LexiconBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    term: str
    replacement: str
    type: str = "singkatan"
    mode_scope: str = ""
    case_sensitive: bool = False


class ModeBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str | None = None
    name: str | None = None
    description: str | None = None
    style: str | None = None
    default_voice: str | None = None
    default_voice_2: str | None = None
    default_expression: str | None = None
    paragraph_gap_ms: int | None = None
    chapter_gap_ms: int | None = None
    pause_rules: list[str] | None = None
    normalizer_profile: str | None = None
    recommended_model: str | None = None
    recommended_format: str | None = None
    max_text_chars: int | None = None
    multi_speaker: bool | None = None
    sample_text: str | None = None
    tempo: str | None = None
    chunk_by: str | None = None
    active: bool | None = None
    duplicate_from: str | None = None


class PreviewBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    mode: str | None = None
    text: str | None = None
    voice: str | None = None
    format: str = "wav"


def _key_dict(row, db) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "prefix": row["prefix"],
        "active": bool(row["active"]) and not row["revoked_at"],
        "revoked": bool(row["revoked_at"]),
        "rate_limit_rpm": row["rate_limit_rpm"],
        "quota_chars_per_day": row["quota_chars_per_day"],
        "script_helper_allowed": bool(row["script_helper_allowed"]),
        "created_at": row["created_at"],
        "last_used_at": row["last_used_at"],
        "used_chars_today": _used_chars(db, row["id"], "tts"),
    }


@router.post("/api/keys")
def create_key(body: KeyCreate, request: Request):
    _admin(request)
    name = body.name.strip()
    if not name:
        raise APIError(400, "invalid_request", "Nama key wajib diisi.")
    token, prefix, digest = generate_api_key()
    created = iso_wib()
    key_id = request.app.state.db.execute(
        """
        INSERT INTO api_keys (
            name, key_hash, prefix, active, rate_limit_rpm, quota_chars_per_day,
            script_helper_allowed, created_at
        ) VALUES (?, ?, ?, 1, ?, ?, ?, ?)
        """,
        (
            name,
            digest,
            prefix,
            body.rate_limit_rpm,
            body.quota_chars_per_day,
            int(body.script_helper_allowed),
            created,
        ),
    )
    return {
        "id": key_id,
        "name": name,
        "key": token,
        "prefix": prefix,
        "active": True,
        "rate_limit_rpm": body.rate_limit_rpm,
        "quota_chars_per_day": body.quota_chars_per_day,
        "script_helper_allowed": body.script_helper_allowed,
        "created_at": created,
    }


@router.get("/api/keys")
def list_keys(request: Request):
    _admin(request)
    db = request.app.state.db
    rows = db.query("SELECT * FROM api_keys ORDER BY id DESC")
    return {"keys": [_key_dict(row, db) for row in rows]}


@router.patch("/api/keys/{key_id}")
def patch_key(key_id: int, body: KeyPatch, request: Request):
    _admin(request)
    db = request.app.state.db
    row = db.query_one("SELECT * FROM api_keys WHERE id = ?", (key_id,))
    if row is None:
        raise APIError(400, "invalid_request", "Key tidak ditemukan.")
    if row["revoked_at"]:
        raise APIError(400, "invalid_request", "Key ini sudah di-revoke.")
    name = body.name.strip() if body.name is not None else row["name"]
    active = row["active"] if body.active is None else int(body.active)
    rpm = row["rate_limit_rpm"] if body.rate_limit_rpm is None else body.rate_limit_rpm
    quota = row["quota_chars_per_day"] if body.quota_chars_per_day is None else body.quota_chars_per_day
    script_ok = (
        row["script_helper_allowed"]
        if body.script_helper_allowed is None
        else int(body.script_helper_allowed)
    )
    db.execute(
        """
        UPDATE api_keys
        SET name = ?, active = ?, rate_limit_rpm = ?, quota_chars_per_day = ?, script_helper_allowed = ?
        WHERE id = ?
        """,
        (name, active, rpm, quota, script_ok, key_id),
    )
    updated = db.query_one("SELECT * FROM api_keys WHERE id = ?", (key_id,))
    return _key_dict(updated, db)


@router.delete("/api/keys/{key_id}")
def delete_key(key_id: int, request: Request):
    _admin(request)
    db = request.app.state.db
    row = db.query_one("SELECT * FROM api_keys WHERE id = ?", (key_id,))
    if row is None:
        raise APIError(400, "invalid_request", "Key tidak ditemukan.")
    if not row["revoked_at"]:
        db.execute(
            "UPDATE api_keys SET active = 0, revoked_at = ? WHERE id = ?",
            (iso_wib(), key_id),
        )
    updated = db.query_one("SELECT * FROM api_keys WHERE id = ?", (key_id,))
    return _key_dict(updated, db)


@router.get("/api/keys/{key_id}/usage")
def key_usage(key_id: int, request: Request, date_from: str | None = None, date_to: str | None = None):
    _admin(request)
    db = request.app.state.db
    if db.query_one("SELECT id FROM api_keys WHERE id = ?", (key_id,)) is None:
        raise APIError(400, "invalid_request", "Key tidak ditemukan.")
    sql = "SELECT * FROM usage_log WHERE key_id = ?"
    params: list = [key_id]
    if date_from:
        sql += " AND ts >= ?"
        params.append(date_from)
    if date_to:
        sql += " AND ts <= ?"
        params.append(date_to + "T23:59:59+07:00")
    sql += " ORDER BY id DESC LIMIT 500"
    rows = db.query(sql, tuple(params))
    return {"usage": [_usage_dict(row) for row in rows]}


@router.get("/api/usage")
def usage_summary(request: Request):
    _admin(request)
    db = request.app.state.db
    today = start_of_day_iso()
    month = iso_wib()[:7]
    return {
        "today": _window(db, "ts >= ?", (today,)),
        "month": _window(db, "ts >= ?", (month + "-01T00:00:00+07:00",)),
        "per_day": _per_day(db),
    }


@router.post("/api/modes")
def create_mode(body: ModeBody, request: Request):
    _admin(request)
    base = {}
    if body.duplicate_from:
        source = request.app.state.modes.get(body.duplicate_from)
        if source is None:
            raise APIError(400, "invalid_mode", "Mode sumber tidak ditemukan.")
        base = source.public_dict()
    data = {**base, **body.model_dump(exclude_none=True)}
    data.pop("duplicate_from", None)
    data.pop("sample_audio_url", None)
    data.pop("builtin", None)
    mode_id = (data.get("id") or "").strip()
    if not _MODE_ID.match(mode_id):
        raise APIError(400, "invalid_request", "Id mode harus huruf kecil, angka, atau garis bawah.")
    if request.app.state.modes.get(mode_id) is not None:
        raise APIError(400, "invalid_request", "Id mode sudah dipakai.")
    _validate_mode_fields(data, request)
    _save_mode(request, mode_id, data, builtin=False)
    return request.app.state.modes.get(mode_id).public_dict()


@router.patch("/api/modes/{mode_id}")
def patch_mode(mode_id: str, body: ModeBody, request: Request):
    _admin(request)
    current = request.app.state.modes.get(mode_id)
    if current is None:
        raise APIError(400, "invalid_mode", "Mode tidak ditemukan.")
    sent = body.model_fields_set - {"id", "duplicate_from"}
    if current.builtin and sent - {"active"}:
        raise APIError(
            400,
            "invalid_request",
            "Mode bawaan hanya bisa dinonaktifkan. Duplikasi dulu kalau ingin mengubah isinya.",
        )
    data = current.public_dict()
    data.update(body.model_dump(exclude_unset=True))
    data["id"] = mode_id
    if not current.builtin:
        _validate_mode_fields(data, request)
    _save_mode(request, mode_id, data, builtin=current.builtin)
    return request.app.state.modes.get(mode_id).public_dict()


@router.delete("/api/modes/{mode_id}")
def delete_mode(mode_id: str, request: Request):
    _admin(request)
    current = request.app.state.modes.get(mode_id)
    if current is None:
        raise APIError(400, "invalid_mode", "Mode tidak ditemukan.")
    if current.builtin:
        raise APIError(400, "invalid_request", "Mode bawaan tidak bisa dihapus.")
    request.app.state.db.execute("DELETE FROM content_modes WHERE id = ?", (mode_id,))
    return {"deleted": mode_id}


@router.get("/api/lexicon")
def list_lexicon(request: Request, include_builtin: bool = False):
    _admin(request)
    custom = [
        {
            "id": entry.id,
            "term": entry.term,
            "replacement": entry.replacement,
            "type": entry.type,
            "mode_scope": entry.mode_scope,
            "case_sensitive": entry.case_sensitive,
            "source": "custom",
        }
        for entry in request.app.state.lexicon.custom_entries()
    ]
    if not include_builtin:
        return {"entries": custom}
    builtin = [
        {
            "id": None,
            "term": entry.term,
            "replacement": entry.replacement,
            "type": entry.type,
            "mode_scope": entry.mode_scope,
            "case_sensitive": entry.case_sensitive,
            "source": "builtin",
        }
        for entry in request.app.state.lexicon.builtin
    ]
    return {"entries": custom + builtin}


@router.post("/api/lexicon")
def create_lexicon(body: LexiconBody, request: Request):
    _admin(request)
    _check_lex(body)
    db = request.app.state.db
    try:
        entry_id = db.execute(
            """
            INSERT INTO lexicon (term, replacement, type, mode_scope, case_sensitive)
            VALUES (?, ?, ?, ?, ?)
            """,
            (body.term.strip(), body.replacement.strip(), body.type, body.mode_scope or "", int(body.case_sensitive)),
        )
    except Exception as exc:
        raise APIError(400, "invalid_request", "Entri kamus ini sudah ada.") from exc
    return {"id": entry_id, **body.model_dump()}


@router.patch("/api/lexicon/{entry_id}")
def patch_lexicon(entry_id: int, body: LexiconBody, request: Request):
    _admin(request)
    _check_lex(body)
    db = request.app.state.db
    if db.query_one("SELECT id FROM lexicon WHERE id = ?", (entry_id,)) is None:
        raise APIError(400, "invalid_request", "Entri kamus tidak ditemukan.")
    db.execute(
        """
        UPDATE lexicon
        SET term = ?, replacement = ?, type = ?, mode_scope = ?, case_sensitive = ?
        WHERE id = ?
        """,
        (body.term.strip(), body.replacement.strip(), body.type, body.mode_scope or "", int(body.case_sensitive), entry_id),
    )
    return {"id": entry_id, **body.model_dump()}


@router.delete("/api/lexicon/{entry_id}")
def delete_lexicon(entry_id: int, request: Request):
    _admin(request)
    db = request.app.state.db
    if db.query_one("SELECT id FROM lexicon WHERE id = ?", (entry_id,)) is None:
        raise APIError(400, "invalid_request", "Entri kamus tidak ditemukan.")
    db.execute("DELETE FROM lexicon WHERE id = ?", (entry_id,))
    return {"deleted": entry_id}


@router.post("/api/admin/preview")
def preview(body: PreviewBody, request: Request):
    _admin(request)
    mode = request.app.state.modes.get(body.mode) if body.mode else None
    text = (body.text or (mode.sample_text if mode else "") or "").strip()
    if not text:
        raise APIError(400, "invalid_request", "Teks kosong.")
    job = TTSJob(text=text, mode=body.mode, voice=body.voice, format=body.format)
    result = request.app.state.tts.synthesize(job, Actor(kind="admin", prefix="admin"), new_request_id())
    return {
        "id": result.request_id,
        "format": result.format,
        "duration_s": result.duration_s,
        "chars": result.chars,
        "chunks": result.chunks,
        "cached": result.cached,
        "model": result.model,
        "voice": result.voice,
        "mode": result.mode,
        "normalized_text": result.normalized_text,
        "warnings": result.warnings,
        "audio_base64": __import__("base64").b64encode(result.audio).decode("ascii"),
    }


def _check_lex(body: LexiconBody) -> None:
    if body.type not in {"singkatan", "akronim", "istilah", "gaul"}:
        raise APIError(400, "invalid_request", "Tipe kamus tidak dikenal.")
    if not body.term.strip() or not body.replacement.strip():
        raise APIError(400, "invalid_request", "Istilah dan pengganti wajib diisi.")


def _validate_mode_fields(data: dict, request: Request) -> None:
    if not (data.get("name") or "").strip():
        raise APIError(400, "invalid_request", "Nama mode wajib diisi.")
    if not (data.get("style") or "").strip():
        raise APIError(400, "invalid_request", "Style mode wajib diisi.")
    voice = data.get("default_voice") or "dewasa_laki"
    if voice not in request.app.state.presets:
        raise APIError(400, "invalid_request", "Preset default tidak dikenal.")
    second = data.get("default_voice_2")
    if second and second not in request.app.state.presets:
        raise APIError(400, "invalid_request", "Preset kedua tidak dikenal.")
    expression = data.get("default_expression") or "normal"
    if expression not in EXPRESSIONS:
        raise APIError(400, "invalid_request", "Ekspresi default tidak dikenal.")
    profile = data.get("normalizer_profile") or "umum"
    if profile not in PROFILES:
        raise APIError(400, "invalid_request", "Profil normalisasi tidak dikenal.")
    fmt = data.get("recommended_format") or "mp3"
    if fmt not in {"wav", "mp3", "ogg", "wav_8k_mulaw"}:
        raise APIError(400, "invalid_request", "Format yang disarankan tidak dikenal.")


def _save_mode(request: Request, mode_id: str, data: dict, builtin: bool) -> None:
    rules = data.get("pause_rules") or []
    request.app.state.db.execute(
        """
        INSERT INTO content_modes (
            id, name, description, style, default_voice, default_voice_2, default_expression,
            paragraph_gap_ms, chapter_gap_ms, pause_rules, normalizer_profile, recommended_model,
            recommended_format, max_text_chars, multi_speaker, sample_text, active, builtin,
            tempo, chunk_by, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            name=excluded.name,
            description=excluded.description,
            style=excluded.style,
            default_voice=excluded.default_voice,
            default_voice_2=excluded.default_voice_2,
            default_expression=excluded.default_expression,
            paragraph_gap_ms=excluded.paragraph_gap_ms,
            chapter_gap_ms=excluded.chapter_gap_ms,
            pause_rules=excluded.pause_rules,
            normalizer_profile=excluded.normalizer_profile,
            recommended_model=excluded.recommended_model,
            recommended_format=excluded.recommended_format,
            max_text_chars=excluded.max_text_chars,
            multi_speaker=excluded.multi_speaker,
            sample_text=excluded.sample_text,
            active=excluded.active,
            builtin=excluded.builtin,
            tempo=excluded.tempo,
            chunk_by=excluded.chunk_by,
            updated_at=excluded.updated_at
        """,
        (
            mode_id,
            data.get("name"),
            data.get("description") or "",
            data.get("style") or "",
            data.get("default_voice") or "dewasa_laki",
            data.get("default_voice_2"),
            data.get("default_expression") or "normal",
            int(data.get("paragraph_gap_ms") or 0),
            int(data.get("chapter_gap_ms") or 0),
            json.dumps(rules, ensure_ascii=False),
            data.get("normalizer_profile") or "umum",
            data.get("recommended_model") or request.app.state.settings.gemini_tts_model,
            data.get("recommended_format") or "mp3",
            data.get("max_text_chars"),
            int(bool(data.get("multi_speaker"))),
            data.get("sample_text") or "",
            int(bool(data.get("active", True))),
            int(builtin),
            data.get("tempo") or "",
            data.get("chunk_by") or "sentence",
            iso_wib(),
        ),
    )


def _usage_dict(row) -> dict:
    return {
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


def _window(db, clause: str, params: tuple) -> dict:
    row = db.query_one(
        f"""
        SELECT
            COUNT(*) AS requests,
            COALESCE(SUM(CASE WHEN type = 'tts' THEN chars ELSE 0 END), 0) AS tts_chars,
            COALESCE(SUM(CASE WHEN type = 'script' THEN chars ELSE 0 END), 0) AS script_chars,
            COALESCE(SUM(cost_estimate_usd), 0) AS cost_estimate_usd
        FROM usage_log
        WHERE status = 'ok' AND {clause}
        """,
        params,
    )
    return {
        "requests": int(row["requests"]),
        "tts_chars": int(row["tts_chars"]),
        "script_chars": int(row["script_chars"]),
        "cost_estimate_usd": float(row["cost_estimate_usd"]),
    }


def _per_day(db) -> list[dict]:
    rows = db.query(
        """
        SELECT substr(ts, 1, 10) AS day, key_id,
            COUNT(*) AS requests,
            COALESCE(SUM(CASE WHEN type = 'tts' THEN chars ELSE 0 END), 0) AS tts_chars,
            COALESCE(SUM(CASE WHEN type = 'script' THEN chars ELSE 0 END), 0) AS script_chars,
            COALESCE(SUM(cost_estimate_usd), 0) AS cost_estimate_usd
        FROM usage_log
        WHERE status = 'ok'
        GROUP BY day, key_id
        ORDER BY day DESC
        LIMIT 180
        """
    )
    return [
        {
            "date": row["day"],
            "key_id": row["key_id"],
            "requests": int(row["requests"]),
            "tts_chars": int(row["tts_chars"]),
            "script_chars": int(row["script_chars"]),
            "cost_estimate_usd": float(row["cost_estimate_usd"]),
        }
        for row in rows
    ]
