import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from app.db import Database


@dataclass
class Entry:
    term: str
    replacement: str
    type: str
    mode_scope: str = ""
    case_sensitive: bool = False
    source: str = "builtin"
    id: int | None = None


def _load_file(path: Path) -> list[Entry]:
    if not path.is_file():
        return []
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    entries: list[Entry] = []
    for item in raw:
        entries.append(
            Entry(
                term=str(item["term"]),
                replacement=str(item["replacement"]),
                type=str(item.get("type") or "singkatan"),
                mode_scope=str(item.get("mode_scope") or ""),
                case_sensitive=bool(item.get("case_sensitive", False)),
                source="builtin",
            )
        )
    return entries


def load_builtin(directory: Path) -> list[Entry]:
    entries: list[Entry] = []
    if not directory.is_dir():
        return entries
    for path in sorted(directory.glob("*.yaml")):
        entries.extend(_load_file(path))
    return entries


DEFAULT_DIR = Path(__file__).resolve().parents[1] / "lexicon"


class Lexicon:
    def __init__(self, db: Database, directory: Path) -> None:
        self.db = db
        self.builtin = load_builtin(directory)

    def custom_entries(self) -> list[Entry]:
        rows = self.db.query(
            "SELECT id, term, replacement, type, mode_scope, case_sensitive FROM lexicon ORDER BY id"
        )
        return [
            Entry(
                term=row["term"],
                replacement=row["replacement"],
                type=row["type"],
                mode_scope=row["mode_scope"] or "",
                case_sensitive=bool(row["case_sensitive"]),
                source="custom",
                id=row["id"],
            )
            for row in rows
        ]

    def entries_for(self, mode_id: str | None, allowed_types: set[str]) -> list[Entry]:
        merged: dict[tuple[str, str], Entry] = {}
        for entry in [*self.builtin, *self.custom_entries()]:
            if entry.type not in allowed_types:
                continue
            if entry.mode_scope and entry.mode_scope != (mode_id or ""):
                continue
            key = (
                entry.term if entry.case_sensitive else entry.term.casefold(),
                entry.mode_scope,
            )
            merged[key] = entry
        return sorted(merged.values(), key=lambda item: len(item.term), reverse=True)


def apply_entries(text: str, entries: list[Entry]) -> str:
    sensitive = [entry for entry in entries if entry.case_sensitive]
    insensitive = [entry for entry in entries if not entry.case_sensitive]
    text = _apply_group(text, sensitive, case_sensitive=True)
    return _apply_group(text, insensitive, case_sensitive=False)


def _apply_group(text: str, entries: list[Entry], case_sensitive: bool) -> str:
    if not entries:
        return text
    lookup: dict[str, str] = {}
    parts: list[str] = []
    for entry in entries:
        key = entry.term if case_sensitive else entry.term.casefold()
        if key in lookup:
            continue
        lookup[key] = entry.replacement
        parts.append(re.escape(entry.term))
    flags = 0 if case_sensitive else re.IGNORECASE
    pattern = re.compile(r"(?<!\w)(" + "|".join(parts) + r")(?!\w)", flags)

    def repl(match: re.Match) -> str:
        found = match.group(1)
        key = found if case_sensitive else found.casefold()
        return lookup.get(key, found)

    return pattern.sub(repl, text)
