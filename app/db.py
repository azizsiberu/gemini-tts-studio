import json
import sqlite3
import threading
from pathlib import Path
from typing import Any

from app.timeutil import iso_wib, wib_midnight

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'member',
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    last_login_at TEXT
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    user_agent TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);

CREATE TABLE IF NOT EXISTS api_keys (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    key_hash TEXT NOT NULL UNIQUE,
    prefix TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    rate_limit_rpm INTEGER,
    quota_chars_per_day INTEGER,
    script_helper_allowed INTEGER NOT NULL DEFAULT 0,
    user_id INTEGER,
    created_at TEXT NOT NULL,
    last_used_at TEXT,
    revoked_at TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS usage_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key_id INTEGER,
    ts TEXT NOT NULL,
    type TEXT NOT NULL,
    chars INTEGER NOT NULL DEFAULT 0,
    chunks INTEGER NOT NULL DEFAULT 0,
    model TEXT,
    voice TEXT,
    mode TEXT,
    format TEXT,
    cached INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    duration_s REAL,
    cost_estimate_usd REAL,
    request_id TEXT,
    input_tokens INTEGER,
    output_tokens INTEGER
);

CREATE INDEX IF NOT EXISTS idx_usage_key_ts ON usage_log(key_id, ts);
CREATE INDEX IF NOT EXISTS idx_usage_ts ON usage_log(ts);

CREATE TABLE IF NOT EXISTS content_modes (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    style TEXT,
    style_en TEXT,
    default_voice TEXT,
    default_voice_2 TEXT,
    default_expression TEXT,
    paragraph_gap_ms INTEGER,
    chapter_gap_ms INTEGER,
    pause_rules TEXT,
    normalizer_profile TEXT,
    recommended_model TEXT,
    recommended_format TEXT,
    max_text_chars INTEGER,
    multi_speaker INTEGER NOT NULL DEFAULT 0,
    sample_text TEXT,
    chunking TEXT,
    active INTEGER NOT NULL DEFAULT 1,
    builtin INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS mode_flags (
    id TEXT PRIMARY KEY,
    active INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS lexicon (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    term TEXT NOT NULL,
    replacement TEXT NOT NULL,
    type TEXT NOT NULL,
    mode_scope TEXT,
    case_sensitive INTEGER NOT NULL DEFAULT 0
);
"""


class Database:
    def __init__(self, path: str) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        self.path = str(target)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.executescript(SCHEMA)
        cols = {row["name"] for row in self._conn.execute("PRAGMA table_info(api_keys)").fetchall()}
        if "user_id" not in cols:
            self._conn.execute("ALTER TABLE api_keys ADD COLUMN user_id INTEGER")
        self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _all(self, sql: str, params: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
        with self._lock:
            return list(self._conn.execute(sql, params).fetchall())

    def _one(self, sql: str, params: tuple[Any, ...] = ()) -> sqlite3.Row | None:
        with self._lock:
            return self._conn.execute(sql, params).fetchone()

    def _exec(self, sql: str, params: tuple[Any, ...] = ()) -> int:
        with self._lock:
            cur = self._conn.execute(sql, params)
            self._conn.commit()
            return int(cur.lastrowid or 0)

    def ping(self) -> bool:
        row = self._one("SELECT 1 AS ok")
        return bool(row and row["ok"] == 1)

    def create_key(
        self,
        *,
        name: str,
        key_hash: str,
        prefix: str,
        rate_limit_rpm: int | None,
        quota_chars_per_day: int | None,
        script_helper_allowed: bool,
        user_id: int | None = None,
    ) -> int:
        return self._exec(
            """
            INSERT INTO api_keys (
                name, key_hash, prefix, active, rate_limit_rpm, quota_chars_per_day,
                script_helper_allowed, user_id, created_at
            ) VALUES (?, ?, ?, 1, ?, ?, ?, ?, ?)
            """,
            (
                name,
                key_hash,
                prefix,
                rate_limit_rpm,
                quota_chars_per_day,
                1 if script_helper_allowed else 0,
                user_id,
                iso_wib(),
            ),
        )

    def list_keys(self) -> list[sqlite3.Row]:
        return self._all("SELECT * FROM api_keys ORDER BY id ASC")

    def list_keys_for_user(self, user_id: int) -> list[sqlite3.Row]:
        return self._all("SELECT * FROM api_keys WHERE user_id = ? ORDER BY id DESC", (user_id,))

    def find_active_key_for_user(self, user_id: int) -> sqlite3.Row | None:
        return self._one(
            """
            SELECT * FROM api_keys
            WHERE user_id = ? AND active = 1 AND revoked_at IS NULL
            ORDER BY id ASC
            LIMIT 1
            """,
            (user_id,),
        )

    def count_users(self) -> int:
        row = self._one("SELECT COUNT(*) AS total FROM users")
        return int(row["total"] if row else 0)

    def create_user(
        self,
        *,
        email: str,
        name: str,
        password_hash: str,
        role: str = "member",
    ) -> int:
        return self._exec(
            """
            INSERT INTO users (email, name, password_hash, role, active, created_at)
            VALUES (?, ?, ?, ?, 1, ?)
            """,
            (email, name, password_hash, role, iso_wib()),
        )

    def get_user(self, user_id: int) -> sqlite3.Row | None:
        return self._one("SELECT * FROM users WHERE id = ?", (user_id,))

    def find_user_by_email(self, email: str) -> sqlite3.Row | None:
        return self._one("SELECT * FROM users WHERE email = ?", (email,))

    def list_users(self) -> list[sqlite3.Row]:
        return self._all("SELECT * FROM users ORDER BY id ASC")

    def update_user(self, user_id: int, fields: dict[str, Any]) -> None:
        allowed = {"name", "password_hash", "role", "active", "last_login_at"}
        sets = []
        params: list[Any] = []
        for key, value in fields.items():
            if key not in allowed:
                continue
            if key == "active" and not isinstance(value, int):
                value = 1 if value else 0
            sets.append(f"{key} = ?")
            params.append(value)
        if not sets:
            return
        params.append(user_id)
        self._exec(f"UPDATE users SET {', '.join(sets)} WHERE id = ?", tuple(params))

    def touch_user_login(self, user_id: int) -> None:
        self.update_user(user_id, {"last_login_at": iso_wib()})

    def create_session(
        self,
        *,
        token_hash: str,
        user_id: int,
        expires_at: str,
        user_agent: str = "",
    ) -> None:
        self._exec(
            """
            INSERT INTO sessions (token_hash, user_id, created_at, expires_at, user_agent)
            VALUES (?, ?, ?, ?, ?)
            """,
            (token_hash, user_id, iso_wib(), expires_at, user_agent[:200]),
        )

    def find_session(self, token_hash: str) -> sqlite3.Row | None:
        return self._one("SELECT * FROM sessions WHERE token_hash = ?", (token_hash,))

    def delete_session(self, token_hash: str) -> None:
        self._exec("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))

    def delete_user_sessions(self, user_id: int) -> None:
        self._exec("DELETE FROM sessions WHERE user_id = ?", (user_id,))

    def get_key(self, key_id: int) -> sqlite3.Row | None:
        return self._one("SELECT * FROM api_keys WHERE id = ?", (key_id,))

    def find_key_by_hash(self, key_hash: str) -> sqlite3.Row | None:
        return self._one("SELECT * FROM api_keys WHERE key_hash = ?", (key_hash,))

    def update_key(self, key_id: int, fields: dict[str, Any]) -> None:
        allowed = {
            "name",
            "active",
            "rate_limit_rpm",
            "quota_chars_per_day",
            "script_helper_allowed",
            "last_used_at",
            "revoked_at",
        }
        sets = []
        params: list[Any] = []
        for key, value in fields.items():
            if key not in allowed:
                continue
            sets.append(f"{key} = ?")
            params.append(value)
        if not sets:
            return
        params.append(key_id)
        self._exec(f"UPDATE api_keys SET {', '.join(sets)} WHERE id = ?", tuple(params))

    def touch_key(self, key_id: int) -> None:
        self.update_key(key_id, {"last_used_at": iso_wib()})

    def add_usage(
        self,
        *,
        key_id: int | None,
        type_: str,
        chars: int,
        chunks: int,
        model: str | None,
        voice: str | None,
        mode: str | None,
        format_: str | None,
        cached: bool,
        status: str,
        duration_s: float | None,
        cost_estimate_usd: float | None,
        request_id: str | None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
    ) -> None:
        self._exec(
            """
            INSERT INTO usage_log (
                key_id, ts, type, chars, chunks, model, voice, mode, format,
                cached, status, duration_s, cost_estimate_usd, request_id,
                input_tokens, output_tokens
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                key_id,
                iso_wib(),
                type_,
                chars,
                chunks,
                model,
                voice,
                mode,
                format_,
                1 if cached else 0,
                status,
                duration_s,
                cost_estimate_usd,
                request_id,
                input_tokens,
                output_tokens,
            ),
        )

    def chars_used_since(self, key_id: int, type_: str, since_iso: str) -> int:
        row = self._one(
            """
            SELECT COALESCE(SUM(chars), 0) AS total
            FROM usage_log
            WHERE key_id = ? AND type = ? AND status = 'ok' AND cached = 0 AND ts >= ?
            """,
            (key_id, type_, since_iso),
        )
        return int(row["total"] if row else 0)

    def cost_since(self, since_iso: str) -> float:
        row = self._one(
            """
            SELECT COALESCE(SUM(cost_estimate_usd), 0) AS total
            FROM usage_log
            WHERE status = 'ok' AND cached = 0 AND ts >= ?
            """,
            (since_iso,),
        )
        return float(row["total"] if row else 0)

    def usage_for_key(self, key_id: int, since_iso: str | None, until_iso: str | None) -> list[sqlite3.Row]:
        sql = "SELECT * FROM usage_log WHERE key_id = ?"
        params: list[Any] = [key_id]
        if since_iso:
            sql += " AND ts >= ?"
            params.append(since_iso)
        if until_iso:
            sql += " AND ts <= ?"
            params.append(until_iso)
        sql += " ORDER BY id DESC LIMIT 500"
        return self._all(sql, tuple(params))

    def usage_rows_since(self, since_iso: str) -> list[sqlite3.Row]:
        return self._all(
            "SELECT * FROM usage_log WHERE ts >= ? ORDER BY ts ASC",
            (since_iso,),
        )

    def insert_mode(self, payload: dict[str, Any]) -> None:
        rules = payload.get("pause_rules") or []
        self._exec(
            """
            INSERT INTO content_modes (
                id, name, description, style, style_en, default_voice, default_voice_2,
                default_expression, paragraph_gap_ms, chapter_gap_ms, pause_rules,
                normalizer_profile, recommended_model, recommended_format, max_text_chars,
                multi_speaker, sample_text, chunking, active, builtin
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
            """,
            (
                payload["id"],
                payload["name"],
                payload.get("description") or "",
                payload.get("style") or "",
                payload.get("style_en") or "",
                payload.get("default_voice") or "dewasa_laki",
                payload.get("default_voice_2"),
                payload.get("default_expression") or "normal",
                int(payload.get("paragraph_gap_ms") or 0),
                int(payload.get("chapter_gap_ms") or 0),
                json.dumps(rules, ensure_ascii=False),
                payload.get("normalizer_profile") or "umum",
                payload.get("recommended_model") or "",
                payload.get("recommended_format") or "wav",
                payload.get("max_text_chars"),
                1 if payload.get("multi_speaker") else 0,
                payload.get("sample_text") or "",
                payload.get("chunking") or "sentence",
                1 if payload.get("active", True) else 0,
            ),
        )

    def update_mode(self, mode_id: str, fields: dict[str, Any]) -> None:
        mapping = {
            "name": "name",
            "description": "description",
            "style": "style",
            "style_en": "style_en",
            "default_voice": "default_voice",
            "default_voice_2": "default_voice_2",
            "default_expression": "default_expression",
            "paragraph_gap_ms": "paragraph_gap_ms",
            "chapter_gap_ms": "chapter_gap_ms",
            "normalizer_profile": "normalizer_profile",
            "recommended_model": "recommended_model",
            "recommended_format": "recommended_format",
            "max_text_chars": "max_text_chars",
            "sample_text": "sample_text",
            "chunking": "chunking",
            "active": "active",
            "multi_speaker": "multi_speaker",
        }
        sets = []
        params: list[Any] = []
        for key, column in mapping.items():
            if key not in fields:
                continue
            value = fields[key]
            if key in {"active", "multi_speaker"} and not isinstance(value, int):
                value = 1 if value else 0
            sets.append(f"{column} = ?")
            params.append(value)
        if "pause_rules" in fields:
            sets.append("pause_rules = ?")
            params.append(json.dumps(fields["pause_rules"] or [], ensure_ascii=False))
        if not sets:
            return
        params.append(mode_id)
        self._exec(f"UPDATE content_modes SET {', '.join(sets)} WHERE id = ?", tuple(params))

    def delete_mode(self, mode_id: str) -> None:
        self._exec("DELETE FROM content_modes WHERE id = ? AND builtin = 0", (mode_id,))

    def list_custom_modes(self) -> list[sqlite3.Row]:
        return self._all("SELECT * FROM content_modes ORDER BY id ASC")

    def get_custom_mode(self, mode_id: str) -> sqlite3.Row | None:
        return self._one("SELECT * FROM content_modes WHERE id = ?", (mode_id,))

    def set_mode_flag(self, mode_id: str, active: bool) -> None:
        self._exec(
            """
            INSERT INTO mode_flags (id, active) VALUES (?, ?)
            ON CONFLICT(id) DO UPDATE SET active = excluded.active
            """,
            (mode_id, 1 if active else 0),
        )

    def mode_flags(self) -> dict[str, bool]:
        rows = self._all("SELECT id, active FROM mode_flags")
        return {row["id"]: bool(row["active"]) for row in rows}

    def insert_lexicon(
        self,
        *,
        term: str,
        replacement: str,
        type_: str,
        mode_scope: str | None,
        case_sensitive: bool,
    ) -> int:
        return self._exec(
            """
            INSERT INTO lexicon (term, replacement, type, mode_scope, case_sensitive)
            VALUES (?, ?, ?, ?, ?)
            """,
            (term, replacement, type_, mode_scope or "", 1 if case_sensitive else 0),
        )

    def update_lexicon(self, entry_id: int, fields: dict[str, Any]) -> None:
        mapping = {
            "term": "term",
            "replacement": "replacement",
            "type": "type",
            "mode_scope": "mode_scope",
            "case_sensitive": "case_sensitive",
        }
        sets = []
        params: list[Any] = []
        for key, column in mapping.items():
            if key not in fields:
                continue
            value = fields[key]
            if key == "case_sensitive" and not isinstance(value, int):
                value = 1 if value else 0
            sets.append(f"{column} = ?")
            params.append(value)
        if not sets:
            return
        params.append(entry_id)
        self._exec(f"UPDATE lexicon SET {', '.join(sets)} WHERE id = ?", tuple(params))

    def delete_lexicon(self, entry_id: int) -> None:
        self._exec("DELETE FROM lexicon WHERE id = ?", (entry_id,))

    def list_lexicon(self) -> list[sqlite3.Row]:
        return self._all("SELECT * FROM lexicon ORDER BY id ASC")

    def get_lexicon(self, entry_id: int) -> sqlite3.Row | None:
        return self._one("SELECT * FROM lexicon WHERE id = ?", (entry_id,))


def today_start_iso() -> str:
    return wib_midnight(0).isoformat(timespec="seconds")


def month_start_iso() -> str:
    now = wib_midnight(0)
    start = now.replace(day=1)
    return start.isoformat(timespec="seconds")
