import re
from dataclasses import dataclass

ABBREV = {
    "jl",
    "no",
    "dr",
    "prof",
    "ir",
    "pt",
    "cv",
    "dll",
    "dsb",
    "dst",
    "dkk",
    "yth",
    "hlm",
    "al",
    "hr",
    "qs",
    "ra",
    "saw",
    "swt",
    "s.d",
    "a.n",
}


@dataclass
class Chunk:
    text: str
    gap_after_ms: int = 0
    speaker: str | None = None
    style: str | None = None
    voice: str | None = None


def _token_before(text: str) -> str:
    core = text[:-1].rstrip()
    if not core:
        return ""
    return core.split()[-1].strip("([\"'")


def split_sentences(text: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if char == "\n":
            piece = "".join(buf).strip()
            if piece:
                parts.append(piece)
            buf = []
            index += 1
            continue
        buf.append(char)
        if char in ".!?":
            prev = text[index - 1] if index else ""
            nxt = text[index + 1] if index + 1 < length else ""
            if char == "." and prev.isdigit() and nxt.isdigit():
                index += 1
                continue
            word = _token_before("".join(buf)).lower().rstrip(".")
            if char == "." and word in ABBREV:
                index += 1
                continue
            if nxt == "" or nxt.isspace():
                piece = "".join(buf).strip()
                if piece:
                    parts.append(piece)
                buf = []
        index += 1
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def split_long(sentence: str, max_chars: int) -> list[str]:
    sentence = sentence.strip()
    if not sentence:
        return []
    if len(sentence) <= max_chars:
        return [sentence]
    parts: list[str] = []
    rest = sentence
    while len(rest) > max_chars:
        window = rest[:max_chars]
        cut = window.rfind(",")
        if cut < max_chars // 3:
            cut = window.rfind(" ")
        if cut < max_chars // 5:
            cut = max_chars
        piece = rest[:cut].strip(" ,")
        if piece:
            parts.append(piece)
        rest = rest[cut:].strip(" ,")
    if rest:
        parts.append(rest)
    return parts


def pack_sentences(sentences: list[str], max_chars: int) -> list[str]:
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        for piece in split_long(sentence, max_chars):
            if not current:
                current = piece
            elif len(current) + 1 + len(piece) <= max_chars:
                current = f"{current} {piece}"
            else:
                chunks.append(current)
                current = piece
    if current:
        chunks.append(current)
    return chunks


def is_chapter(paragraph: str) -> bool:
    first = paragraph.strip().splitlines()[0] if paragraph.strip() else ""
    return bool(re.match(r"^(Bab\b|#)", first))


def chunk_text(
    text: str,
    *,
    strategy: str,
    max_chars: int,
    chunk_gap_ms: int,
    paragraph_gap_ms: int,
    chapter_gap_ms: int,
) -> list[Chunk]:
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", text.strip()) if part.strip()]
    if not paragraphs:
        return []
    chunks: list[Chunk] = []
    for index, paragraph in enumerate(paragraphs):
        if strategy == "paragraph" and len(paragraph) <= max_chars:
            pieces = [paragraph]
        else:
            pieces = pack_sentences(split_sentences(paragraph), max_chars)
        nxt = paragraphs[index + 1] if index + 1 < len(paragraphs) else None
        if nxt and is_chapter(nxt) and chapter_gap_ms:
            boundary = chapter_gap_ms
        elif nxt:
            boundary = paragraph_gap_ms
        else:
            boundary = 0
        for piece_index, piece in enumerate(pieces):
            last = piece_index == len(pieces) - 1
            gap = boundary if last else chunk_gap_ms
            if piece.strip():
                chunks.append(Chunk(text=piece.strip(), gap_after_ms=gap))
    return chunks
