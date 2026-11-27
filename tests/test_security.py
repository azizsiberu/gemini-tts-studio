from app.ratelimit import SlidingWindowLimiter
from app.security import generate_api_key, hash_key, key_prefix


def test_key_format_and_hash():
    full = generate_api_key()
    assert full.startswith("gtts_")
    assert key_prefix(full) == full[:8]
    assert len(key_prefix(full)) == 8
    assert hash_key(full) != full
    assert hash_key(full) == hash_key(full)
    other = generate_api_key()
    assert other != full


def test_sliding_window():
    limiter = SlidingWindowLimiter()
    assert limiter.check(1, 2, now=0)[0] is True
    assert limiter.check(1, 2, now=1)[0] is True
    ok, retry = limiter.check(1, 2, now=2)
    assert ok is False
    assert retry >= 1
    assert limiter.check(1, 2, now=61)[0] is True
