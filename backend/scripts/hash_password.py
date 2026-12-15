"""Create the value for ADMIN_PASSWORD_HASH.

    python -m scripts.hash_password

You are asked for the password (it is not shown or stored). Paste the printed line into
your .env file. The single quotes are part of the line: they stop Docker Compose from
treating the ``$`` characters in the hash as variables.
"""

from __future__ import annotations

import getpass

from app.admin.auth import hash_password


def main() -> int:
    password = getpass.getpass("Admin password (min 12 characters): ")
    if len(password) < 12:
        raise SystemExit("Use at least 12 characters.")
    if getpass.getpass("Repeat password: ") != password:
        raise SystemExit("Passwords do not match.")
    print(f"ADMIN_PASSWORD_HASH='{hash_password(password)}'")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
