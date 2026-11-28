import re

from app.normalizer.numbers import ordinal, terbilang

MONTHS = {
    "jan": "Januari",
    "januari": "Januari",
    "feb": "Februari",
    "februari": "Februari",
    "mar": "Maret",
    "maret": "Maret",
    "apr": "April",
    "april": "April",
    "mei": "Mei",
    "jun": "Juni",
    "juni": "Juni",
    "jul": "Juli",
    "juli": "Juli",
    "agu": "Agustus",
    "agt": "Agustus",
    "ags": "Agustus",
    "agustus": "Agustus",
    "sep": "September",
    "sept": "September",
    "september": "September",
    "okt": "Oktober",
    "oktober": "Oktober",
    "nov": "November",
    "november": "November",
    "des": "Desember",
    "desember": "Desember",
}

ZONES = {
    "WIB": "Waktu Indonesia Barat",
    "WITA": "Waktu Indonesia Tengah",
    "WIT": "Waktu Indonesia Timur",
}

_ISO = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")
_DMY = re.compile(r"(?<!\d)(\d{1,2})/(\d{1,2})/(\d{4})(?!\d)")
_NAMED = re.compile(
    r"(?<!\d)(\d{1,2})\s+("
    + "|".join(sorted(MONTHS, key=len, reverse=True))
    + r")\s+(\d{4})(?!\d)",
    re.IGNORECASE,
)
_SHORT = re.compile(r"(?<!\d)(\d{1,2})/(\d{1,2})(?!\d)")
_RANGE = re.compile(
    r"(?<!\d)(\d{1,2})[.:](\d{2})\s*-\s*(\d{1,2})[.:](\d{2})(?:\s*(WIB|WITA|WIT))?",
    re.IGNORECASE,
)
_CLOCK = re.compile(
    r"(?<!\d)(\d{1,2})[.:](\d{2})(?:\s*(WIB|WITA|WIT))?(?!\d)",
    re.IGNORECASE,
)


def _valid_date(day: int, month: int, year: int | None = None) -> bool:
    if not 1 <= month <= 12 or not 1 <= day <= 31:
        return False
    if year is not None and not 1000 <= year <= 2999:
        return False
    return True


def _date_words(day: int, month: int, year: int | None) -> str:
    names = [
        "Januari",
        "Februari",
        "Maret",
        "April",
        "Mei",
        "Juni",
        "Juli",
        "Agustus",
        "September",
        "Oktober",
        "November",
        "Desember",
    ]
    spoken = f"{terbilang(day)} {names[month - 1]}"
    if year is not None:
        spoken += " " + terbilang(year)
    return spoken


def _clock_words(hour: int, minute: int, ampm: bool) -> str | None:
    if not 0 <= hour <= 23 or not 0 <= minute <= 59:
        return None
    if not ampm:
        if minute == 0:
            return f"pukul {terbilang(hour)}"
        return f"pukul {terbilang(hour)} lewat {terbilang(minute)} menit"
    if hour < 11:
        label, hour12 = "pagi", hour if hour else 12
    elif hour < 15:
        label, hour12 = "siang", hour if hour <= 12 else hour - 12
    elif hour < 19:
        label, hour12 = "sore", hour - 12
    else:
        label, hour12 = "malam", hour - 12 if hour > 12 else hour
    if minute == 0:
        return f"pukul {terbilang(hour12)} {label}"
    return f"pukul {terbilang(hour12)} lewat {terbilang(minute)} menit {label}"


def _zone(token: str | None) -> str:
    if not token:
        return ""
    return " " + ZONES[token.upper()]


def replace_dates(text: str) -> str:
    def iso(match: re.Match[str]) -> str:
        year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
        if not _valid_date(day, month, year):
            return match.group(0)
        return _date_words(day, month, year)

    def dmy(match: re.Match[str]) -> str:
        day, month, year = int(match.group(1)), int(match.group(2)), int(match.group(3))
        if not _valid_date(day, month, year):
            return match.group(0)
        return _date_words(day, month, year)

    def named(match: re.Match[str]) -> str:
        day = int(match.group(1))
        month_name = MONTHS[match.group(2).lower()]
        year = int(match.group(3))
        names = [
            "Januari",
            "Februari",
            "Maret",
            "April",
            "Mei",
            "Juni",
            "Juli",
            "Agustus",
            "September",
            "Oktober",
            "November",
            "Desember",
        ]
        month = names.index(month_name) + 1
        if not _valid_date(day, month, year):
            return match.group(0)
        return _date_words(day, month, year)

    def short(match: re.Match[str]) -> str:
        day, month = int(match.group(1)), int(match.group(2))
        # 5/11 bisa pecahan. Tanggal pendek hanya jika tanggalnya jelas (>12).
        if day <= 12 or not _valid_date(day, month):
            return match.group(0)
        return _date_words(day, month, None)

    text = _ISO.sub(iso, text)
    text = _DMY.sub(dmy, text)
    text = _NAMED.sub(named, text)
    return _SHORT.sub(short, text)


def replace_times(text: str, ampm_range: bool = False) -> str:
    def rng(match: re.Match[str]) -> str:
        h1, m1 = int(match.group(1)), int(match.group(2))
        h2, m2 = int(match.group(3)), int(match.group(4))
        left = _clock_words(h1, m1, ampm_range)
        right = _clock_words(h2, m2, ampm_range)
        if not left or not right:
            return match.group(0)
        zone = match.group(5)
        # Satu zona di akhir, bukan diulang di tiap jam.
        if ampm_range:
            left = left  # already includes pagi/sore
        return f"{left} sampai {right}{_zone(zone)}"

    def clock(match: re.Match[str]) -> str:
        hour, minute = int(match.group(1)), int(match.group(2))
        spoken = _clock_words(hour, minute, False)
        if not spoken:
            return match.group(0)
        return spoken + _zone(match.group(3))

    text = _RANGE.sub(rng, text)
    text = _CLOCK.sub(clock, text)
    return re.sub(r"\b(pukul|jam)\s+pukul\b", r"\1", text, flags=re.IGNORECASE)


def replace_ordinals_and_roman(text: str) -> str:
    from app.normalizer.numbers import roman_to_int

    def abad_ke(match: re.Match[str]) -> str:
        return "abad " + ordinal(int(match.group(1)))

    def ke_n(match: re.Match[str]) -> str:
        return ordinal(int(match.group(1)))

    def bab(match: re.Match[str]) -> str:
        value = roman_to_int(match.group(1))
        if value is None:
            return match.group(0)
        return "Bab " + terbilang(value)

    def abad_roman(match: re.Match[str]) -> str:
        value = roman_to_int(match.group(1))
        if value is None:
            return match.group(0)
        return "abad " + ordinal(value)

    text = re.sub(r"\babad\s+ke-(\d+)\b", abad_ke, text, flags=re.IGNORECASE)
    text = re.sub(r"\bke-(\d+)\b", ke_n, text, flags=re.IGNORECASE)
    text = re.sub(r"\bBab\s+([IVXLCDM]+)\b", bab, text)
    text = re.sub(r"\babad\s+([IVXLCDM]+)\b", abad_roman, text, flags=re.IGNORECASE)
    return text
