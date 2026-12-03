"""Fictional demo dataset for ISALIN (Section 11.1 & Section 15.3).

Contains fictional roles, permissions, users, translations, glossaries, and
review requests. Wire `seed_all(db, hash_fn, encrypt_fn)` to your own `app/`
database, hashing, and encryption functions.

Rules:
- Fictional data only (no real names, emails, or personal numbers).
- Initial admin password comes from `ADMIN_PASSWORD` env var or interactive
  prompt—never hardcode a default admin password in the repository.
"""
import getpass
import os

ROLES = ["admin", "translator", "reviewer", "auditor"]

# 14 permissions across 4 resource/admin domains (exceeds minimum 12)
PERMISSIONS = [
    "user:manage",
    "role:assign",
    "translation:create",
    "translation:read",
    "translation:update",
    "translation:update_any",
    "translation:delete",
    "glossary:create",
    "glossary:read",
    "glossary:update",
    "glossary:delete",
    "review:create",
    "review:approve",
    "audit:read",
]

ROLE_PERMISSIONS = {
    "admin": [
        "user:manage",
        "role:assign",
        "translation:read",
        "glossary:read",
        "audit:read",
    ],
    "translator": [
        "translation:create",
        "translation:read",
        "translation:update",
        "translation:delete",
        "glossary:read",
        "review:create",
    ],
    "reviewer": [
        "translation:read",
        "glossary:create",
        "glossary:read",
        "glossary:update",
        "glossary:delete",
        "review:approve",
    ],
    "auditor": [
        "audit:read",
        "translation:read",
        "glossary:read",
    ],
}

# Fictional demo accounts (passwords supplied via env or prompt when seeding)
FICTIONAL_USERS = [
    {"username": "magsaysay_t1", "role": "translator", "contact": "0917-000-0101"},
    {"username": "delacruz_t2", "role": "translator", "contact": "0917-000-0102"},
    {"username": "santos_rev", "role": "reviewer", "contact": "0917-000-0103"},
    {"username": "reyes_aud", "role": "auditor", "contact": "0917-000-0104"},
]

FICTIONAL_GLOSSARY = [
    ("a", "ᜀ", "standalone vowel a"),
    ("ka", "ᜃ", "consonant k with inherent a"),
    ("ga", "ᜄ", "consonant g with inherent a"),
    ("nga", "ᜅ", "consonant ng with inherent a"),
    ("ba", "ᜊ", "consonant b with inherent a"),
    ("ma", "ᜋ", "consonant m with inherent a"),
]

FICTIONAL_TRANSLATIONS = [
    {
        "owner": "magsaysay_t1",
        "source_text": "magandang umaga",
        "result_text": "ᜋᜄᜈ᜔ᜇᜅ᜔ ᜂᜋᜄ",
        "final_consonant": "virama",
    },
    {
        "owner": "delacruz_t2",
        "source_text": "mabuhay",
        "result_text": "ᜋᜊᜓᜑᜌ᜔",
        "final_consonant": "virama",
    },
]

FICTIONAL_REVIEWS = [
    {
        "translation_index": 0,
        "requested_by": "magsaysay_t1",
        "status": "pending",
        "notes": "Please verify kudlit placement on umaga.",
    },
]


def get_initial_admin_credentials() -> tuple[str, str]:
    """Read initial admin credentials from env or prompt (never hardcoded)."""
    username = os.getenv("ADMIN_USERNAME", "admin_isalin")
    password = os.getenv("ADMIN_PASSWORD") or getpass.getpass(
        f"Enter initial password for {username} (12+ chars): "
    )
    return username, password
