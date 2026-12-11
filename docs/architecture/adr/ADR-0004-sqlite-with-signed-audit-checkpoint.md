# ADR-0004: Use SQLite with an HMAC-chained audit log and a signed head checkpoint file

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
The app runs as one web service with one database file on a persistent disk. It must detect tampering with its audit trail (QAS-03) and be recoverable (QAS-04).

## Decision
- Store data in one SQLite file (foreign keys on, WAL mode, a 30-second busy timeout).
- Chain each audit entry to the previous one with HMAC-SHA256.
- Write the id and hash of the last entry to a signed sidecar file (`<database>.audit-head`), so that deleting the last rows is also detectable.
- Back up and restore with SQLite's backup API, and copy the sidecar file with the database.
- Verify with `python -m app.audit verify` (exit code 0 if intact, 1 if not).

## Alternatives considered
- **A hosted database** (for example PostgreSQL). Not needed for a one-server prototype, and it adds hosting and secrets to manage.
- **A hash chain without a checkpoint.** It cannot detect deletion of the final entries.

## Consequences
- Good: simple to run and to back up, and tampering with rows is detected.
- Limit: someone who can replace both the database and its checkpoint file is outside this protection. There is no remote collector. This limit is stated in the policy document. A single SQLite file on one disk also means the app runs as one server instance.
