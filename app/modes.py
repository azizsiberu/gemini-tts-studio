import json
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from app.config import Settings
from app.db import Database
from app.presets import Preset, expression_style

MODE_PATH = Path(__file__).resolve().parent / "modes.yaml"
STYLE_LIMIT = 500
CUSTOM_STYLE_LIMIT = 300


@dataclass
class Mode:
    id: str
    name: str
    description: str
    style: str
    style_en: str
    default_voice: str
    default_voice_2: str
    default_expression: str
    paragraph_gap_ms: int
    chapter_gap_ms: int
    pause_rules: list[dict[str, str]]
    normalizer_profile: str
    recommended_model: str
    recommended_format: str
    max_text_chars: int | None
    multi_speaker: bool
    sample_text: str
    chunking: str
    active: bool
    builtin: bool

    def delivery(self, locale: str) -> str:
        if locale == "en" and self.style_en:
            return self.style_en
        return self.style


def _mode_from_yaml(mode_id: str, item: dict, settings: Settings) -> Mode:
    max_chars = item.get("max_text_chars")
    if mode_id == "audiobook":
        max_chars = settings.mode_max_text_chars_audiobook
    return Mode(
        id=mode_id,
        name=item["name"],
        description=item.get("description") or "",
        style=item.get("style") or "",
        style_en=item.get("style_en") or "",
        default_voice=item.get("default_voice") or "dewasa_laki",
        default_voice_2=item.get("default_voice_2") or "",
        default_expression=item.get("default_expression") or "normal",
        paragraph_gap_ms=int(item.get("paragraph_gap_ms") or 0),
        chapter_gap_ms=int(item.get("chapter_gap_ms") or 0),
        pause_rules=list(item.get("pause_rules") or []),
        normalizer_profile=item.get("normalizer_profile") or "umum",
        recommended_model=item.get("recommended_model") or settings.gemini_tts_model,
        recommended_format=item.get("recommended_format") or "wav",
        max_text_chars=int(max_chars) if max_chars else None,
        multi_speaker=bool(item.get("multi_speaker", False)),
        sample_text=item.get("sample_text") or "",
        chunking=item.get("chunking") or "sentence",
        active=True,
        builtin=True,
    )


def _mode_from_row(row, settings: Settings) -> Mode:
    rules = json.loads(row["pause_rules"] or "[]")
    max_chars = row["max_text_chars"]
    return Mode(
        id=row["id"],
        name=row["name"],
        description=row["description"] or "",
        style=row["style"] or "",
        style_en=row["style_en"] or "",
        default_voice=row["default_voice"] or "dewasa_laki",
        default_voice_2=row["default_voice_2"] or "",
        default_expression=row["default_expression"] or "normal",
        paragraph_gap_ms=int(row["paragraph_gap_ms"] or 0),
        chapter_gap_ms=int(row["chapter_gap_ms"] or 0),
        pause_rules=rules,
        normalizer_profile=row["normalizer_profile"] or "umum",
        recommended_model=row["recommended_model"] or settings.gemini_tts_model,
        recommended_format=row["recommended_format"] or "wav",
        max_text_chars=int(max_chars) if max_chars else None,
        multi_speaker=bool(row["multi_speaker"]),
        sample_text=row["sample_text"] or "",
        chunking=row["chunking"] or "sentence",
        active=bool(row["active"]),
        builtin=False,
    )


def load_builtin_modes(settings: Settings) -> dict[str, Mode]:
    raw = yaml.safe_load(MODE_PATH.read_text(encoding="utf-8")) or {}
    return {mode_id: _mode_from_yaml(mode_id, item, settings) for mode_id, item in raw.items()}


def load_modes(settings: Settings, db: Database) -> dict[str, Mode]:
    modes = load_builtin_modes(settings)
    flags = db.mode_flags()
    for mode_id, active in flags.items():
        if mode_id in modes:
            modes[mode_id].active = active
    for row in db.list_custom_modes():
        modes[row["id"]] = _mode_from_row(row, settings)
    return modes


def apply_pauses(text: str, mode: Mode | None) -> str:
    if mode is None:
        return text
    for rule in mode.pause_rules:
        pattern = rule.get("pattern") or ""
        repl = rule.get("replace") or ""
        try:
            text = re.sub(pattern, repl, text)
        except re.error:
            continue
    if mode.id == "iklan":
        text = re.sub(r"(?<![\w<])(Rp\.?\s*\d)", r"<short pause> \1", text)
        parts = re.split(r"(?<=[.!?])\s+", text.strip())
        if len(parts) >= 2 and not parts[-1].lstrip().startswith("<short pause>"):
            parts[-1] = "<short pause> " + parts[-1]
            text = " ".join(parts)
    return text


def build_style(
    *,
    preset: Preset | None,
    mode: Mode | None,
    expression: str | None,
    explicit_style: str | None,
    voice_name: str | None,
    locale: str,
) -> tuple[str, str | None]:
    parts: list[str] = []
    if preset is not None and not voice_name:
        parts.append(preset.style(locale))
    if explicit_style:
        parts.append(explicit_style.strip())
        used_expression = None
    else:
        if mode is not None:
            parts.append(mode.delivery(locale))
        expr = expression or (mode.default_expression if mode else None) or "normal"
        parts.append(expression_style(expr, locale))
        used_expression = expr
    cleaned = [part.strip().strip(".") for part in parts if part and part.strip()]
    text = ". ".join(cleaned)
    if len(text) > STYLE_LIMIT:
        text = text[:STYLE_LIMIT].rstrip()
    return text, used_expression
