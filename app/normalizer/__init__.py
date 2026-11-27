import re
from dataclasses import dataclass, fields, replace

from app.normalizer.currency import replace_currency
from app.normalizer.datetime_id import (
    replace_dates,
    replace_hijri,
    replace_ordinals,
    replace_quran_hadith,
    replace_roman_context,
    replace_times,
)
from app.normalizer.lexicon import Lexicon, apply_entries
from app.normalizer.units import (
    replace_emails,
    replace_formulas,
    replace_numbers,
    replace_percent,
    replace_phones,
    replace_symbols,
    replace_units,
    replace_urls,
)

_MANUAL = re.compile(r"\{\{(?:raw:([^{}]+)|([^{}|]+)\|([^{}]+))\}\}")
_TAG = re.compile(r"<[^>\n]+>")
_ARABIC = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")


@dataclass
class Profile:
    numbers: bool = True
    currency: bool = True
    percent: bool = True
    dates: bool = True
    short_dates: bool = False
    times: bool = True
    time_ranges_colloquial: bool = False
    ordinals: bool = True
    roman: bool = False
    units: bool = True
    urls: bool = False
    emails: bool = False
    abbreviations: bool = True
    acronyms: bool = True
    slang: bool = False
    islamic: bool = False
    hijri: bool = False
    qs_hr: bool = False
    phones: bool = False
    formulas: bool = False
    symbols: bool = True

    def allowed_types(self) -> set[str]:
        kinds: set[str] = set()
        if self.abbreviations:
            kinds.add("singkatan")
        if self.acronyms:
            kinds.add("akronim")
        if self.slang:
            kinds.add("gaul")
        if self.islamic:
            kinds.add("istilah")
        return kinds


def _profile(**overrides: bool) -> Profile:
    base = Profile()
    return replace(base, **overrides)


PROFILES: dict[str, Profile] = {
    "umum": Profile(),
    "edukatif": _profile(formulas=True),
    "berita": _profile(short_dates=True),
    "dongeng": Profile(),
    "iklan": _profile(urls=True, emails=True, phones=True, short_dates=True),
    "podcast": _profile(slang=True, acronyms=False),
    "audiobook": _profile(roman=True, abbreviations=True),
    "ceramah": _profile(islamic=True, hijri=True, qs_hr=True),
    "cs_ivr": _profile(
        phones=True,
        time_ranges_colloquial=True,
        abbreviations=False,
        acronyms=False,
    ),
    "dokumenter": _profile(roman=True, ordinals=True),
    "off": _profile(
        numbers=False,
        currency=False,
        percent=False,
        dates=False,
        short_dates=False,
        times=False,
        time_ranges_colloquial=False,
        ordinals=False,
        roman=False,
        units=False,
        urls=False,
        emails=False,
        abbreviations=False,
        acronyms=False,
        slang=False,
        islamic=False,
        hijri=False,
        qs_hr=False,
        phones=False,
        formulas=False,
        symbols=False,
    ),
}

_OVERLAY = {item.name for item in fields(Profile)}
_OVERLAY_ALIAS = {"acronyms": "acronyms", "abbreviations": "abbreviations"}


def resolve_profile(name: str | None, enabled: bool = True, overlay: dict | None = None) -> Profile:
    if not enabled:
        return PROFILES["off"]
    profile = PROFILES.get(name or "umum", PROFILES["umum"])
    if not overlay:
        return profile
    updates = {}
    for key, value in overlay.items():
        field = _OVERLAY_ALIAS.get(key, key)
        if field in _OVERLAY:
            updates[field] = bool(value)
    return replace(profile, **updates)


def _token(index: int) -> str:
    number = index
    chars: list[str] = []
    while True:
        chars.append(chr(97 + (number % 26)))
        number //= 26
        if number == 0:
            break
    return "\ue000" + "".join(chars) + "\ue001"


def _protect(text: str) -> tuple[str, list[str]]:
    slots: list[str] = []

    def manual(match: re.Match) -> str:
        if match.group(1) is not None:
            slots.append(match.group(1))
        else:
            slots.append(match.group(3))
        return _token(len(slots) - 1)

    text = _MANUAL.sub(manual, text)

    def tag(match: re.Match) -> str:
        slots.append(match.group(0))
        return _token(len(slots) - 1)

    text = _TAG.sub(tag, text)
    return text, slots


def _restore(text: str, slots: list[str]) -> str:
    for index, value in enumerate(slots):
        text = text.replace(_token(index), value)
    return text


def normalize_text(
    text: str,
    *,
    profile: str | Profile = "umum",
    mode_id: str | None = None,
    lexicon: Lexicon | None = None,
    locale: str = "id",
    overlay: dict | None = None,
    enabled: bool = True,
) -> tuple[str, list[str]]:
    warnings: list[str] = []
    if _ARABIC.search(text):
        warnings.append("arabic_script_detected")
    if isinstance(profile, Profile) and enabled and not overlay:
        active = profile
    else:
        name = profile if isinstance(profile, str) else "umum"
        active = resolve_profile(name, enabled=enabled, overlay=overlay)
    protected, slots = _protect(text)
    if active == PROFILES["off"] or not any(
        getattr(active, item.name) for item in fields(Profile)
    ):
        return _restore(protected, slots), warnings
    result = protected
    if active.emails:
        result = replace_emails(result)
    if active.urls:
        result = replace_urls(result)
    if active.currency:
        result = replace_currency(result, locale)
    if active.percent:
        result = replace_percent(result, locale)
    if active.dates:
        result = replace_dates(result, short=active.short_dates)
    if active.times:
        result = replace_times(result, colloquial_ranges=active.time_ranges_colloquial)
    if active.hijri:
        result = replace_hijri(result)
    if active.qs_hr:
        result = replace_quran_hadith(result)
    if active.islamic:
        result = result.replace("ﷺ", "shallallahu 'alaihi wa sallam")
    if active.phones:
        result = replace_phones(result)
    if active.formulas:
        result = replace_formulas(result, locale)
    if active.units:
        result = replace_units(result, locale)
    if active.ordinals:
        result = replace_ordinals(result)
    if active.roman:
        result = replace_roman_context(result)
    if lexicon is not None:
        result = apply_entries(result, lexicon.entries_for(mode_id, active.allowed_types()))
    if active.numbers:
        result = replace_numbers(result, locale)
    if active.symbols:
        result = replace_symbols(result)
    result = re.sub(r"[ \t]{2,}", " ", result)
    result = re.sub(r" +\n", "\n", result)
    return _restore(result, slots).strip(), warnings
