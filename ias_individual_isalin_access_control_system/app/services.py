"""Token-authenticated, permission-checked ISALIN business operations."""

from __future__ import annotations

from app.auth import hash_password, user_from_token, verify_password
from app.audit import log_event, verify_chain
from app.crypto import decrypt_field, encrypt_field
from app.rbac import PermissionDenied, ensure_not_last_admin, has_permission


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


def create_translation(db, token, source_text, result_text, final_consonant="virama") -> int:
    """Create an owned translation after permission and input checks."""
    actor_id = _actor(db, token, "translation:create")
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


def list_translations(db, token) -> list[dict]:
    """Read permitted translations, limiting ordinary translators to their own."""
    actor_id = _actor(db, token, "translation:read")
    if has_permission(db, actor_id, "review:read") or has_permission(db, actor_id, "user:read"):
        rows = db.execute("SELECT * FROM translations ORDER BY created_at DESC").fetchall()
    else:
        rows = db.execute(
            "SELECT * FROM translations WHERE owner_id = ? ORDER BY created_at DESC",
            (actor_id,),
        ).fetchall()
    _record(db, actor_id, "translation.read", "collection")
    return [dict(row) for row in rows]


def update_translation(db, token, translation_id, source_text, result_text, final_consonant) -> None:
    """Update an owned translation, rejecting IDOR and malformed values."""
    actor_id = _actor(db, token, "translation:update")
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


def delete_translation(db, token, translation_id) -> None:
    """Delete an owned translation and append its audit event atomically."""
    actor_id = _actor(db, token, "translation:delete")
    item_id = _positive_id(translation_id, "Translation ID")
    row = db.execute("SELECT owner_id FROM translations WHERE id = ?", (item_id,)).fetchone()
    if not row or row["owner_id"] != actor_id:
        log_event(db, actor_id, "authz.denied", f"translation:{item_id}", "DENIED")
        raise PermissionDenied("Translation is unavailable")
    db.execute("DELETE FROM translations WHERE id = ?", (item_id,))
    _record(db, actor_id, "translation.delete", item_id)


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


def audit_rows(db, token) -> list[dict]:
    """Read audit records for an authorized auditor or administrator."""
    actor_id = _actor(db, token, "audit:read")
    rows = [dict(row) for row in db.execute("SELECT * FROM audit_log ORDER BY id DESC")]
    _record(db, actor_id, "audit.read", "collection")
    return rows


def verify_audit_chain(db, token) -> tuple[bool, int | None]:
    """Verify audit links and checkpoint; do not extend a chain already damaged."""
    actor_id = _actor(db, token, "audit:verify")
    result = verify_chain(db)
    if result[0]:
        _record(db, actor_id, "audit.verify", "chain")
    return result
