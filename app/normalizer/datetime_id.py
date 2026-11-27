import re

from app.normalizer.numbers import ordinal_word, terbilang

MONTHS = {
    1: "Januari",
    2: "Februari",
    3: "Maret",
    4: "April",
    5: "Mei",
    6: "Juni",
    7: "Juli",
    8: "Agustus",
    9: "September",
    10: "Oktober",
    11: "November",
    12: "Desember",
}

_MONTH_INDEX = {
    "jan": 1,
    "januari": 1,
    "feb": 2,
    "februari": 2,
    "peb": 2,
    "mar": 3,
    "maret": 3,
    "apr": 4,
    "april": 4,
    "mei": 5,
    "may": 5,
    "jun": 6,
    "juni": 6,
    "jul": 7,
    "juli": 7,
    "agu": 8,
    "agustus": 8,
    "agt": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "okt": 10,
    "oktober": 10,
    "oct": 10,
    "nov": 11,
    "nop": 11,
    "november": 11,
    "des": 12,
    "desember": 12,
    "dec": 12,
}

ZONES = {
    "WIB": "Waktu Indonesia Barat",
    "WITA": "Waktu Indonesia Tengah",
    "WIT": "Waktu Indonesia Timur",
}

_MONTH_ALT = (
    r"Jan(?:uari)?|Feb(?:ruari)?|Peb(?:ruari)?|Mar(?:et)?|Apr(?:il)?|Mei|Jun(?:i)?|"
    r"Jul(?:i)?|Agu(?:stus)?|Agt|Sep(?:t(?:ember)?)?|Okt(?:ober)?|Nov(?:ember)?|"
    r"Nop(?:ember)?|Des(?:ember)?"
)

_DATE_SLASH = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
_DATE_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_DATE_NAMED = re.compile(rf"\b(\d{{1,2}})\s+({_MONTH_ALT})\.?\s+(\d{{4}})\b", re.IGNORECASE)
_DATE_SHORT = re.compile(r"\b(\d{1,2})/(\d{1,2})\b")
_TIME_RANGE = re.compile(
    r"\b(\d{1,2})[.:](\d{2})\s*-\s*(\d{1,2})[.:](\d{2})\s*(WIB|WITA|WIT)\b",
    re.IGNORECASE,
)
_TIME = re.compile(
    r"\b(?:[Pp]ukul\s+)?(\d{1,2})[.:](\d{2})\s*(WIB|WITA|WIT)\b",
)
_HIJRI = re.compile(r"\b(\d{3,4})\s+H\b")
_QS = re.compile(
    r"\bQS\.?\s+([A-Za-z][\w'\-]+(?:\s+[A-Za-z][\w'\-]+)?)\s*:\s*(\d+)\b",
)
_HR = re.compile(r"\bHR\.?\s+([A-Z][\w'\-]+)\b")
_ORDINAL = re.compile(r"\bke-(\d+)\b", re.IGNORECASE)
_BAB = re.compile(r"\bBab\s+([IVXLCDM]+)\b")
_ABAD_ROMAN = re.compile(r"\babad\s+([IVXLCDM]+)\b", re.IGNORECASE)

_ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


def _valid_date(day: int, month: int, year: int) -> bool:
    return 1 <= month <= 12 and 1 <= day <= 31 and 1000 <= year <= 2999


def _speak_date(day: int, month: int, year: int) -> str:
    return f"{terbilang(day)} {MONTHS[month]} {terbilang(year)}"


def _hour_colloquial(hour: int) -> str | None:
    if not 0 <= hour <= 23:
        return None
    if hour == 0:
        return "dua belas malam"
    if hour == 12:
        return "dua belas siang"
    if 1 <= hour <= 4:
        return f"{terbilang(hour)} dini hari"
    if 5 <= hour <= 10:
        return f"{terbilang(hour)} pagi"
    if 11 <= hour <= 14:
        return f"{terbilang(hour if hour <= 12 else hour - 12)} siang"
    if 15 <= hour <= 18:
        return f"{terbilang(hour - 12)} sore"
    return f"{terbilang(hour - 12)} malam"


def _clock(hour: int, minute: int, zone: str, colloquial: bool) -> str | None:
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    zone_word = ZONES[zone.upper()]
    if colloquial:
        head = _hour_colloquial(hour)
        if head is None:
            return None
        if minute:
            head = f"{head} lewat {terbilang(minute)} menit"
        return f"pukul {head} {zone_word}"
    hour_word = terbilang(hour)
    if minute == 0:
        return f"pukul {hour_word} {zone_word}"
    return f"pukul {hour_word} lewat {terbilang(minute)} menit {zone_word}"


def roman_to_int(token: str) -> int | None:
    total = 0
    prev = 0
    for char in reversed(token.upper()):
        value = _ROMAN.get(char)
        if value is None:
            return None
        if value < prev:
            total -= value
        else:
            total += value
            prev = value
    if total <= 0:
        return None
    return total


def replace_dates(text: str, short: bool = False) -> str:
    def slash(match: re.Match) -> str:
        day, month, year = int(match.group(1)), int(match.group(2)), int(match.group(3))
        if not _valid_date(day, month, year):
            return match.group(0)
        return _speak_date(day, month, year)

    def iso(match: re.Match) -> str:
        year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
        if not _valid_date(day, month, year):
            return match.group(0)
        return _speak_date(day, month, year)

    def named(match: re.Match) -> str:
        day = int(match.group(1))
        month = _MONTH_INDEX.get(match.group(2).lower().rstrip("."))
        year = int(match.group(3))
        if not month or not _valid_date(day, month, year):
            return match.group(0)
        return _speak_date(day, month, year)

    text = _DATE_SLASH.sub(slash, text)
    text = _DATE_ISO.sub(iso, text)
    text = _DATE_NAMED.sub(named, text)
    if short:

        def short_date(match: re.Match) -> str:
            day, month = int(match.group(1)), int(match.group(2))
            if not (1 <= day <= 31 and 1 <= month <= 12):
                return match.group(0)
            return f"{terbilang(day)} {MONTHS[month]}"

        text = _DATE_SHORT.sub(short_date, text)
    return text


def replace_times(text: str, colloquial_ranges: bool = False) -> str:
    def range_sub(match: re.Match) -> str:
        h1, m1 = int(match.group(1)), int(match.group(2))
        h2, m2 = int(match.group(3)), int(match.group(4))
        zone = match.group(5).upper()
        left = _clock(h1, m1, zone, colloquial_ranges)
        right = _clock(h2, m2, zone, colloquial_ranges)
        if not left or not right:
            return match.group(0)
        zone_word = ZONES[zone]
        # _clock already appends the zone. Rebuild without duplicating it.
        left_body = left[: -len(zone_word)].strip()
        right_body = right[: -len(zone_word)].strip()
        return f"{left_body} sampai {right_body} {zone_word}"

    def one(match: re.Match) -> str:
        spoken = _clock(int(match.group(1)), int(match.group(2)), match.group(3), False)
        return spoken or match.group(0)

    text = _TIME_RANGE.sub(range_sub, text)
    return _TIME.sub(one, text)


def replace_hijri(text: str) -> str:
    def repl(match: re.Match) -> str:
        return f"{terbilang(int(match.group(1)))} Hijriah"

    return _HIJRI.sub(repl, text)


def replace_quran_hadith(text: str) -> str:
    def qs(match: re.Match) -> str:
        name = match.group(1).strip()
        verse = terbilang(int(match.group(2)))
        return f"Quran surat {name} ayat {verse}"

    def hr(match: re.Match) -> str:
        return f"hadis riwayat {match.group(1)}"

    text = _QS.sub(qs, text)
    return _HR.sub(hr, text)


def replace_ordinals(text: str) -> str:
    def repl(match: re.Match) -> str:
        return ordinal_word(int(match.group(1)))

    return _ORDINAL.sub(repl, text)


def replace_roman_context(text: str) -> str:
    def bab(match: re.Match) -> str:
        value = roman_to_int(match.group(1))
        if value is None:
            return match.group(0)
        return f"Bab {terbilang(value)}"

    def abad(match: re.Match) -> str:
        value = roman_to_int(match.group(1))
        if value is None:
            return match.group(0)
        return f"abad {ordinal_word(value)}"

    text = _BAB.sub(bab, text)
    return _ABAD_ROMAN.sub(abad, text)
