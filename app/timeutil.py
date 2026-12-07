from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

WIB = timezone(timedelta(hours=7))


def now_wib() -> datetime:
    return datetime.now(WIB)


def iso_wib(dt: datetime | None = None) -> str:
    value = dt or now_wib()
    if value.tzinfo is None:
        value = value.replace(tzinfo=WIB)
    return value.astimezone(WIB).isoformat(timespec="seconds")


def wib_midnight(day_offset: int = 0) -> datetime:
    now = now_wib()
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return start + timedelta(days=day_offset)


def seconds_until_wib_midnight() -> int:
    now = now_wib()
    nxt = wib_midnight(1)
    return max(1, int((nxt - now).total_seconds()))


def seconds_until_pacific_midnight() -> int:
    """Gemini daily quota resets at midnight Pacific, not WIB."""
    now = datetime.now(ZoneInfo("America/Los_Angeles"))
    nxt = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(60, int((nxt - now).total_seconds()))
