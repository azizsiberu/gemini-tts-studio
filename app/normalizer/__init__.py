import re
from dataclasses import dataclass, replace

from app.normalizer.currency import replace_currency
from app.normalizer.datetime_id import replace_dates, replace_ordinals_and_roman, replace_times
from app.normalizer.lexicon import LexEntry, apply_lexicon
from app.normalizer.numbers import spell_digits, terbilang
from app.normalizer.units import (
    replace_emails,
    replace_formulas,
    replace_menu_keys,
    replace_phones,
    replace_plain_numbers,
    replace_symbols,
    replace_units,
    replace_urls,
)

_MARKER = re.compile(r"\{\{raw:(.*?)\}\}|\{\{(.*?)\|(.*?)\}\}", re.DOTALL)
_QS = re.compile(
    r"\bQS\.?\s+([A-Za-z][\w'-]*(?:\s+[A-Za-z][\w'-]*)?)\s*:\s*(\d+)",
    re.IGNORECASE,
)
_HR = re.compile(r"\bHR\.?\s+([A-Z][\w]+)")
_HIJRI = re.compile(r"\b(\d{3,4})\s+H\b")
_PAUSE = "<short pause>"


@dataclass
class Profile:
    numbers: bool = True
    currency: bool = True
    percent: bool = True
    dates: bool = True
    times: bool = True
    time_ampm_range: bool = False
    units: bool = True
    formulas: bool = False
    abbreviations: bool = True
    acronyms: bool = True
    islamic: bool = False
    urls: bool = False
    phones_per_digit: bool = False
    menu_digits: bool = False
    symbols: bool = True


PROFILES: dict[str, Profile] = {
    "umum": Profile(urls=True),
    "edukatif": Profile(formulas=True, urls=False),
    "berita": Profile(urls=False),
    "dongeng": Profile(
        currency=False,
        percent=False,
        dates=False,
        times=False,
        units=False,
        abbreviations=False,
        acronyms=False,
        symbols=False,
    ),
    "iklan": Profile(urls=True, phones_per_digit=True),
    "podcast": Profile(currency=False, urls=False, units=False),
    "audiobook": Profile(currency=False, percent=False, abbreviations=False, acronyms=False),
    "ceramah": Profile(islamic=True, urls=False),
    "cs_ivr": Profile(
        phones_per_digit=True,
        menu_digits=True,
        time_ampm_range=True,
        abbreviations=False,
        acronyms=False,
        urls=False,
    ),
    "dokumenter": Profile(abbreviations=False, acronyms=False, urls=False),
}

_FLAG_MAP = {
    "numbers": "numbers",
    "currency": "currency",
    "percent": "percent",
    "dates": "dates",
    "times": "times",
    "units": "units",
    "formulas": "formulas",
    "abbreviations": "abbreviations",
    "acronyms": "acronyms",
    "islamic": "islamic",
    "urls": "urls",
    "phones": "phones_per_digit",
}


def profile_for(name: str | None) -> Profile:
    return replace(PROFILES.get(name or "umum", PROFILES["umum"]))


def apply_normalize_override(profile: Profile, normalize: bool | dict | None) -> Profile | None:
    if normalize is False:
        return None
    if isinstance(normalize, dict):
        data = profile.__dict__.copy()
        for key, attr in _FLAG_MAP.items():
            if key in normalize:
                data[attr] = bool(normalize[key])
        return Profile(**data)
    return profile


def _token(index: int) -> str:
    # Huruf saja, supaya langkah angka tidak menelan penanda.
    chars = []
    value = index + 1
    while value:
        value, rem = divmod(value - 1, 26)
        chars.append(chr(ord("A") + rem))
    return "⟦" + "".join(reversed(chars)) + "⟧"


def _protect(text: str) -> tuple[str, list[str]]:
    bucket: list[str] = []

    def repl(match: re.Match[str]) -> str:
        if match.group(1) is not None:
            value = match.group(1)
        else:
            value = match.group(3)
        bucket.append(value)
        return _token(len(bucket) - 1)

    return _MARKER.sub(repl, text), bucket


def _restore(text: str, bucket: list[str]) -> str:
    for index, value in enumerate(bucket):
        text = text.replace(_token(index), value)
    return text


def _percent(text: str, locale: str) -> str:
    from app.normalizer.numbers import speak_en_token, speak_id_token

    num = r"-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?" if locale == "en" else r"-?(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d+)?"
    speak = speak_en_token if locale == "en" else speak_id_token

    def repl(match: re.Match[str]) -> str:
        return speak(match.group(1)) + " persen"

    return re.sub(rf"(?<![\w])({num})\s*%", repl, text)


def _islamic(text: str) -> str:
    def qs(match: re.Match[str]) -> str:
        name = match.group(1).strip()
        verse = terbilang(int(match.group(2)))
        return f"Quran surat {name} ayat {verse}"

    def hr(match: re.Match[str]) -> str:
        return f"hadis riwayat {match.group(1)}"

    def hijri(match: re.Match[str]) -> str:
        return terbilang(int(match.group(1))) + " Hijriah"

    text = _QS.sub(qs, text)
    text = _HR.sub(hr, text)
    return _HIJRI.sub(hijri, text)


def _tidy(text: str) -> str:
    text = text.replace("\u0000", "")
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r" +([.,!?;:])", r"\1", text)
    text = re.sub(r"\s+<short pause>", " <short pause>", text)
    text = re.sub(r"<short pause>\s+", "<short pause> ", text)
    return text.strip()


def normalize_text(
    text: str,
    *,
    profile: Profile | None,
    entries: list[LexEntry],
    mode_id: str | None = None,
    locale: str = "id",
) -> str:
    protected, bucket = _protect(text)
    if profile is None:
        return _tidy(_restore(protected, bucket))

    if profile.urls:
        protected = replace_urls(protected)
        protected = replace_emails(protected)
    if profile.currency:
        protected = replace_currency(protected, locale)
    if profile.percent:
        protected = _percent(protected, locale)
    if profile.dates:
        protected = replace_dates(protected)
    if profile.times:
        protected = replace_times(protected, ampm_range=profile.time_ampm_range)
    if profile.phones_per_digit:
        protected = replace_phones(protected)
        protected = re.sub(
            r"(?<![\w])(\d{4,})(?![\w])",
            lambda match: spell_digits(match.group(1)),
            protected,
        )
    if profile.menu_digits:
        protected = replace_menu_keys(protected)
    if profile.formulas:
        protected = replace_formulas(protected, locale)
    if profile.units:
        protected = replace_units(protected, locale)
    protected = replace_ordinals_and_roman(protected)
    if profile.islamic:
        protected = apply_lexicon(
            protected,
            entries,
            mode_id=mode_id,
            allow_singkatan=False,
            allow_akronim=False,
            allow_istilah=True,
        )
        protected = _islamic(protected)
    protected = apply_lexicon(
        protected,
        entries,
        mode_id=mode_id,
        allow_singkatan=profile.abbreviations,
        allow_akronim=profile.acronyms,
        allow_istilah=False,
    )
    if profile.numbers:
        protected = replace_plain_numbers(protected, locale)
    if profile.symbols:
        protected = replace_symbols(protected)
    return _tidy(_restore(protected, bucket))


def arabic_warning(text: str) -> str | None:
    if re.search(r"[\u0600-\u06FF]", text):
        return "arabic_script_detected"
    return None


PAUSE_TOKEN = _PAUSE
