import re

from app.normalizer.numbers import DIGIT, speak_en_token, speak_id_token

UNITS = (
    ("km/jam", "kilometer per jam"),
    ("m dpl", "meter di atas permukaan laut"),
    ("km", "kilometer"),
    ("kg", "kilogram"),
    ("cm", "sentimeter"),
    ("mm", "milimeter"),
    ("ml", "mililiter"),
    ("mg", "miligram"),
    ("m", "meter"),
    ("g", "gram"),
    ("l", "liter"),
)

_NUM_ID = r"-?(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d+)?"
_NUM_EN = r"-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"

_URL = re.compile(r"(?<![\w@])((?:https?://|www\.)[^\s<>]+)", re.IGNORECASE)
_EMAIL = re.compile(r"(?<![\w])([\w.+-]+@[\w.-]+\.[A-Za-z]{2,})(?![\w])")
_PHONE = re.compile(
    r"(?<![\w])(\+62|08\d{1,3})(?:[\s.-]?\d{2,4}){2,5}(?![\w])"
)


def _speak(token: str, locale: str) -> str:
    if locale == "en":
        return speak_en_token(token)
    return speak_id_token(token)


def spell_chars(token: str) -> str:
    """Huruf domain dan email dibaca satu-satu, seperti 'c s' dan 'w w w'."""
    parts = []
    for char in token.lower():
        if char in DIGIT:
            parts.append(DIGIT[char])
        elif "a" <= char <= "z":
            parts.append(char)
        elif char == "+":
            parts.append("plus")
    return " ".join(parts)


def _label(token: str) -> str:
    if token.lower() == "www":
        return "w w w"
    if len(token) <= 2:
        return spell_chars(token)
    return token.lower()


def spell_host(host: str) -> str:
    pieces = re.split(r"([./])", host)
    out: list[str] = []
    for piece in pieces:
        if piece == ".":
            out.append("titik")
        elif piece == "/":
            out.append("garis miring")
        elif piece:
            out.append(_label(piece))
    return " ".join(out)


def replace_urls(text: str) -> str:
    def repl(match: re.Match[str]) -> str:
        raw = match.group(1).rstrip(".,);]")
        body = re.sub(r"^https?://", "", raw, flags=re.IGNORECASE)
        return spell_host(body)

    return _URL.sub(repl, text)


def replace_emails(text: str) -> str:
    def repl(match: re.Match[str]) -> str:
        local, domain = match.group(1).split("@", 1)
        if len(local) <= 3:
            spoken_local = spell_chars(local)
        else:
            spoken_local = local.lower()
        return f"{spoken_local} et {spell_host(domain)}"

    return _EMAIL.sub(repl, text)


def replace_phones(text: str) -> str:
    def repl(match: re.Match[str]) -> str:
        raw = match.group(0)
        digits = re.sub(r"\D", "", raw)
        spoken = " ".join(DIGIT[ch] for ch in digits)
        if raw.strip().startswith("+"):
            return "plus " + spoken
        return spoken

    return _PHONE.sub(repl, text)


def replace_units(text: str, locale: str = "id") -> str:
    num = _NUM_EN if locale == "en" else _NUM_ID
    text = re.sub(
        rf"(?<![\w])({num})\s*°\s*C\b",
        lambda m: f"{_speak(m.group(1), locale)} derajat Celsius",
        text,
        flags=re.IGNORECASE,
    )
    for unit, spoken in UNITS:
        pattern = rf"(?<![\w])({num})\s*{re.escape(unit)}\b"
        text = re.sub(
            pattern,
            lambda m, word=spoken: f"{_speak(m.group(1), locale)} {word}",
            text,
            flags=re.IGNORECASE,
        )
    return text


def replace_plain_numbers(text: str, locale: str = "id") -> str:
    num = _NUM_EN if locale == "en" else _NUM_ID
    return re.sub(
        rf"(?<![\w])({num})(?![\w])",
        lambda m: _speak(m.group(1), locale),
        text,
    )


def replace_formulas(text: str, locale: str = "id") -> str:
    num = _NUM_EN if locale == "en" else _NUM_ID
    pattern = rf"(?<![\w])({num})\s*\+\s*({num})\s*=\s*({num})(?![\w])"

    def repl(match: re.Match[str]) -> str:
        a, b, c = (_speak(match.group(i), locale) for i in (1, 2, 3))
        return f"{a} tambah {b} sama dengan {c}"

    return re.sub(pattern, repl, text)


def replace_symbols(text: str) -> str:
    text = re.sub(r"(?<![\w])&(?![\w])", " dan ", text)
    text = re.sub(r"(?<=\s)\+(?=\s)", " tambah ", text)
    text = re.sub(r"(?<=\w)\s*/\s*(?=\w)", " per ", text)
    return text


def replace_menu_keys(text: str) -> str:
    def repl(match: re.Match[str]) -> str:
        from app.normalizer.numbers import terbilang

        word = match.group(1)
        return f"{word} {terbilang(int(match.group(2)))}"

    return re.sub(r"\b([Tt]ekan)\s+(\d+)\b", repl, text)
