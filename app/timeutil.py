from datetime import datetime, timedelta, timezone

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
