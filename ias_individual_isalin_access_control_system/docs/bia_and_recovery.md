# Business Impact Analysis and Recovery

## 1. Critical Functions
1. Authentication and role enforcement: required before protected use.
2. Translation history and review workflow: user-facing learning records.
3. Audit verification and recovery: supports accountability and restart after damage.

## 2. MTD, RTO, RPO
| Function | MTD | Target RTO | Target RPO |
|---|---:|---:|---:|
| Login and authorization | 1 school day | 4 hours | 24 hours |
| Translation/review records | 2 school days | 8 hours | 24 hours |
| Audit history | 1 school day | 8 hours | 24 hours |

Targets are classroom planning assumptions, not measured service guarantees. A local single-file app has no high availability.

## 3. Backup Method and Schedule
Use `app.db.backup_db` (SQLite online backup API) to a separate restricted destination at least daily and before schema changes. Keep one recent offline or access-controlled copy; do not commit DBs or backups. Record date, operator, source and destination, row counts, and `verify_chain` result. Protect backups as confidential; encrypt the storage volume or archive and store keys separately.

## 4. Restore Procedure and Evidence
Stop writers, copy the selected backup to a new target with `restore_db`, run schema checks, compare counts for users, translations, glossaries, review_requests, and audit_log, then verify the audit chain. Preserve the original DB until checks pass. Record actual duration and recovered timestamp range.

Evidence from 2026-11-30: the automated regression test `tests/test_authz_matrix.py::test_sqlite_backup_restore_preserves_rows_and_audit_chain` passed. A separate temporary-file restore drill also passed; both source and restored logical snapshots produced the same SHA-256 digest, and the restored audit chain verified. This is synthetic local evidence, not a production restore or guarantee of recovery time.

| Run date | Backup hash | Source / restored rows | Audit chain | Duration / result |
|---|---|---|---|---|
| 2026-11-30 restore drill | Source and restored logical SHA-256: `73d1282a146a6611c100793246e69d213e37ad243ece0a9f9af1d749c4146e32` | users 1/1; translations 0/0; glossaries 0/0; reviews 0/0; audit_log 1/1 | Valid `(True, None)` | Passed; 0.0425 seconds |
| 2026-11-30 pytest restore test | Source and restored logical hashes equal (asserted) | users 4/4; translations 0/0; glossaries 0/0; reviews 0/0; audit_log 1/1 | Valid `(True, None)` | Passed |

