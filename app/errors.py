import math


def retry_after_header(delay: float | None, default: int = 2) -> str:
    if delay is None:
        return str(default)
    try:
        seconds = float(delay)
    except (TypeError, ValueError):
        return str(default)
    if seconds <= 0:
        return str(default)
    return str(max(1, math.ceil(seconds)))


class APIError(Exception):
    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.headers = headers or {}


class RetryableUpstream(Exception):
    def __init__(
        self,
        status: int | None = None,
        retry_after: float | None = None,
        timeout: bool = False,
        message: str = "",
        daily_quota: bool = False,
    ) -> None:
        super().__init__(message or "upstream")
        self.status = status
        self.retry_after = retry_after
        self.timeout = timeout
        self.message = message
        self.daily_quota = daily_quota


class FatalUpstream(Exception):
    def __init__(self, status: int | None, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message
