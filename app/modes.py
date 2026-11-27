import json
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from app.db import Database
from app.timeutil import iso_wib

MODE_PATH = Path(__file__).resolve().parent / "modes.yaml"
STYLE_LIMIT = 500
CUSTOM_STYLE_LIMIT = 300


@dataclass
class ContentMode:
    id: str
    name: str
    description: str = ""
    style: str = ""
    default_voice: str = "dewasa_laki"
    default_voice_2: str | None = None
    default_expression: str = "normal"
    paragraph_gap_ms: int = 0
    chapter_gap_ms: int = 0
    pause_rules: list[str] = field(default_factory=list)
    normalizer_profile: str = "umum"
    recommended_model: str = "gemini-3.8-flash-lite-tts"
    recommended_format: str = "mp3"
    max_text_chars: int | None = None
    multi_speaker: bool = False
    sample_text: str = ""
    active: bool = True
    builtin: bool = False
    tempo: str = ""
    chunk_by: str = "sentence"

    def public_dict(self, sample_url: str | None = None) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "style": self.style,
            "default_voice": self.default_voice,
            "default_voice_2": self.default_voice_2,
            "default_expression": self.default_expression,
            "paragraph_gap_ms": self.paragraph_gap_ms,
            "chapter_gap_ms": self.chapter_gap_ms,
            "pause_rules": self.pause_rules,
            "normalizer_profile": self.normalizer_profile,
            "recommended_model": self.recommended_model,
            "recommended_format": self.recommended_format,
            "max_text_chars": self.max_text_chars,
            "multi_speaker": self.multi_speaker,
            "sample_text": self.sample_text,
            "sample_audio_url": sample_url,
            "active": self.active,
            "builtin": self.builtin,
            "tempo": self.tempo,
            "chunk_by": self.chunk_by,
        }


def load_yaml_modes(path: Path | None = None) -> dict[str, ContentMode]:
    raw = yaml.safe_load((path or MODE_PATH).read_text(encoding="utf-8")) or {}
    modes: dict[str, ContentMode] = {}
    for key, item in raw.items():
        modes[key] = _from_mapping(key, item, builtin=True, active=True)
    return modes


def _from_mapping(key: str, item: dict, builtin: bool, active: bool | None = None) -> ContentMode:
    rules = item.get("pause_rules") or []
    if isinstance(rules, str):
        rules = json.loads(rules)
    return ContentMode(
        id=key,
        name=item.get("name") or key,
        description=item.get("description") or "",
        style=item.get("style") or "",
        default_voice=item.get("default_voice") or "dewasa_laki",
        default_voice_2=item.get("default_voice_2") or None,
        default_expression=item.get("default_expression") or "normal",
        paragraph_gap_ms=int(item.get("paragraph_gap_ms") or 0),
        chapter_gap_ms=int(item.get("chapter_gap_ms") or 0),
        pause_rules=list(rules),
        normalizer_profile=item.get("normalizer_profile") or "umum",
        recommended_model=item.get("recommended_model") or "gemini-3.8-flash-lite-tts",
        recommended_format=item.get("recommended_format") or "mp3",
        max_text_chars=item.get("max_text_chars"),
        multi_speaker=bool(item.get("multi_speaker")),
        sample_text=item.get("sample_text") or "",
        active=bool(item.get("active", True) if active is None else active),
        builtin=builtin,
        tempo=item.get("tempo") or "",
        chunk_by=item.get("chunk_by") or ("turn" if item.get("multi_speaker") else "sentence"),
    )


class ModeStore:
    def __init__(self, db: Database, builtin: dict[str, ContentMode] | None = None) -> None:
        self.db = db
        self.builtin = builtin if builtin is not None else load_yaml_modes()
        self.sync_builtin()

    def sync_builtin(self) -> None:
        for mode in self.builtin.values():
            existing = self.db.query_one("SELECT active FROM content_modes WHERE id = ?", (mode.id,))
            active = int(existing["active"]) if existing else 1
            payload = (
                mode.id,
                mode.name,
                mode.description,
                mode.style,
                mode.default_voice,
                mode.default_voice_2,
                mode.default_expression,
                mode.paragraph_gap_ms,
                mode.chapter_gap_ms,
                json.dumps(mode.pause_rules, ensure_ascii=False),
                mode.normalizer_profile,
                mode.recommended_model,
                mode.recommended_format,
                mode.max_text_chars,
                int(mode.multi_speaker),
                mode.sample_text,
                active,
                1,
                mode.tempo,
                mode.chunk_by,
                iso_wib(),
            )
            self.db.execute(
                """
                INSERT INTO content_modes (
                    id, name, description, style, default_voice, default_voice_2,
                    default_expression, paragraph_gap_ms, chapter_gap_ms, pause_rules,
                    normalizer_profile, recommended_model, recommended_format, max_text_chars,
                    multi_speaker, sample_text, active, builtin, tempo, chunk_by, updated_at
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
                    builtin=1,
                    tempo=excluded.tempo,
                    chunk_by=excluded.chunk_by,
                    updated_at=excluded.updated_at
                """,
                payload,
            )

    def get(self, mode_id: str) -> ContentMode | None:
        row = self.db.query_one("SELECT * FROM content_modes WHERE id = ?", (mode_id,))
        if row is None:
            return None
        return self._row(row)

    def all(self) -> list[ContentMode]:
        rows = self.db.query("SELECT * FROM content_modes ORDER BY builtin DESC, name")
        return [self._row(row) for row in rows]

    def active(self) -> list[ContentMode]:
        return [mode for mode in self.all() if mode.active]

    def _row(self, row) -> ContentMode:
        rules = json.loads(row["pause_rules"] or "[]")
        return ContentMode(
            id=row["id"],
            name=row["name"],
            description=row["description"] or "",
            style=row["style"] or "",
            default_voice=row["default_voice"] or "dewasa_laki",
            default_voice_2=row["default_voice_2"],
            default_expression=row["default_expression"] or "normal",
            paragraph_gap_ms=int(row["paragraph_gap_ms"] or 0),
            chapter_gap_ms=int(row["chapter_gap_ms"] or 0),
            pause_rules=rules,
            normalizer_profile=row["normalizer_profile"] or "umum",
            recommended_model=row["recommended_model"] or "gemini-3.8-flash-lite-tts",
            recommended_format=row["recommended_format"] or "mp3",
            max_text_chars=row["max_text_chars"],
            multi_speaker=bool(row["multi_speaker"]),
            sample_text=row["sample_text"] or "",
            active=bool(row["active"]),
            builtin=bool(row["builtin"]),
            tempo=row["tempo"] or "",
            chunk_by=row["chunk_by"] or "sentence",
        )


def compose_style(
    base: str | None,
    mode_style: str | None,
    expression_style: str | None,
    custom: str | None,
) -> str:
    parts: list[str] = []
    if base and base.strip():
        parts.append(base.strip().rstrip("."))
    if custom and custom.strip():
        parts.append(custom.strip().rstrip("."))
    else:
        if mode_style and mode_style.strip():
            parts.append(mode_style.strip().rstrip("."))
        if expression_style and expression_style.strip():
            parts.append(expression_style.strip().rstrip("."))
    text = ". ".join(parts)
    if len(text) > STYLE_LIMIT:
        text = text[:STYLE_LIMIT].rstrip()
    return text


def effective_expression(requested: str | None, mode: ContentMode | None, custom: str | None) -> str | None:
    if custom and custom.strip():
        return None
    if requested:
        return requested
    if mode is not None:
        return mode.default_expression
    return None
