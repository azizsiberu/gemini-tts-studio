import hashlib
import hmac
import secrets

from app.errors import APIError

_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"


def hash_key(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def text_fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def secrets_equal(provided: str, expected: str) -> bool:
    if not provided or not expected:
        return False
    return hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))


def _base62(data: bytes) -> str:
    number = int.from_bytes(data, "big")
    chars: list[str] = []
    while number:
        number, rem = divmod(number, 62)
        chars.append(_ALPHABET[rem])
    return "".join(reversed(chars)) or "0"


def generate_api_key() -> tuple[str, str, str]:
    raw = bytearray(secrets.token_bytes(32))
    raw[0] |= 0x01
    token = "gtts_" + _base62(bytes(raw))
    prefix = token[:8]
    return token, prefix, hash_key(token)


def read_api_key(headers) -> str:
    direct = headers.get("x-api-key") or headers.get("X-API-Key")
    if direct:
        return direct.strip()
    auth = headers.get("authorization") or headers.get("Authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return ""


def load_api_key_row(headers, db):
    raw = read_api_key(headers)
    if not raw:
        raise APIError(
            401,
            "missing_api_key",
            "API key tidak ada. Kirim header X-API-Key atau Authorization Bearer.",
        )
    row = db.query_one("SELECT * FROM api_keys WHERE key_hash = ?", (hash_key(raw),))
    if row is None:
        raise APIError(403, "invalid_api_key", "API key tidak dikenali.")
    if row["revoked_at"] or not row["active"]:
        raise APIError(403, "key_disabled", "API key ini nonaktif.")
    return row


def require_admin(headers, secret: str) -> None:
    provided = headers.get("x-admin-secret") or headers.get("X-Admin-Secret") or ""
    provided = provided.strip()
    if not provided:
        raise APIError(
            401,
            "missing_api_key",
            "Admin secret tidak ada. Kirim header X-Admin-Secret.",
        )
    if not secrets_equal(provided, secret):
        raise APIError(403, "invalid_admin_secret", "Admin secret salah.")
