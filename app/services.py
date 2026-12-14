"""Token-authenticated, permission-checked ISALIN business operations."""

from __future__ import annotations

import logging
import os
import sqlite3
import threading

from app.audit import log_event, verify_chain
from app.auth import (
    hash_password,
    login,
    logout,
    register_user,
    user_from_token,
    verify_password,
)
from app.crypto import decrypt_field, encrypt_field
from app.db import get_connection, init_db
from app.rbac import PermissionDenied, ensure_not_last_admin, has_permission, require, seed_rbac

_DB_INIT_LOCK = threading.Lock()
_INITIALIZED_DBS: set[str] = set()


def open_database() -> tuple[sqlite3.Connection, str]:
    """Open a SQLite connection and initialize schema, RBAC, and admin once per DB path."""
    db = get_connection()
    database_row = db.execute("PRAGMA database_list").fetchone()
    db_path = os.path.abspath(database_row["file"])
    with _DB_INIT_LOCK:
        if db_path not in _INITIALIZED_DBS:
            init_db(db)
            seed_rbac(db)
            try:
                from data.seed_demo import ensure_admin

                ensure_admin(db)
            except RuntimeError as exc:
                logging.warning("Configured admin account was not seeded: %s", exc)
            _INITIALIZED_DBS.add(db_path)
    return db, db_path


def get_session_profile(db, token: str | None) -> dict | None:
    """Resolve an active session token into user id, username, and assigned role."""
    if not token:
        return None
    uid = user_from_token(token, db)
    if not uid:
        return None
    row = db.execute(
        "SELECT u.username, r.name FROM users u "
        "LEFT JOIN user_roles ur ON ur.user_id = u.id "
        "LEFT JOIN roles r ON r.id = ur.role_id "
        "WHERE u.id = ?",
        (uid,),
    ).fetchone()
    return {
        "user_id": uid,
        "username": row["username"] if row else None,
        "role": row["name"] if row and row["name"] else "guest",
    }


def login_account(db, username: str, password: str) -> tuple[int | None, str]:
    """Authenticate an account through the auth module."""
    return login(db, username, password)


def register_account(db, username: str, password: str) -> int:
    """Register a standard user account, normalizing duplicate-username errors."""
    try:
        return register_user(db, username, password)
    except sqlite3.IntegrityError as exc:
        raise ValueError("That username is unavailable. Choose a different username.") from exc


def logout_account(db, token: str) -> None:
    """Revoke an active session token."""
    logout(token, db)


def _actor(db, token: str | None, permission: str) -> int:
    """Resolve an active caller and audit a denied protected operation."""
    user_id = user_from_token(token, db) if token else None
    if not user_id or not has_permission(db, user_id, permission):
        log_event(db, user_id, "authz.denied", permission, "DENIED")
        raise PermissionDenied("Permission denied")
    return user_id


def _record(db, actor_id: int, action: str, target: object = "") -> None:
    """Commit a pending change together with its audit event, rolling back on error."""
    try:
        log_event(db, actor_id, action, str(target), "OK")
    except Exception:
        db.rollback()
        raise


def _deny(db, actor_id: int, target: str) -> None:
    """Append a denial event before the calling service rejects an action."""
    log_event(db, actor_id, "authz.denied", target, "DENIED")


def _text(value: str, field: str, maximum: int, allow_empty: bool = False) -> str:
    """Validate bounded user text before it reaches SQLite or encryption."""
    if not isinstance(value, str):
        raise ValueError(f"{field} must be text")
    clean = value.strip()
    if (not clean and not allow_empty) or len(clean) > maximum:
        raise ValueError(f"{field} must contain at most {maximum} characters")
    return clean


def _positive_id(value: int, field: str = "ID") -> int:
    """Require a positive integer record identifier."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{field} must be a positive integer")
    return value


def _reauthenticate(db, actor_id: int, password: str) -> None:
    """Require the administrator's current password for sensitive account actions."""
    row = db.execute("SELECT pw_hash, active FROM users WHERE id = ?", (actor_id,)).fetchone()
    if not row or not row["active"] or not verify_password(password, row["pw_hash"]):
        log_event(db, actor_id, "authz.reauthentication", "sensitive-action", "DENIED")
        raise PermissionDenied("Current password was not accepted")


@require("translation:create")
def create_translation(db, actor_id, source_text, result_text, final_consonant="virama") -> int:
    """Create an owned translation after permission and input checks."""
    source = _text(source_text, "Source text", 10000)
    result = _text(result_text, "Result text", 20000)
    if final_consonant not in ("virama", "drop"):
        raise ValueError("Final consonant mode is invalid")
    cursor = db.execute(
        "INSERT INTO translations(owner_id, source_text, result_text, final_consonant) "
        "VALUES(?, ?, ?, ?)",
        (actor_id, source, result, final_consonant),
    )
    _record(db, actor_id, "translation.create", cursor.lastrowid)
    return cursor.lastrowid


@require("translation:read")
def list_translations(db, actor_id) -> list[dict]:
    """Read the authenticated user's own translation history."""
    rows = db.execute(
        "SELECT * FROM translations WHERE owner_id = ? ORDER BY favorite DESC, created_at DESC",
        (actor_id,),
    ).fetchall()
    _record(db, actor_id, "translation.read", "collection")
    return [dict(row) for row in rows]


@require("translation:update")
def update_translation(db, actor_id, translation_id, source_text, result_text, final_consonant) -> None:
    """Update an owned translation, rejecting IDOR and malformed values."""
    item_id = _positive_id(translation_id, "Translation ID")
    row = db.execute("SELECT owner_id FROM translations WHERE id = ?", (item_id,)).fetchone()
    if not row or row["owner_id"] != actor_id:
        log_event(db, actor_id, "authz.denied", f"translation:{item_id}", "DENIED")
        raise PermissionDenied("Translation is unavailable")
    source = _text(source_text, "Source text", 10000)
    result = _text(result_text, "Result text", 20000)
    if final_consonant not in ("virama", "drop"):
        raise ValueError("Final consonant mode is invalid")
    db.execute(
        "UPDATE translations SET source_text = ?, result_text = ?, final_consonant = ? WHERE id = ?",
        (source, result, final_consonant, item_id),
    )
    _record(db, actor_id, "translation.update", item_id)


@require("translation:delete")
def delete_translation(db, actor_id, translation_id) -> None:
    """Delete an owned translation and append its audit event atomically."""
    item_id = _positive_id(translation_id, "Translation ID")
    row = db.execute("SELECT owner_id FROM translations WHERE id = ?", (item_id,)).fetchone()
    if not row or row["owner_id"] != actor_id:
        log_event(db, actor_id, "authz.denied", f"translation:{item_id}", "DENIED")
        raise PermissionDenied("Translation is unavailable")
    db.execute("DELETE FROM translations WHERE id = ?", (item_id,))
    _record(db, actor_id, "translation.delete", item_id)


@require("translation:update")
def toggle_favorite(db, actor_id, translation_id) -> bool:
    """Toggle the favorite flag on an owned translation."""
    item_id = _positive_id(translation_id, "Translation ID")
    row = db.execute("SELECT owner_id, favorite FROM translations WHERE id = ?", (item_id,)).fetchone()
    if not row or row["owner_id"] != actor_id:
        log_event(db, actor_id, "authz.denied", f"translation:{item_id}", "DENIED")
        raise PermissionDenied("Translation is unavailable")
    next_state = 0 if row["favorite"] else 1
    db.execute("UPDATE translations SET favorite = ? WHERE id = ?", (next_state, item_id))
    _record(db, actor_id, "translation.favorite", item_id)
    return bool(next_state)


@require("glossary:read")
def record_quiz_score(db, actor_id, score: int, total: int) -> int:
    """Persist a completed practice quiz score for a signed-in user."""
    if isinstance(score, bool) or isinstance(total, bool) or not isinstance(score, int) or not isinstance(total, int):
        raise ValueError("Quiz score must be integers")
    if total <= 0 or score < 0 or score > total:
        raise ValueError("Quiz score is out of range")
    cursor = db.execute(
        "INSERT INTO quiz_scores(user_id, score, total) VALUES(?, ?, ?)",
        (actor_id, score, total),
    )
    _record(db, actor_id, "quiz.complete", f"{score}/{total}")
    return cursor.lastrowid


@require("glossary:read")
def list_quiz_scores(db, actor_id) -> list[dict]:
    """Return the signed-in user's recent practice quiz scores."""
    rows = db.execute(
        "SELECT id, score, total, created_at FROM quiz_scores WHERE user_id = ? ORDER BY id DESC LIMIT 10",
        (actor_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def list_word_of_day(db) -> list[dict]:
    """Return custom Word of the Day entries for public display."""
    rows = db.execute("SELECT id, word, meaning, created_at FROM word_of_day ORDER BY id DESC").fetchall()
    return [dict(row) for row in rows]


@require("glossary:create")
def add_word_of_day(db, actor_id, word: str, meaning: str) -> int:
    """Create a custom Word of the Day entry for editors and admins."""
    clean_word = _text(word, "Word", 80)
    clean_meaning = _text(meaning, "Meaning", 200)
    cursor = db.execute(
        "INSERT INTO word_of_day(word, meaning, created_by) VALUES(?, ?, ?)",
        (clean_word, clean_meaning, actor_id),
    )
    _record(db, actor_id, "wotd.create", cursor.lastrowid)
    return cursor.lastrowid


@require("glossary:delete")
def delete_word_of_day(db, actor_id, item_id: int) -> None:
    """Delete a custom Word of the Day entry."""
    target_id = _positive_id(item_id, "Word ID")
    cursor = db.execute("DELETE FROM word_of_day WHERE id = ?", (target_id,))
    if cursor.rowcount != 1:
        raise ValueError("Word of the day entry is unavailable")
    _record(db, actor_id, "wotd.delete", target_id)


def list_quiz_questions(db) -> list[dict]:
    """Return custom quiz questions for practice mode."""
    rows = db.execute("SELECT * FROM quiz_questions ORDER BY id DESC").fetchall()
    return [dict(row) for row in rows]


@require("glossary:create")
def add_quiz_question(
    db, actor_id, prompt: str, answer: str, wrong1: str, wrong2: str, wrong3: str, explanation: str = ""
) -> int:
    """Create a custom 4-choice quiz question for editors and admins."""
    clean_prompt = _text(prompt, "Prompt", 200)
    clean_answer = _text(answer, "Correct answer", 80)
    clean_w1 = _text(wrong1, "Option 2", 80)
    clean_w2 = _text(wrong2, "Option 3", 80)
    clean_w3 = _text(wrong3, "Option 4", 80)
    clean_exp = _text(explanation, "Explanation", 300, allow_empty=True)
    cursor = db.execute(
        "INSERT INTO quiz_questions(prompt, answer, wrong1, wrong2, wrong3, explanation, created_by) "
        "VALUES(?, ?, ?, ?, ?, ?, ?)",
        (clean_prompt, clean_answer, clean_w1, clean_w2, clean_w3, clean_exp, actor_id),
    )
    _record(db, actor_id, "quiz.create", cursor.lastrowid)
    return cursor.lastrowid


@require("glossary:delete")
def delete_quiz_question(db, actor_id, item_id: int) -> None:
    """Delete a custom quiz question."""
    target_id = _positive_id(item_id, "Question ID")
    cursor = db.execute("DELETE FROM quiz_questions WHERE id = ?", (target_id,))
    if cursor.rowcount != 1:
        raise ValueError("Quiz question is unavailable")
    _record(db, actor_id, "quiz.delete", target_id)


@require("user:read")
def analytics_summary(db, actor_id) -> dict[str, int]:
    """Return aggregate usage counts for the administrator dashboard."""
    summary = {
        "users": db.execute("SELECT COUNT(*) FROM users").fetchone()[0],
        "active_users": db.execute("SELECT COUNT(*) FROM users WHERE active = 1").fetchone()[0],
        "translations": db.execute("SELECT COUNT(*) FROM translations").fetchone()[0],
        "favorites": db.execute("SELECT COUNT(*) FROM translations WHERE favorite = 1").fetchone()[0],
        "pending_reviews": db.execute("SELECT COUNT(*) FROM review_requests WHERE status = 'pending'").fetchone()[0],
        "quiz_attempts": db.execute("SELECT COUNT(*) FROM quiz_scores").fetchone()[0],
        "glossaries": db.execute("SELECT COUNT(*) FROM glossaries").fetchone()[0],
    }
    _record(db, actor_id, "analytics.read", "summary")
    return summary


def list_glossaries(db, token=None) -> list[dict]:
    """Read the public character guide, auditing authenticated readers."""
    actor_id = _actor(db, token, "glossary:read") if token else None
    rows = [dict(row) for row in db.execute("SELECT * FROM glossaries ORDER BY latin")]
    if actor_id:
        _record(db, actor_id, "glossary.read", "collection")
    return rows


def create_glossary(db, token, latin, baybayin, description="") -> int:
    """Create a validated guide entry for authorized curators."""
    actor_id = _actor(db, token, "glossary:create")
    latin_value = _text(latin, "Latin text", 100)
    baybayin_value = _text(baybayin, "Baybayin text", 100)
    detail = _text(description, "Description", 500, allow_empty=True)
    cursor = db.execute(
        "INSERT INTO glossaries(latin, baybayin, description, created_by) VALUES(?, ?, ?, ?)",
        (latin_value, baybayin_value, detail, actor_id),
    )
    _record(db, actor_id, "glossary.create", cursor.lastrowid)
    return cursor.lastrowid


def update_glossary(db, token, item_id, latin, baybayin, description="") -> None:
    """Update a guide entry after validating its ID and text fields."""
    actor_id = _actor(db, token, "glossary:update")
    glossary_id = _positive_id(item_id, "Glossary ID")
    if not db.execute("SELECT 1 FROM glossaries WHERE id = ?", (glossary_id,)).fetchone():
        raise ValueError("Glossary entry is unavailable")
    db.execute(
        "UPDATE glossaries SET latin = ?, baybayin = ?, description = ? WHERE id = ?",
        (
            _text(latin, "Latin text", 100),
            _text(baybayin, "Baybayin text", 100),
            _text(description, "Description", 500, allow_empty=True),
            glossary_id,
        ),
    )
    _record(db, actor_id, "glossary.update", glossary_id)


def delete_glossary(db, token, item_id) -> None:
    """Delete one guide entry and log the change."""
    actor_id = _actor(db, token, "glossary:delete")
    glossary_id = _positive_id(item_id, "Glossary ID")
    db.execute("DELETE FROM glossaries WHERE id = ?", (glossary_id,))
    _record(db, actor_id, "glossary.delete", glossary_id)


def create_review(db, token, translation_id) -> int:
    """Submit an owned translation for independent review."""
    actor_id = _actor(db, token, "review:create")
    item_id = _positive_id(translation_id, "Translation ID")
    row = db.execute("SELECT owner_id FROM translations WHERE id = ?", (item_id,)).fetchone()
    if not row or row["owner_id"] != actor_id:
        log_event(db, actor_id, "authz.denied", f"translation:{item_id}", "DENIED")
        raise PermissionDenied("Translation is unavailable")
    cursor = db.execute(
        "INSERT INTO review_requests(translation_id, requested_by) VALUES(?, ?)",
        (item_id, actor_id),
    )
    _record(db, actor_id, "review.create", cursor.lastrowid)
    return cursor.lastrowid


def review_request(db, token, request_id, status, notes=None) -> None:
    """Approve or reject another user's pending request with encrypted notes."""
    actor_id = _actor(db, token, "review:approve")
    review_id = _positive_id(request_id, "Review ID")
    if status not in ("approved", "rejected"):
        raise ValueError("Review status is invalid")
    row = db.execute(
        "SELECT requested_by, status FROM review_requests WHERE id = ?", (review_id,)
    ).fetchone()
    if not row or row["status"] != "pending" or row["requested_by"] == actor_id:
        log_event(db, actor_id, "authz.denied", f"review:{review_id}", "DENIED")
        raise PermissionDenied("Review request is unavailable")
    if notes is None:
        db.execute(
            "UPDATE review_requests SET reviewed_by = ?, status = ? WHERE id = ?",
            (actor_id, status, review_id),
        )
    else:
        note_text = _text(notes, "Review note", 2000, allow_empty=True)
        encrypted = encrypt_field(note_text) if note_text else None
        db.execute(
            "UPDATE review_requests SET reviewed_by = ?, status = ?, notes_enc = ? WHERE id = ?",
            (actor_id, status, encrypted, review_id),
        )
    _record(db, actor_id, f"review.{status}", review_id)


def list_reviews(db, token) -> list[dict]:
    """Read review requests and decrypt reviewer notes for authorized reviewers."""
    actor_id = _actor(db, token, "review:read")
    rows = [dict(row) for row in db.execute(
        "SELECT rr.*, t.source_text, t.result_text FROM review_requests rr "
        "JOIN translations t ON t.id = rr.translation_id ORDER BY rr.created_at DESC"
    )]
    for row in rows:
        row["notes"] = decrypt_field(row["notes_enc"]) if row.get("notes_enc") else ""
    _record(db, actor_id, "review.read", "collection")
    return rows


def delete_review(db, token, request_id) -> None:
    """Delete a review request only for a role with review:delete."""
    actor_id = _actor(db, token, "review:delete")
    review_id = _positive_id(request_id, "Review ID")
    db.execute("DELETE FROM review_requests WHERE id = ?", (review_id,))
    _record(db, actor_id, "review.delete", review_id)


def list_users(db, token) -> list[dict]:
    """Return account and role state to administrators, recording the read."""
    actor_id = _actor(db, token, "user:read")
    rows = db.execute(
        "SELECT u.id, u.username, u.active, u.created_at, group_concat(r.name, ', ') AS role "
        "FROM users u LEFT JOIN user_roles ur ON ur.user_id = u.id "
        "LEFT JOIN roles r ON r.id = ur.role_id GROUP BY u.id ORDER BY u.id"
    ).fetchall()
    _record(db, actor_id, "user.read", "collection")
    return [dict(row) for row in rows]


def create_user(db, token, actor_password, username, password, role) -> int:
    """Let an administrator create an account after current-password re-entry."""
    actor_id = _actor(db, token, "user:manage")
    _reauthenticate(db, actor_id, actor_password)
    from app.auth import _validate_username

    username_value = _validate_username(username)
    password_hash = hash_password(password)
    role_row = db.execute("SELECT id FROM roles WHERE name = ?", (role,)).fetchone()
    if not role_row:
        raise ValueError("Role is unavailable")
    cursor = db.execute(
        "INSERT INTO users(username, pw_hash) VALUES(?, ?)", (username_value, password_hash)
    )
    user_id = cursor.lastrowid
    db.execute("INSERT INTO user_roles(user_id, role_id) VALUES(?, ?)", (user_id, role_row["id"]))
    _record(db, actor_id, "user.create", user_id)
    return user_id


def set_role(db, token, user_id, role, actor_password) -> None:
    """Replace a user's role after reauthentication and admin safeguards."""
    actor_id = _actor(db, token, "user:manage")
    _reauthenticate(db, actor_id, actor_password)
    target_id = _positive_id(user_id, "User ID")
    if actor_id == target_id:
        _deny(db, actor_id, "user.role:self")
        raise PermissionDenied("Administrators cannot change their own roles")
    target = db.execute("SELECT active FROM users WHERE id = ?", (target_id,)).fetchone()
    role_row = db.execute("SELECT id FROM roles WHERE name = ?", (role,)).fetchone()
    if not target or not role_row:
        raise ValueError("User or role is unavailable")
    current = db.execute(
        "SELECT r.name FROM user_roles ur JOIN roles r ON r.id = ur.role_id WHERE ur.user_id = ?",
        (target_id,),
    ).fetchall()
    if any(row["name"] == "admin" for row in current) and role != "admin":
        try:
            ensure_not_last_admin(db, target_id)
        except PermissionDenied:
            _deny(db, actor_id, f"user.role:{target_id}")
            raise
    db.execute("DELETE FROM user_roles WHERE user_id = ?", (target_id,))
    db.execute("INSERT INTO user_roles(user_id, role_id) VALUES(?, ?)", (target_id, role_row["id"]))
    _record(db, actor_id, "user.role", target_id)


def deactivate_user(db, token, user_id, actor_password) -> None:
    """Deactivate another account after reauthentication and last-admin checks."""
    actor_id = _actor(db, token, "user:manage")
    _reauthenticate(db, actor_id, actor_password)
    target_id = _positive_id(user_id, "User ID")
    if actor_id == target_id:
        _deny(db, actor_id, "user.deactivate:self")
        raise PermissionDenied("Administrators cannot deactivate themselves")
    roles = db.execute(
        "SELECT r.name FROM user_roles ur JOIN roles r ON r.id = ur.role_id WHERE ur.user_id = ?",
        (target_id,),
    ).fetchall()
    if any(row["name"] == "admin" for row in roles):
        try:
            ensure_not_last_admin(db, target_id)
        except PermissionDenied:
            _deny(db, actor_id, f"user.deactivate:{target_id}")
            raise
    cursor = db.execute("UPDATE users SET active = 0 WHERE id = ?", (target_id,))
    if cursor.rowcount != 1:
        raise ValueError("User is unavailable")
    _record(db, actor_id, "user.deactivate", target_id)


def reactivate_user(db, token, user_id, actor_password) -> None:
    """Reactivate an account after an administrator re-enters their password."""
    actor_id = _actor(db, token, "user:manage")
    _reauthenticate(db, actor_id, actor_password)
    target_id = _positive_id(user_id, "User ID")
    cursor = db.execute("UPDATE users SET active = 1, failed = 0, locked_until = NULL WHERE id = ?", (target_id,))
    if cursor.rowcount != 1:
        raise ValueError("User is unavailable")
    _record(db, actor_id, "user.reactivate", target_id)


def reset_password(db, token, user_id, actor_password, new_password) -> None:
    """Reset another account's password with administrator reauthentication."""
    actor_id = _actor(db, token, "user:manage")
    _reauthenticate(db, actor_id, actor_password)
    target_id = _positive_id(user_id, "User ID")
    password_hash = hash_password(new_password)
    cursor = db.execute(
        "UPDATE users SET pw_hash = ?, failed = 0, locked_until = NULL WHERE id = ?",
        (password_hash, target_id),
    )
    if cursor.rowcount != 1:
        raise ValueError("User is unavailable")
    _record(db, actor_id, "user.password_reset", target_id)


@require("audit:read")
def audit_rows(db, actor_id) -> list[dict]:
    """Read audit records for an authorized auditor or administrator."""
    rows = [dict(row) for row in db.execute("SELECT * FROM audit_log ORDER BY id DESC")]
    _record(db, actor_id, "audit.read", "collection")
    return rows


@require("audit:verify")
def verify_audit_chain(db, actor_id) -> tuple[bool, int | None]:
    """Verify audit links and checkpoint; do not extend a chain already damaged."""
    result = verify_chain(db)
    if result[0]:
        _record(db, actor_id, "audit.verify", "chain")
    return result
