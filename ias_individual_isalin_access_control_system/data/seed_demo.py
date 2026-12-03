"""Initialize roles and fictional demo accounts without repository passwords."""

from __future__ import annotations

import getpass
import os
import secrets
from contextlib import closing

from dotenv import load_dotenv

from app.auth import hash_password
from app.db import get_connection, init_db
from app.rbac import ROLE_PERMISSIONS as PERMISSIONS, seed_rbac
DEMO_ACCOUNTS = {
    "translator_demo": "translator",
    "reviewer_demo": "reviewer",
    "auditor_demo": "auditor",
}


def _admin_credentials() -> tuple[str, str]:
    """Read initial admin credentials from the environment or a private prompt."""
    username = os.getenv("ADMIN_USERNAME", "").strip()
    password = os.getenv("ADMIN_PASSWORD", "")
    if not username and os.isatty(0):
        username = input("Initial admin username: ").strip()
    if not password and os.isatty(0):
        password = getpass.getpass("Initial admin password: ")
    if not username or not password:
        raise RuntimeError("Set ADMIN_USERNAME and ADMIN_PASSWORD or run interactively")
    if username.startswith("replace-") or password.startswith("replace-"):
        raise RuntimeError("Replace the example admin credentials before seeding")
    return username, password


def _role_id(db, role: str) -> int:
    """Return a role ID after ensuring the role exists."""
    row = db.execute("SELECT id FROM roles WHERE name = ?", (role,)).fetchone()
    if row is None:
        raise RuntimeError(f"Required role is missing: {role}")
    return row["id"]


def _ensure_account(db, username: str, password: str, role: str) -> tuple[int, bool]:
    """Create a fictional account if absent and attach its one demo role."""
    row = db.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
    created = row is None
    if created:
        cursor = db.execute(
            "INSERT INTO users(username, pw_hash) VALUES(?, ?)",
            (username, hash_password(password)),
        )
        user_id = cursor.lastrowid
    else:
        user_id = row["id"]
    role_id = _role_id(db, role)
    db.execute("INSERT OR IGNORE INTO user_roles(user_id, role_id) VALUES(?, ?)", (user_id, role_id))
    return user_id, created


def seed(db, admin_username: str | None = None, admin_password: str | None = None) -> int:
    """Create the schema, role data, demo accounts, and sample learning records."""
    init_db(db)
    seed_rbac(db)

    if admin_username is None or admin_password is None:
        env_username, env_password = _admin_credentials()
        admin_username = admin_username or env_username
        admin_password = admin_password or env_password
    admin_id, admin_created = _ensure_account(db, admin_username.strip(), admin_password, "admin")
    if not admin_created:
        db.execute("UPDATE users SET active = 1 WHERE id = ?", (admin_id,))

    demo_ids = {}
    first_run_credentials = []
    for username, role in DEMO_ACCOUNTS.items():
        password = secrets.token_urlsafe(18)
        user_id, created = _ensure_account(db, username, password, role)
        demo_ids[role] = user_id
        if created:
            first_run_credentials.append((username, password))

    for latin, baybayin, description in (
        ("a", "ᜀ", "Vowel a"),
        ("ka", "ᜃ", "Syllable ka"),
        ("ba", "ᜊ", "Syllable ba"),
    ):
        db.execute(
            "INSERT OR IGNORE INTO glossaries(latin, baybayin, description, created_by) "
            "VALUES(?, ?, ?, ?)",
            (latin, baybayin, description, admin_id),
        )

    translation = db.execute(
        "SELECT id FROM translations WHERE owner_id = ? AND source_text = ?",
        (demo_ids["translator"], "Ako ay nag-aaral."),
    ).fetchone()
    if translation is None:
        cursor = db.execute(
            "INSERT INTO translations(owner_id, source_text, result_text, final_consonant) "
            "VALUES(?, ?, ?, ?)",
            (demo_ids["translator"], "Ako ay nag-aaral.", "ᜀᜃᜓ ᜀᜌ᜔ ᜈᜄ᜔ᜀᜀᜇᜎ᜔", "virama"),
        )
        translation_id = cursor.lastrowid
    else:
        translation_id = translation["id"]
    db.execute(
        "INSERT OR IGNORE INTO review_requests(translation_id, requested_by) VALUES(?, ?)",
        (translation_id, demo_ids["translator"]),
    )
    db.commit()

    if first_run_credentials:
        print("One-time fictional demo credentials (save these outside the repository):")
        for username, password in first_run_credentials:
            print(f"{username}: {password}")
    return admin_id


def main() -> None:
    """Seed the configured SQLite database."""
    load_dotenv()
    with closing(get_connection()) as db:
        seed(db)


if __name__ == "__main__":
    main()
