"""Print non-secret setup checks for the local ISALIN authentication system."""

from __future__ import annotations

import os
import time

from dotenv import load_dotenv

from app.auth import issue_token, token_claims, verify_password
from app.db import get_connection, get_database_path


def main() -> None:
    """Check the configured database and admin authentication without mutations."""
    load_dotenv()
    database_path = get_database_path()
    print(f"Database path: {database_path}")
    print(f"Database file exists: {database_path.is_file()}")
    if not database_path.is_file():
        return

    db = get_connection(str(database_path))
    try:
        admin_username = os.getenv("ADMIN_USERNAME", "").strip()
        admin_password = os.getenv("ADMIN_PASSWORD", "")
        row = None
        if admin_username:
            row = db.execute(
                "SELECT id, pw_hash, active, locked_until FROM users WHERE username = ?",
                (admin_username,),
            ).fetchone()

        has_admin_role = bool(
            row
            and db.execute(
                "SELECT 1 FROM user_roles ur JOIN roles r ON r.id = ur.role_id "
                "WHERE ur.user_id = ? AND r.name = 'admin'",
                (row["id"],),
            ).fetchone()
        )
        translator_role_exists = bool(
            db.execute("SELECT 1 FROM roles WHERE name = 'translator'").fetchone()
        )
        print(f"Admin username configured: {bool(admin_username)}")
        print(f"Admin account exists: {bool(row)}")
        print(f"Admin account is active: {bool(row and row['active'])}")
        print(f"Admin role assigned: {has_admin_role}")
        print(f"Translator role initialized: {translator_role_exists}")
        print(
            "Configured password matches admin account: "
            f"{bool(row and verify_password(admin_password, row['pw_hash']))}"
        )
        print(
            "Admin account is locked: "
            f"{bool(row and row['locked_until'] and row['locked_until'] > time.time())}"
        )

        token_setup_works = False
        if row and has_admin_role and row["active"]:
            try:
                token_setup_works = token_claims(issue_token(row["id"])) is not None
            except (RuntimeError, ValueError, TypeError):
                pass
        print(f"JWT token setup works: {token_setup_works}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
