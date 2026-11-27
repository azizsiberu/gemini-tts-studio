DIGITS = ["nol", "satu", "dua", "tiga", "empat", "lima", "enam", "tujuh", "delapan", "sembilan"]

_SMALL = {
    0: "nol",
    1: "satu",
    2: "dua",
    3: "tiga",
    4: "empat",
    5: "lima",
    6: "enam",
    7: "tujuh",
    8: "delapan",
    9: "sembilan",
    10: "sepuluh",
    11: "sebelas",
}


def _under_thousand(value: int) -> str:
    if value < 12:
        return _SMALL[value]
    if value < 20:
        return _SMALL[value - 10] + " belas"
    if value < 100:
        tens, rest = divmod(value, 10)
        head = _SMALL[tens] + " puluh"
        return head if rest == 0 else f"{head} {_SMALL[rest]}"
    hundreds, rest = divmod(value, 100)
    head = "seratus" if hundreds == 1 else f"{_SMALL[hundreds]} ratus"
    return head if rest == 0 else f"{head} {_under_thousand(rest)}"


def terbilang(value: int) -> str:
    if value < 0:
        return "minus " + terbilang(-value)
    if value < 1000:
        return "nol" if value == 0 else _under_thousand(value)
    scales = (
        (10**12, "triliun"),
        (10**9, "miliar"),
        (10**6, "juta"),
        (10**3, "ribu"),
    )
    for scale, name in scales:
        if value >= scale:
            major, rest = divmod(value, scale)
            if scale == 10**3 and major == 1:
                head = "seribu"
            else:
                head = f"{terbilang(major)} {name}"
            if rest == 0:
                return head
            return f"{head} {terbilang(rest)}"
    return _under_thousand(value)


def spell_digits(text: str) -> str:
    words = []
    for char in text:
        if char.isdigit():
            words.append(DIGITS[int(char)])
    return " ".join(words)


def ordinal_word(value: int) -> str:
    if value == 1:
        return "pertama"
    if value == 2:
        return "kedua"
    if value == 3:
        return "ketiga"
    parts = terbilang(value).split(" ")
    parts[0] = "ke" + parts[0]
    return " ".join(parts)


def speak_number_token(token: str, locale: str = "id") -> str:
    negative = token.startswith("-")
    body = token[1:] if negative else token
    if locale == "en":
        spoken = _speak_en(body)
    else:
        spoken = _speak_id(body)
    return f"minus {spoken}" if negative else spoken


def _speak_id(token: str) -> str:
    if "," in token:
        whole, frac = token.split(",", 1)
        whole = whole.replace(".", "")
        whole_word = "nol" if whole in {"", "0"} else terbilang(int(whole or "0"))
        frac_word = spell_digits(frac)
        return f"{whole_word} koma {frac_word}".strip()
    if _is_grouped(token, "."):
        return terbilang(int(token.replace(".", "")))
    return terbilang(int(token))


def _speak_en(token: str) -> str:
    if "." in token and "," in token:
        whole, frac = token.split(".", 1)
        whole_word = terbilang(int(whole.replace(",", "") or "0"))
        return f"{whole_word} koma {spell_digits(frac)}".strip()
    if _is_grouped(token, ","):
        return terbilang(int(token.replace(",", "")))
    if "." in token:
        whole, frac = token.split(".", 1)
        whole_word = "nol" if whole in {"", "0"} else terbilang(int(whole or "0"))
        return f"{whole_word} koma {spell_digits(frac)}".strip()
    return terbilang(int(token or "0"))


def _is_grouped(token: str, sep: str) -> bool:
    parts = token.split(sep)
    if len(parts) < 2 or sep not in token:
        return False
    if not parts[0].isdigit() or len(parts[0]) > 3:
        return False
    return all(len(part) == 3 and part.isdigit() for part in parts[1:])
