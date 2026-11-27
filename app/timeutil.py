from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

WIB = ZoneInfo("Asia/Jakarta")


def now_wib() -> datetime:
    return datetime.now(WIB)


def iso_wib(moment: datetime | None = None) -> str:
    current = moment or now_wib()
    if current.tzinfo is None:
        current = current.replace(tzinfo=WIB)
    return current.astimezone(WIB).isoformat(timespec="seconds")


def start_of_day_iso() -> str:
    current = now_wib().replace(hour=0, minute=0, second=0, microsecond=0)
    return current.isoformat(timespec="seconds")


def seconds_until_midnight() -> int:
    current = now_wib()
    nxt = (current + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(1, int((nxt - current).total_seconds()))
