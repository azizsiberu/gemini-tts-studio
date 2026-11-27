import argparse
import json

from app.cache import AudioCache
from app.config import load_settings
from app.db import Database
from app.security import generate_api_key
from app.timeutil import iso_wib


def main() -> None:
    parser = argparse.ArgumentParser(prog="studio-suara")
    sub = parser.add_subparsers(dest="command", required=True)

    create = sub.add_parser("create-key", help="Buat App API Key. Nilai lengkap hanya muncul di sini.")
    create.add_argument("--name", required=True)
    create.add_argument("--rpm", type=int, default=None)
    create.add_argument("--quota", type=int, default=None)
    create.add_argument("--script-helper", action="store_true")

    sub.add_parser("list-keys")
    revoke = sub.add_parser("revoke")
    revoke.add_argument("--id", type=int, required=True)
    sub.add_parser("cleanup-cache")

    args = parser.parse_args()
    settings = load_settings()
    db = Database(settings.database_path)

    if args.command == "create-key":
        token, prefix, digest = generate_api_key()
        created = iso_wib()
        key_id = db.execute(
            """
            INSERT INTO api_keys (
                name, key_hash, prefix, active, rate_limit_rpm, quota_chars_per_day,
                script_helper_allowed, created_at
            ) VALUES (?, ?, ?, 1, ?, ?, ?, ?)
            """,
            (args.name, digest, prefix, args.rpm, args.quota, int(args.script_helper), created),
        )
        print(
            json.dumps(
                {
                    "id": key_id,
                    "name": args.name,
                    "prefix": prefix,
                    "key": token,
                    "created_at": created,
                },
                ensure_ascii=False,
            )
        )
        return

    if args.command == "list-keys":
        rows = db.query(
            "SELECT id, name, prefix, active, revoked_at, rate_limit_rpm, quota_chars_per_day, created_at, last_used_at FROM api_keys ORDER BY id"
        )
        print(
            json.dumps(
                [
                    {
                        "id": row["id"],
                        "name": row["name"],
                        "prefix": row["prefix"],
                        "active": bool(row["active"]) and not row["revoked_at"],
                        "revoked": bool(row["revoked_at"]),
                        "rate_limit_rpm": row["rate_limit_rpm"],
                        "quota_chars_per_day": row["quota_chars_per_day"],
                        "created_at": row["created_at"],
                        "last_used_at": row["last_used_at"],
                    }
                    for row in rows
                ],
                ensure_ascii=False,
                indent=2,
            )
        )
        return

    if args.command == "revoke":
        row = db.query_one("SELECT id, revoked_at FROM api_keys WHERE id = ?", (args.id,))
        if row is None:
            raise SystemExit("Key tidak ditemukan.")
        if not row["revoked_at"]:
            db.execute(
                "UPDATE api_keys SET active = 0, revoked_at = ? WHERE id = ?",
                (iso_wib(), args.id),
            )
        print(json.dumps({"id": args.id, "revoked": True}))
        return

    if args.command == "cleanup-cache":
        removed = AudioCache(settings).cleanup()
        print(json.dumps({"removed": removed}))


if __name__ == "__main__":
    main()
