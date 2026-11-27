ONES = [
    "",
    "satu",
    "dua",
    "tiga",
    "empat",
    "lima",
    "enam",
    "tujuh",
    "delapan",
    "sembilan",
]

DIGIT = {
    "0": "nol",
    "1": "satu",
    "2": "dua",
    "3": "tiga",
    "4": "empat",
    "5": "lima",
    "6": "enam",
    "7": "tujuh",
    "8": "delapan",
    "9": "sembilan",
}

ROMAN_VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


def terbilang(number: int) -> str:
    if number < 0:
        return "minus " + terbilang(-number)
    if number == 0:
        return "nol"
    parts: list[str] = []
    scales = (
        (10**12, "triliun"),
        (10**9, "miliar"),
        (10**6, "juta"),
        (10**3, "ribu"),
    )
    rest = number
    for value, name in scales:
        if rest < value:
            continue
        count, rest = divmod(rest, value)
        if name == "ribu" and count == 1:
            parts.append("seribu")
        else:
            parts.append(f"{_under_thousand(count)} {name}")
    if rest:
        parts.append(_under_thousand(rest))
    return " ".join(parts)


def _under_thousand(number: int) -> str:
    if number < 10:
        return ONES[number]
    if number == 10:
        return "sepuluh"
    if number == 11:
        return "sebelas"
    if number < 20:
        return f"{ONES[number - 10]} belas"
    if number < 100:
        tens, rem = divmod(number, 10)
        head = f"{ONES[tens]} puluh"
        return head if rem == 0 else f"{head} {ONES[rem]}"
    hundreds, rem = divmod(number, 100)
    head = "seratus" if hundreds == 1 else f"{ONES[hundreds]} ratus"
    if rem == 0:
        return head
    return f"{head} {_under_thousand(rem)}"


def ordinal(number: int) -> str:
    if number == 1:
        return "pertama"
    return "ke" + terbilang(number)


def spell_digits(raw: str) -> str:
    return " ".join(DIGIT[ch] for ch in raw if ch.isdigit())


def spell_decimal(whole: int, frac: str) -> str:
    return f"{terbilang(whole)} koma {spell_digits(frac)}"


def roman_to_int(token: str) -> int | None:
    if not token or any(ch not in ROMAN_VALUES for ch in token.upper()):
        return None
    total = 0
    prev = 0
    for char in reversed(token.upper()):
        value = ROMAN_VALUES[char]
        if value < prev:
            total -= value
        else:
            total += value
            prev = value
    if total <= 0:
        return None
    # Tolak rangkaian yang tidak kanonis, misalnya "IIII".
    if _to_roman(total) != token.upper():
        return None
    return total


def _to_roman(number: int) -> str:
    pairs = (
        (1000, "M"),
        (900, "CM"),
        (500, "D"),
        (400, "CD"),
        (100, "C"),
        (90, "XC"),
        (50, "L"),
        (40, "XL"),
        (10, "X"),
        (9, "IX"),
        (5, "V"),
        (4, "IV"),
        (1, "I"),
    )
    out = []
    rest = number
    for value, glyph in pairs:
        while rest >= value:
            out.append(glyph)
            rest -= value
    return "".join(out)


def parse_id_number(token: str) -> tuple[int, str, bool]:
    """Return (whole, fraction digits, negative) for an Indonesian number token."""
    negative = token.startswith("-")
    body = token[1:] if negative else token
    if "," in body:
        whole_s, frac = body.split(",", 1)
    else:
        whole_s, frac = body, ""
    whole = int(whole_s.replace(".", "") or "0")
    return whole, frac, negative


def speak_id_token(token: str) -> str:
    whole, frac, negative = parse_id_number(token)
    if frac:
        spoken = spell_decimal(whole, frac)
    else:
        spoken = terbilang(whole)
    if negative:
        return "minus " + spoken
    return spoken


def parse_en_number(token: str) -> tuple[int, str, bool]:
    negative = token.startswith("-")
    body = token[1:] if negative else token
    if "." in body:
        whole_s, frac = body.split(".", 1)
    else:
        whole_s, frac = body, ""
    whole = int(whole_s.replace(",", "") or "0")
    return whole, frac, negative


def speak_en_token(token: str) -> str:
    whole, frac, negative = parse_en_number(token)
    spoken = spell_decimal(whole, frac) if frac else terbilang(whole)
    if negative:
        return "minus " + spoken
    return spoken
