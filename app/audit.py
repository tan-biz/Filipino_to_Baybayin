"""HMAC-chained audit events with an external signed head checkpoint."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import tempfile
from pathlib import Path
from datetime import datetime, timezone


def _key() -> bytes:
    """Load the audit key and reject missing or example configuration."""
    value = os.getenv("AUDIT_KEY", "")
    if not value or value.startswith("replace-"):
        raise RuntimeError("AUDIT_KEY must be configured")
    return value.encode("utf-8")


def _digest(payload: str) -> str:
    """Calculate an HMAC-SHA256 digest for an audit payload."""
    return hmac.new(_key(), payload.encode("utf-8"), hashlib.sha256).hexdigest()


def _database_path(db) -> Path | None:
    """Return the main SQLite database path, or None for an in-memory DB."""
    row = db.execute("PRAGMA database_list").fetchone()
    path = row["file"] if hasattr(row, "keys") else row[2]
    return Path(path) if path else None


def _anchor_path(db) -> Path | None:
    """Locate the sidecar that checkpoints the last committed audit entry."""
    path = _database_path(db)
    return Path(str(path) + ".audit-head") if path else None


def _write_anchor(db, entry_id: int, entry_hash: str) -> None:
    """Atomically persist a signed head so tail deletion is detectable."""
    path = _anchor_path(db)
    if path is None:
        return
    body = f"{entry_id}|{entry_hash}"
    record = {"id": entry_id, "hash": entry_hash, "signature": _digest(body)}
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix="audit-head-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(record, stream, separators=(",", ":"))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def _read_anchor(db) -> tuple[int, str] | None:
    """Read and authenticate the external chain-head checkpoint."""
    path = _anchor_path(db)
    if path is None:
        return None
    if not path.exists():
        raise ValueError("Audit head checkpoint is missing")
    record = json.loads(path.read_text(encoding="utf-8"))
    entry_id = int(record["id"])
    entry_hash = str(record["hash"])
    expected = _digest(f"{entry_id}|{entry_hash}")
    if not hmac.compare_digest(str(record["signature"]), expected):
        raise ValueError("Audit head checkpoint signature is invalid")
    return entry_id, entry_hash


def log_event(db, actor_id: int | None, action: str, target: str = "", outcome: str = "OK") -> None:
    """Append and checkpoint an event; callers must omit secrets and personal data."""
    stamp = datetime.now(timezone.utc).isoformat()
    previous = db.execute("SELECT entry_hash FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
    prev_hash = previous["entry_hash"] if previous else "0" * 64
    safe_action = str(action)[:80]
    safe_target = str(target)[:200]
    safe_outcome = str(outcome)[:40]
    payload = f"{stamp}|{actor_id or ''}|{safe_action}|{safe_target}|{safe_outcome}|{prev_hash}"
    entry_hash = _digest(payload)
    cursor = db.execute(
        "INSERT INTO audit_log(stamp,actor_id,action,target,outcome,prev_hash,entry_hash) "
        "VALUES(?, ?, ?, ?, ?, ?, ?)",
        (stamp, actor_id, safe_action, safe_target, safe_outcome, prev_hash, entry_hash),
    )
    # Write the checkpoint before commit. Either failure then leaves verification closed.
    _write_anchor(db, cursor.lastrowid, entry_hash)
    db.commit()


def verify_chain(db) -> tuple[bool, int | None]:
    """Verify every link and the signed head, returning the first damaged ID."""
    previous_hash = "0" * 64
    last_id = 0
    last_hash = previous_hash
    for row in db.execute("SELECT * FROM audit_log ORDER BY id"):
        payload = (
            f"{row['stamp']}|{row['actor_id'] or ''}|{row['action']}|{row['target']}|"
            f"{row['outcome']}|{previous_hash}"
        )
        expected = _digest(payload)
        if row["prev_hash"] != previous_hash or not hmac.compare_digest(row["entry_hash"], expected):
            return False, row["id"]
        previous_hash = row["entry_hash"]
        last_id, last_hash = row["id"], row["entry_hash"]
    try:
        anchor = _read_anchor(db)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        return False, last_id or 1
    if anchor is None:
        return (True, None) if last_id == 0 else (False, last_id)
    if anchor != (last_id, last_hash):
        return False, anchor[0] if anchor[0] > last_id else (last_id or anchor[0])
    return True, None


def main() -> None:
    """Run `python -m app.audit verify [database]` to check the audit chain and head."""
    import argparse

    from app.db import get_connection

    parser = argparse.ArgumentParser(description="ISALIN audit trail check")
    commands = parser.add_subparsers(dest="command", required=True)
    verify_parser = commands.add_parser("verify", help="verify audit chain and head")
    verify_parser.add_argument("database", nargs="?", default=None)
    args = parser.parse_args()
    connection = get_connection(args.database)
    try:
        ok, bad_id = verify_chain(connection)
        print("Audit chain intact" if ok else f"Audit chain invalid at entry {bad_id}")
        raise SystemExit(0 if ok else 1)
    finally:
        connection.close()


if __name__ == "__main__":
    main()
