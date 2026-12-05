"""Password authentication and short-lived token helpers for ISALIN."""

from __future__ import annotations

import os
import time
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

BCRYPT_ROUNDS = 12
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_SECONDS = 15 * 60
TOKEN_MINUTES = 20
BLOCKED_PASSWORDS = {
    "password123",
    "password1234",
    "qwerty123456",
    "letmein12345",
    "admin123456",
    "iloveyou123",
    "welcome12345",
    "changeme1234",
}
_DUMMY_HASH = bcrypt.hashpw(b"not-a-real-account-password", bcrypt.gensalt(BCRYPT_ROUNDS))


def _jwt_secret() -> str:
    """Return the configured signing secret, refusing example or short keys."""
    secret = os.getenv("JWT_SECRET", "")
    if len(secret) < 32 or secret.startswith("replace-"):
        raise RuntimeError("JWT_SECRET must be configured with at least 32 characters")
    return secret


def validate_password(plain: str) -> None:
    """Raise a user-safe validation message when a password breaks policy."""
    if not isinstance(plain, str) or not plain:
        raise ValueError("Enter a password.")
    if len(plain) < 12:
        raise ValueError("Password is too short. Use at least 12 characters.")
    if len(plain.encode("utf-8")) > 72:
        raise ValueError("Password is too long. Use no more than 72 UTF-8 bytes.")
    if plain.casefold() in BLOCKED_PASSWORDS:
        raise ValueError("This password is too common. Choose a different one.")


def hash_password(plain: str) -> str:
    """Return a salted bcrypt hash after enforcing the password policy."""
    validate_password(plain)
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt(BCRYPT_ROUNDS)).decode("ascii")


def verify_password(plain: str, stored_hash: str) -> bool:
    """Check a password safely, returning false for invalid inputs or hashes."""
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), stored_hash.encode("ascii"))
    except (AttributeError, UnicodeError, ValueError):
        return False


def register_user(db, username: str, password: str) -> int:
    """Create a self-registered user account and append its audit event."""
    username = _validate_username(username)
    password_hash = hash_password(password)
    role = db.execute("SELECT id FROM roles WHERE name = ?", ("user",)).fetchone()
    if role is None:
        raise RuntimeError("Database roles are not initialized")
    cursor = db.execute(
        "INSERT INTO users(username, pw_hash) VALUES(?, ?)",
        (username, password_hash),
    )
    user_id = cursor.lastrowid
    db.execute("INSERT INTO user_roles(user_id, role_id) VALUES(?, ?)", (user_id, role["id"]))
    from app.audit import log_event

    try:
        log_event(db, user_id, "auth.register", "account", "OK")
    except Exception:
        db.rollback()
        raise
    return user_id


def _validate_username(username: str) -> str:
    """Normalize and bound usernames before inserting them into the database."""
    if not isinstance(username, str):
        raise ValueError("Enter a username using printable text.")
    value = username.strip()
    if not value:
        raise ValueError("Enter a username.")
    if len(value) > 80:
        raise ValueError("Username is too long. Use no more than 80 characters.")
    if any(ord(char) < 32 for char in value):
        raise ValueError("Username cannot contain control characters.")
    return value


def login(db, username: str, password: str) -> tuple[int | None, str]:
    """Authenticate with a generic failure response, lockout, and audit logging."""
    from app.audit import log_event

    if not isinstance(username, str):
        username = ""
    if not isinstance(password, str):
        password = ""
    row = db.execute(
        "SELECT id, pw_hash, active, failed, locked_until FROM users WHERE username = ?",
        (username.strip()[:80],),
    ).fetchone()
    # The dummy bcrypt check keeps unknown usernames closer in cost to real accounts.
    password_hash = row["pw_hash"] if row else None
    password_ok = verify_password(password, password_hash or _DUMMY_HASH.decode("ascii"))
    user_id = row["id"] if row else None
    try:
        # Acquire the write reservation before reading mutable lockout state. In
        # WAL mode a deferred read transaction cannot always upgrade after a
        # concurrent login has committed (SQLITE_BUSY_SNAPSHOT / database locked).
        db.execute("BEGIN IMMEDIATE")
        if user_id is not None:
            row = db.execute(
                "SELECT id, pw_hash, active, failed, locked_until FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            # A password reset during bcrypt verification invalidates this login.
            password_ok = password_ok and bool(row and row["pw_hash"] == password_hash)
        now = time.time()
        locked = bool(row and row["locked_until"] and row["locked_until"] > now)
        success = bool(row and row["active"] and not locked and password_ok)

        if row and locked:
            # Do not extend the lockout on every retry. Otherwise entering the
            # right password during a lockout continually pushes expiry forward.
            pass
        elif row:
            if success:
                db.execute("UPDATE users SET failed = 0, locked_until = NULL WHERE id = ?", (row["id"],))
            else:
                failures = row["failed"] + 1
                lock_until = now + LOCKOUT_SECONDS if failures >= MAX_FAILED_ATTEMPTS else row["locked_until"]
                db.execute(
                    "UPDATE users SET failed = ?, locked_until = ? WHERE id = ?",
                    (failures, lock_until, row["id"]),
                )
        log_event(db, row["id"] if row else None, "auth.login", "account", "OK" if success else "DENIED")
    except Exception:
        db.rollback()
        raise
    if success:
        return row["id"], issue_token(row["id"])
    return None, "Invalid username or password"


def issue_token(user_id: int) -> str:
    """Issue a short-lived HS256 token containing identity but no permissions."""
    now = datetime.now(timezone.utc)
    claims = {
        "sub": str(int(user_id)),
        "iat": now,
        "exp": now + timedelta(minutes=TOKEN_MINUTES),
        "jti": os.urandom(16).hex(),
    }
    return jwt.encode(claims, _jwt_secret(), algorithm="HS256")


def token_claims(token: str) -> dict | None:
    """Return validated token claims or None without exposing decode errors."""
    try:
        claims = jwt.decode(
            token,
            _jwt_secret(),
            algorithms=["HS256"],
            options={"require": ["sub", "exp", "iat", "jti"]},
        )
        if not str(claims["sub"]).isdigit():
            return None
        return claims
    except (jwt.InvalidTokenError, TypeError, ValueError, RuntimeError):
        return None


def user_from_token(token: str, db=None) -> int | None:
    """Resolve an active, non-revoked token subject against the current database."""
    claims = token_claims(token)
    if not claims:
        return None
    owns_connection = db is None
    if owns_connection:
        from app.db import get_connection

        db = get_connection()
    try:
        user_id = int(claims["sub"])
        row = db.execute("SELECT active FROM users WHERE id = ?", (user_id,)).fetchone()
        revoked = db.execute("SELECT 1 FROM revoked_tokens WHERE jti = ?", (claims["jti"],)).fetchone()
        return user_id if row and row["active"] and not revoked else None
    except Exception:
        return None
    finally:
        if owns_connection:
            db.close()


def logout(token: str, db=None) -> bool:
    """Revoke a valid token ID so subsequent requests reject the session."""
    claims = token_claims(token)
    if not claims:
        return False
    owns_connection = db is None
    if owns_connection:
        from app.db import get_connection

        db = get_connection()
    try:
        db.execute(
            "INSERT OR IGNORE INTO revoked_tokens(jti, expires_at) VALUES(?, ?)",
            (claims["jti"], claims["exp"]),
        )
        db.commit()
        return True
    except Exception:
        db.rollback()
        return False
    finally:
        if owns_connection:
            db.close()
