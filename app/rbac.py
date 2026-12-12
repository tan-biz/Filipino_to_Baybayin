"""Central, deny-by-default role and permission checks."""

from functools import wraps


class PermissionDenied(Exception):
    """Raised when a protected operation is not allowed."""


ROLE_PERMISSIONS = {
    "user": [
        "translation:create", "translation:read", "translation:update", "translation:delete",
        "glossary:read",
    ],
    "contributor": [
        "translation:create", "translation:read", "translation:update", "translation:delete",
        "review:create", "glossary:read",
    ],
    "editor": [
        "translation:read", "review:read", "review:approve", "review:delete",
        "glossary:create", "glossary:read", "glossary:update", "glossary:delete",
    ],
    "auditor": ["audit:read", "audit:verify"],
    "admin": [
        "user:read", "user:manage",
        "translation:create", "translation:read", "translation:update", "translation:delete",
        "review:create", "review:read", "review:approve", "review:delete",
        "glossary:create", "glossary:read", "glossary:update", "glossary:delete",
        "audit:read", "audit:verify",
    ],
}


def seed_rbac(db) -> None:
    """Ensure the role and permission catalog exists in this database."""
    db.execute("BEGIN IMMEDIATE")
    try:
        for role in ROLE_PERMISSIONS:
            db.execute("INSERT OR IGNORE INTO roles(name) VALUES(?)", (role,))
        names = sorted({name for values in ROLE_PERMISSIONS.values() for name in values})
        for name in names:
            db.execute("INSERT OR IGNORE INTO permissions(name) VALUES(?)", (name,))
        for role, permission_names in ROLE_PERMISSIONS.items():
            role_id = db.execute("SELECT id FROM roles WHERE name = ?", (role,)).fetchone()["id"]
            for name in permission_names:
                permission_id = db.execute(
                    "SELECT id FROM permissions WHERE name = ?", (name,)
                ).fetchone()["id"]
                db.execute(
                    "INSERT OR IGNORE INTO role_permissions(role_id, permission_id) VALUES(?, ?)",
                    (role_id, permission_id),
                )
        db.commit()
    except Exception:
        db.rollback()
        raise


def has_permission(db, user_id, permission):
    """Return true only when the active user holds the named permission."""
    return bool(db.execute('''SELECT 1 FROM users u JOIN user_roles ur ON ur.user_id=u.id JOIN role_permissions rp ON rp.role_id=ur.role_id JOIN permissions p ON p.id=rp.permission_id WHERE u.id=? AND u.active=1 AND p.name=?''', (user_id, permission)).fetchone())

def require(permission):
    """Guard a service function with token validation and a permission lookup."""
    def decorate(fn):
        @wraps(fn)
        def wrapped(db, token, *args, **kwargs):
            from app.auth import user_from_token
            user_id = user_from_token(token, db)
            if not user_id or not has_permission(db, user_id, permission):
                from app.audit import log_event
                log_event(db, user_id, "authz.denied", permission, "DENIED")
                raise PermissionDenied("Permission denied")
            return fn(db, user_id, *args, **kwargs)
        return wrapped
    return decorate

def ensure_not_last_admin(db, user_id):
    """Reject removal or deactivation of the final active administrator."""
    row = db.execute('SELECT COUNT(*) n FROM users u JOIN user_roles ur ON ur.user_id=u.id JOIN roles r ON r.id=ur.role_id WHERE u.active=1 AND r.name="admin" AND u.id<>?', (user_id,)).fetchone()
    if row['n'] < 1: raise PermissionDenied('Cannot remove the last active admin')

