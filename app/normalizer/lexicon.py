import re
from dataclasses import dataclass
from pathlib import Path

import yaml

LEXICON_DIR = Path(__file__).resolve().parent.parent / "lexicon"


@dataclass
class LexEntry:
    term: str
    replacement: str
    type: str
    mode_scope: str = ""
    case_sensitive: bool = False
    source: str = "builtin"
    id: int | None = None


def load_builtin() -> list[LexEntry]:
    entries: list[LexEntry] = []
    for path in sorted(LEXICON_DIR.glob("*.yaml")):
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or []
        for item in raw:
            entries.append(
                LexEntry(
                    term=str(item["term"]),
                    replacement=str(item["replacement"]),
                    type=str(item.get("type") or "singkatan"),
                    mode_scope=str(item.get("mode_scope") or ""),
                    case_sensitive=bool(item.get("case_sensitive", False)),
                    source="builtin",
                )
            )
    return entries


def merge_lexicon(builtin: list[LexEntry], custom: list[LexEntry]) -> list[LexEntry]:
    """Custom rows win when term, type, and mode scope match."""
    overridden = {
        (item.term.casefold(), item.type, item.mode_scope): item for item in custom
    }
    merged: list[LexEntry] = []
    seen: set[tuple[str, str, str]] = set()
    for item in custom:
        key = (item.term.casefold(), item.type, item.mode_scope)
        if key in seen:
            continue
        seen.add(key)
        merged.append(item)
    for item in builtin:
        key = (item.term.casefold(), item.type, item.mode_scope)
        if key in overridden:
            continue
        merged.append(item)
    merged.sort(key=lambda entry: len(entry.term), reverse=True)
    return merged


def apply_lexicon(
    text: str,
    entries: list[LexEntry],
    *,
    mode_id: str | None,
    allow_singkatan: bool,
    allow_akronim: bool,
    allow_istilah: bool,
) -> str:
    allowed = set()
    if allow_singkatan:
        allowed.add("singkatan")
    if allow_akronim:
        allowed.add("akronim")
    if allow_istilah:
        allowed.add("istilah")
    for entry in entries:
        if entry.type not in allowed:
            continue
        if entry.mode_scope and entry.mode_scope != (mode_id or ""):
            continue
        flags = 0 if entry.case_sensitive else re.IGNORECASE
        # "dr" tidak boleh memakan gelar "Dr." Titik di "bgt." tetap tanda baca.
        tail = r"(?![\w.])" if entry.term.casefold() == "dr" else r"(?![\w])"
        pattern = re.compile(
            rf"(?<![\w]){re.escape(entry.term)}{tail}",
            flags,
        )
        text = pattern.sub(entry.replacement, text)
    return text
