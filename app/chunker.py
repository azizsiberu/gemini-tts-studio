import re
from dataclasses import dataclass

from app.config import Settings
from app.modes import Mode


@dataclass
class Chunk:
    text: str
    gap_before_ms: int = 0
    chapter: bool = False


def _split_long(sentence: str, limit: int) -> list[str]:
    rest = sentence.strip()
    if not rest:
        return []
    pieces: list[str] = []
    while len(rest) > limit:
        window = rest[:limit]
        cut = window.rfind(",")
        if cut < limit // 3:
            cut = window.rfind(" ")
        if cut < limit // 3:
            cut = limit
        piece = rest[:cut].strip(" ,")
        if piece:
            pieces.append(piece)
        rest = rest[cut:].strip(" ,")
    if rest:
        pieces.append(rest)
    return pieces


def split_sentences(text: str) -> list[str]:
    raw = text.strip()
    if not raw:
        return []
    parts = re.split(r"(?<=[.!?])\s+|\n+", raw)
    return [part.strip() for part in parts if part.strip()]


def _is_chapter(text: str) -> bool:
    head = text.lstrip()
    return head.startswith("#") or bool(re.match(r"Bab\b", head))


def chunk_text(text: str, mode: Mode | None, settings: Settings) -> list[Chunk]:
    body = text.strip()
    if not body:
        return []
    limit = max(1, settings.chunk_max_chars)
    paragraph_gap = mode.paragraph_gap_ms if mode else 0
    chapter_gap = mode.chapter_gap_ms if mode else 0
    sentence_gap = settings.chunk_gap_ms
    kind = mode.chunking if mode else "sentence"
    if mode and mode.id == "cs_ivr":
        sentence_gap = max(sentence_gap, paragraph_gap)

    blocks = [block.strip() for block in re.split(r"\n\s*\n|\n", body) if block.strip()]
    chunks: list[Chunk] = []
    for block_index, block in enumerate(blocks):
        chapter = _is_chapter(block)
        if kind == "paragraph":
            units = _split_long(block, limit) if len(block) > limit else [block]
            for unit_index, unit in enumerate(units):
                gap = 0
                if not chunks:
                    gap = chapter_gap if chapter else 0
                elif unit_index == 0:
                    gap = chapter_gap if chapter else paragraph_gap
                else:
                    gap = sentence_gap
                chunks.append(Chunk(text=unit, gap_before_ms=gap, chapter=chapter and unit_index == 0))
            continue
        sentences = []
        for sentence in split_sentences(block):
            sentences.extend(_split_long(sentence, limit))
        for sentence_index, sentence in enumerate(sentences):
            if not chunks:
                gap = chapter_gap if chapter else 0
            elif sentence_index == 0 and block_index > 0:
                gap = chapter_gap if chapter else paragraph_gap
            else:
                gap = sentence_gap
            chunks.append(
                Chunk(text=sentence, gap_before_ms=gap, chapter=chapter and sentence_index == 0)
            )
    return chunks
