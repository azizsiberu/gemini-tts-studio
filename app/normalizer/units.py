import re

from app.normalizer.numbers import DIGITS, speak_number_token

_NUM = r"(-?\d+(?:[.,]\d+)*)"
_FORMULA = re.compile(rf"{_NUM}\s*\+\s*{_NUM}\s*=\s*{_NUM}")
_DEGREE = re.compile(rf"{_NUM}\s*°\s*C\b")
_DPL = re.compile(rf"{_NUM}\s*m\s+dpl\b", re.IGNORECASE)
_UNIT = re.compile(
    rf"{_NUM}\s*(km/jam|m/s|km|kg|cm|mm|m)\b",
    re.IGNORECASE,
)
_PHONE = re.compile(r"(?<![\w])(?:\+62|0)(?:[\s.\-]?\d){7,14}(?![\w])")
_EMAIL = re.compile(r"(?<![\w])([A-Za-z0-9._+-]+)@([A-Za-z0-9.-]+\.[A-Za-z]{2,})(?![\w])")
_URL = re.compile(
    r"(?<![\w@])((?:https?://|www\.)[^\s]+|(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,})(?![\w])",
    re.IGNORECASE,
)
_PERCENT = re.compile(r"(?<![\w])(\d+(?:,\d+)?)\s*%")
_NUMBER = re.compile(r"(?<![\w.])(-?(?:\d{1,3}(?:\.\d{3})+|\d+))(?:,(\d+))?(?![\w,.])")
_NUMBER_EN = re.compile(r"(?<![\w.])(-?(?:\d{1,3}(?:,\d{3})+|\d+))(?:\.(\d+))?(?![\w.,])")

_UNIT_WORDS = {
    "km/jam": "kilometer per jam",
    "m/s": "meter per detik",
    "km": "kilometer",
    "kg": "kilogram",
    "cm": "sentimeter",
    "mm": "milimeter",
    "m": "meter",
}


def _num(token: str, locale: str) -> str:
    return speak_number_token(token, locale)


def replace_percent(text: str, locale: str) -> str:
    def repl(match: re.Match) -> str:
        return f"{_num(match.group(1), locale)} persen"

    return _PERCENT.sub(repl, text)


def replace_formulas(text: str, locale: str) -> str:
    def repl(match: re.Match) -> str:
        left = _num(match.group(1), locale)
        right = _num(match.group(2), locale)
        result = _num(match.group(3), locale)
        return f"{left} tambah {right} sama dengan {result}"

    return _FORMULA.sub(repl, text)


def replace_units(text: str, locale: str) -> str:
    def degree(match: re.Match) -> str:
        return f"{_num(match.group(1), locale)} derajat Celsius"

    def dpl(match: re.Match) -> str:
        return f"{_num(match.group(1), locale)} meter di atas permukaan laut"

    def unit(match: re.Match) -> str:
        word = _UNIT_WORDS[match.group(2).lower()]
        return f"{_num(match.group(1), locale)} {word}"

    text = _DEGREE.sub(degree, text)
    text = _DPL.sub(dpl, text)
    return _UNIT.sub(unit, text)


def replace_phones(text: str) -> str:
    def repl(match: re.Match) -> str:
        digits = [DIGITS[int(char)] for char in match.group(0) if char.isdigit()]
        return " ".join(digits)

    return _PHONE.sub(repl, text)


def _spell_local(value: str) -> str:
    bits = []
    for char in value:
        if char == ".":
            bits.append("titik")
        elif char in {"-", "+"}:
            bits.append("strip")
        elif char == "_":
            bits.append("garis bawah")
        elif char.isalpha():
            bits.append(char.lower())
        elif char.isdigit():
            bits.append(DIGITS[int(char)])
    return " ".join(bits)


def _speak_host(host: str) -> str:
    labels = [part for part in re.split(r"[./]", host) if part]
    spoken = []
    for label in labels:
        if label.lower() == "www":
            spoken.append("w w w")
        elif len(label) <= 2:
            spoken.append(" ".join(label.lower()))
        else:
            spoken.append(label.lower())
    return " titik ".join(spoken)


def replace_emails(text: str) -> str:
    def repl(match: re.Match) -> str:
        return f"{_spell_local(match.group(1))} et {_speak_host(match.group(2))}"

    return _EMAIL.sub(repl, text)


def replace_urls(text: str) -> str:
    def repl(match: re.Match) -> str:
        raw = match.group(1).rstrip(".,);")
        body = re.sub(r"^https?://", "", raw, flags=re.IGNORECASE)
        return _speak_host(body)

    return _URL.sub(repl, text)


def replace_symbols(text: str) -> str:
    return re.sub(r"\s+&\s+", " dan ", text)


def replace_numbers(text: str, locale: str) -> str:
    pattern = _NUMBER_EN if locale == "en" else _NUMBER

    def repl(match: re.Match) -> str:
        if locale == "en":
            whole = match.group(1)
            frac = match.group(2)
            token = whole if not frac else f"{whole}.{frac}"
        else:
            whole = match.group(1)
            frac = match.group(2)
            token = whole if not frac else f"{whole},{frac}"
        return speak_number_token(token, locale)

    return pattern.sub(repl, text)
