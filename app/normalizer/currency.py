import re

from app.normalizer.numbers import speak_number_token

_NUMBER = r"(\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?)"
_SUFFIX = (
    r"(?:triliun|Triliun|miliar|Miliar|juta|Juta|ribu|Ribu|jt|JT|Jt|rb|RB|Rb|M|T)"
)
RUPIAH_RE = re.compile(rf"Rp\.?\s*{_NUMBER}(?:\s*({_SUFFIX}))?")
USD_RE = re.compile(r"US\$\s*(\d+(?:[.,]\d+)?)")

_SUFFIX_MAP = {
    "triliun": "triliun",
    "miliar": "miliar",
    "juta": "juta",
    "ribu": "ribu",
    "jt": "juta",
    "rb": "ribu",
    "m": "miliar",
    "t": "triliun",
}


def _suffix_word(raw: str | None) -> str | None:
    if not raw:
        return None
    if raw in {"M", "T"}:
        return _SUFFIX_MAP[raw.lower()]
    return _SUFFIX_MAP.get(raw.lower())


def replace_currency(text: str, locale: str = "id") -> str:
    # Rupiah follows Indonesian grouping even when NUMBER_LOCALE=en.
    def rupiah(match: re.Match) -> str:
        spoken = speak_number_token(match.group(1), "id")
        suffix = _suffix_word(match.group(2))
        if suffix:
            return f"{spoken} {suffix} rupiah"
        return f"{spoken} rupiah"

    def dollar(match: re.Match) -> str:
        spoken = speak_number_token(match.group(1), locale)
        return f"{spoken} dolar Amerika"

    text = RUPIAH_RE.sub(rupiah, text)
    return USD_RE.sub(dollar, text)
