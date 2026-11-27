import sqlite3
import threading
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS api_keys (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    key_hash TEXT NOT NULL UNIQUE,
    prefix TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    rate_limit_rpm INTEGER,
    quota_chars_per_day INTEGER,
    script_helper_allowed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    last_used_at TEXT,
    revoked_at TEXT
);

CREATE TABLE IF NOT EXISTS usage_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key_id INTEGER,
    ts TEXT NOT NULL,
    type TEXT NOT NULL,
    chars INTEGER NOT NULL,
    chunks INTEGER,
    model TEXT,
    voice TEXT,
    mode TEXT,
    format TEXT,
    cached INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    duration_s REAL,
    cost_estimate_usd REAL,
    request_id TEXT,
    text_len INTEGER,
    text_hash TEXT,
    input_tokens INTEGER,
    output_tokens INTEGER
);

CREATE TABLE IF NOT EXISTS content_modes (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    style TEXT,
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
    active INTEGER NOT NULL DEFAULT 1,
    builtin INTEGER NOT NULL DEFAULT 0,
    tempo TEXT,
    chunk_by TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS lexicon (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    term TEXT NOT NULL,
    replacement TEXT NOT NULL,
    type TEXT NOT NULL,
    mode_scope TEXT NOT NULL DEFAULT '',
    case_sensitive INTEGER NOT NULL DEFAULT 0,
    UNIQUE(term, mode_scope)
);

CREATE INDEX IF NOT EXISTS idx_usage_key_ts ON usage_log(key_id, ts);
CREATE INDEX IF NOT EXISTS idx_usage_ts ON usage_log(ts);
"""


class Database:
    def __init__(self, path: str) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        self.path = str(target)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA foreign_keys=ON")
            self._conn.executescript(SCHEMA)
            self._conn.commit()

    def query(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            return list(self._conn.execute(sql, params).fetchall())

    def query_one(self, sql: str, params: tuple = ()) -> sqlite3.Row | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def execute(self, sql: str, params: tuple = ()) -> int:
        with self._lock:
            cur = self._conn.execute(sql, params)
            self._conn.commit()
            return int(cur.lastrowid or 0)

    def executemany(self, sql: str, seq) -> None:
        with self._lock:
            self._conn.executemany(sql, seq)
            self._conn.commit()
