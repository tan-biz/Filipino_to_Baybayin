"""SQLite connection, schema initialization, backup, restore, and CLI helpers."""

import argparse
import os
import shutil
import sqlite3
from pathlib import Path

def get_database_path(path: str | os.PathLike[str] | None = None) -> Path:
    """Resolve relative database paths from this project, not the process cwd."""
    target = Path(path or os.getenv('DB_PATH', 'data/isalin.db'))
    if not target.is_absolute():
        target = Path(__file__).resolve().parent.parent / target
    return target.resolve()

def get_connection(path: str | os.PathLike[str] | None = None) -> sqlite3.Connection:
    """Open SQLite with row objects, foreign keys, WAL, and a bounded wait."""
    target = get_database_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(target, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA busy_timeout=30000')
    db.execute('PRAGMA foreign_keys=ON')
    mode = db.execute('PRAGMA journal_mode').fetchone()[0]
    if str(mode).lower() != 'wal':
        db.execute('PRAGMA journal_mode=WAL')
    return db

def init_db(db):
    """Create the project's schema in an open SQLite connection."""
    schema = Path(__file__).resolve().parent.parent / 'data' / 'schema.sql'
    db.executescript(schema.read_text(encoding='utf-8'))
    columns = {row["name"] for row in db.execute("PRAGMA table_info(translations)").fetchall()}
    if "favorite" not in columns:
        db.execute(
            "ALTER TABLE translations ADD COLUMN favorite INTEGER NOT NULL DEFAULT 0 CHECK(favorite IN(0,1))"
        )
    db.commit()

def backup_db(src_path, dest_path):
    """Back up a live SQLite file and its signed audit-head checkpoint."""
    Path(dest_path).parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(src_path)
    dst = sqlite3.connect(dest_path)
    try:
        src.backup(dst)
        dst.commit()
    finally:
        dst.close()
        src.close()
    source_anchor = Path(str(src_path) + ".audit-head")
    dest_anchor = Path(str(dest_path) + ".audit-head")
    if source_anchor.exists():
        shutil.copy2(source_anchor, dest_anchor)
    elif dest_anchor.exists():
        dest_anchor.unlink()

def restore_db(backup_path, target_path):
    """Restore into the requested target and copy its audit-head checkpoint."""
    src = sqlite3.connect(backup_path)
    dst = sqlite3.connect(target_path)
    try:
        src.backup(dst)
        dst.commit()
    finally:
        dst.close()
        src.close()
    source_anchor = Path(str(backup_path) + ".audit-head")
    target_anchor = Path(str(target_path) + ".audit-head")
    if source_anchor.exists():
        shutil.copy2(source_anchor, target_anchor)
    elif target_anchor.exists():
        target_anchor.unlink()


def main() -> None:
    """Run the documented database backup, restore, or audit-check command."""
    parser = argparse.ArgumentParser(description="ISALIN SQLite maintenance")
    commands = parser.add_subparsers(dest="command", required=True)
    backup_parser = commands.add_parser("backup", help="create a database backup")
    backup_parser.add_argument("destination")
    restore_parser = commands.add_parser("restore", help="restore a backup to a target")
    restore_parser.add_argument("backup")
    restore_parser.add_argument("target")
    verify_parser = commands.add_parser("verify-audit", help="verify audit chain and head")
    verify_parser.add_argument("database", nargs="?", default=None)
    args = parser.parse_args()
    if args.command == "backup":
        backup_db(get_database_path(), args.destination)
        return
    if args.command == "restore":
        restore_db(args.backup, args.target)
        return
    from app.audit import verify_chain

    connection = get_connection(args.database)
    try:
        ok, bad_id = verify_chain(connection)
        print("Audit chain intact" if ok else f"Audit chain invalid at entry {bad_id}")
        raise SystemExit(0 if ok else 1)
    finally:
        connection.close()


if __name__ == "__main__":
    main()

