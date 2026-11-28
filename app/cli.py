import argparse
import json

from app.config import Settings
from app.db import Database
from app.security import (
    generate_api_key,
    hash_key,
    hash_password,
    is_valid_email,
    key_prefix,
    normalize_email,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)

    create = sub.add_parser("create-key", help="Buat App API Key. Key lengkap hanya tampil di sini.")
    create.add_argument("--name", required=True)
    create.add_argument("--rpm", type=int, default=None)
    create.add_argument("--quota", type=int, default=None)
    create.add_argument("--script-helper", action="store_true")

    sub.add_parser("list-keys")

    revoke = sub.add_parser("revoke")
    revoke.add_argument("--id", type=int, required=True)

    create_user = sub.add_parser("create-user", help="Buat akun pengguna baru.")
    create_user.add_argument("--email", required=True)
    create_user.add_argument("--name", required=True)
    create_user.add_argument("--password", required=True)
    create_user.add_argument("--admin", action="store_true")

    args = parser.parse_args(argv)
    settings = Settings()
    db = Database(settings.database_path)
    try:
        if args.cmd == "create-user":
            email = normalize_email(args.email)
            if not is_valid_email(email) or len(args.password) < 8:
                print(json.dumps({"error": "Email tidak valid atau kata sandi kurang dari 8 karakter."}))
                return 1
            if db.find_user_by_email(email) is not None:
                print(json.dumps({"error": "Email sudah terdaftar."}))
                return 1
            role = "admin" if args.admin else "member"
            uid = db.create_user(
                email=email,
                name=args.name.strip(),
                password_hash=hash_password(args.password),
                role=role,
            )
            print(json.dumps({"id": uid, "email": email, "name": args.name.strip(), "role": role}, ensure_ascii=False))
            return 0
        if args.cmd == "create-key":
            full = generate_api_key()
            key_id = db.create_key(
                name=args.name,
                key_hash=hash_key(full),
                prefix=key_prefix(full),
                rate_limit_rpm=args.rpm,
                quota_chars_per_day=args.quota,
                script_helper_allowed=args.script_helper,
            )
            print(
                json.dumps(
                    {"id": key_id, "name": args.name, "key": full, "prefix": key_prefix(full)},
                    ensure_ascii=False,
                )
            )
            return 0
        if args.cmd == "list-keys":
            rows = []
            for row in db.list_keys():
                rows.append(
                    {
                        "id": row["id"],
                        "name": row["name"],
                        "prefix": row["prefix"],
                        "active": bool(row["active"]) and not row["revoked_at"],
                        "revoked_at": row["revoked_at"],
                    }
                )
            print(json.dumps(rows, ensure_ascii=False, indent=2))
            return 0
        if args.cmd == "revoke":
            from app.timeutil import iso_wib

            if db.get_key(args.id) is None:
                print(json.dumps({"error": "Key tidak ditemukan."}))
                return 1
            db.update_key(args.id, {"active": 0, "revoked_at": iso_wib()})
            print(json.dumps({"id": args.id, "revoked": True}))
            return 0
    finally:
        db.close()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
