import re

from app.normalizer.numbers import speak_en_token, speak_id_token

SCALE_WORDS = {
    "jt": "juta",
    "juta": "juta",
    "rb": "ribu",
    "ribu": "ribu",
    "m": "miliar",
    "miliar": "miliar",
    "t": "triliun",
    "triliun": "triliun",
}

_RP = re.compile(
    r"(?<![\w])Rp\.?\s*"
    r"(-?(?:\d{1,3}(?:[.,]\d{3})+|\d+)(?:[.,]\d+)?)"
    r"(?:\s*(triliun|miliar|juta|ribu|jt|rb|M|T))?"
    r"(?![\w])",
    re.IGNORECASE,
)

_USD = re.compile(
    r"(?<![\w])US\$\s*"
    r"(-?(?:\d{1,3}(?:[.,]\d{3})+|\d+)(?:[.,]\d+)?)"
    r"(?![\w])"
)


def _speak(token: str, locale: str) -> str:
    if locale == "en":
        return speak_en_token(token)
    normalized = token
    # Indonesian: dot thousands, comma decimal. If the token used a dot with
    # exactly 3-digit groups, keep it. A comma with 3-digit groups is English.
    if re.fullmatch(r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?", token):
        return speak_en_token(token)
    return speak_id_token(normalized)


def replace_currency(text: str, locale: str = "id") -> str:
    def usd(match: re.Match[str]) -> str:
        return _speak(match.group(1), locale) + " dolar Amerika"

    def rp(match: re.Match[str]) -> str:
        spoken = _speak(match.group(1), locale)
        suffix = match.group(2)
        if suffix:
            word = SCALE_WORDS[suffix.lower()]
            return f"{spoken} {word} rupiah"
        return spoken + " rupiah"

    text = _USD.sub(usd, text)
    return _RP.sub(rp, text)
