> Provenance: These eight entries were drafted by Codex from work performed in the shared workspace on 2026-11-30. Review each entry and add your own verified learning and contribution notes before submitting; do not claim these entries as personal work you did not perform.

# Development Log

The entries below record the implementation and verification work performed on 2026-11-30. The M1–M4 labels organize the project work; replace these retrospective labels with the actual milestone dates if your class log uses earlier dates. This is an individual submission with instructor consent. Replace “Codex-assisted session” with the name used in the submission.

## 2026-11-30, M1 Entry 1 — Codex-assisted session

- **Built or decided:** Kept the Filipino-to-Baybayin learning scenario and selected SQLite for the local prototype.
- **Problem:** The supplied security modules and schema were placeholders, so the screens had no local account or role model.
- **Found and fixed:** Mapped the UI data to users, roles, permissions, translations, glossary entries, and review requests in the schema.
- **Security decision:** Keep role permissions in database tables and apply ownership checks in service functions.
- **Learned / next:** A screen can hide actions but cannot enforce access. Next, implement login and sessions.

## 2026-11-30, M1 Entry 2 — Codex-assisted session

- **Built or decided:** Defined admin, translator, reviewer, and auditor roles with resource-action permissions.
- **Problem:** A role name alone could not describe ownership or independent review.
- **Found and fixed:** Added owner IDs to translations and requester/reviewer IDs to review requests.
- **Security decision:** A requester cannot approve their own work; an auditor receives read-only audit permissions.
- **Learned / next:** Ownership and role permission checks solve different cases. Next, add the credential and token lifecycle.

## 2026-11-30, M2 Entry 1 — Codex-assisted session

- **Built or decided:** Added bcrypt password hashes, generic login failures, per-account lockout, and JWT sessions.
- **Problem:** Password lengths measured in characters do not enforce bcrypt's byte limit for non-ASCII input.
- **Found and fixed:** Added both a 12-character minimum and a 72-byte UTF-8 maximum, plus a common-password blocklist.
- **Security decision:** Tokens contain identity and expiry but not role permissions; the database remains the source of access rights.
- **Learned / next:** A stale token must be checked against current account state. Next, test inactive users and token attacks.

## 2026-11-30, M2 Entry 2 — Codex-assisted session

- **Built or decided:** Added logout revocation and current-password re-entry for administrator account changes.
- **Problem:** Changing a role through a dropdown without reauthentication would let an unattended session alter access.
- **Found and fixed:** Routed role, activation, and password-reset actions through permission-checked service functions.
- **Security decision:** Administrators cannot change or deactivate their own account, and the final active admin is protected.
- **Learned / next:** Account lifecycle tests need both the old token and the changed database state. Next, complete CRUD operations.

## 2026-11-30, M3 Entry 1 — Codex-assisted session

- **Built or decided:** Added translation, glossary, and review services with create, read, update, and delete paths.
- **Problem:** Reviewers could otherwise approve their own requests or act on records by changing an ID.
- **Found and fixed:** Added owner checks, a pending-state check, requester/reviewer separation, and denial events.
- **Security decision:** Apply checks in the service even when the UI also hides irrelevant controls.
- **Learned / next:** Direct service calls make authorization easier to test. Next, inspect data at rest and audit integrity.

## 2026-11-30, M3 Entry 2 — Codex-assisted session

- **Built or decided:** Added Fernet-encrypted review notes and an HMAC event chain with a signed sidecar head.
- **Problem:** A database-only chain cannot detect deletion of its final row because no later row points to it.
- **Found and fixed:** Added the sidecar head checkpoint and tests for editing an entry and deleting the tail.
- **Security decision:** Keep keys outside the database and avoid logging tokens, passwords, or record contents.
- **Learned / next:** The sidecar must accompany backups. Next, exercise backup/restore and run security scans.

## 2026-11-30, M4 Entry 1 — Codex-assisted session

- **Built or decided:** Replaced Supabase calls in the Flet state adapter with local authentication and service operations.
- **Problem:** A stale UI constructor still referenced the removed Supabase client after the adapter changed.
- **Found and fixed:** Searched for remaining Supabase references, removed the stale initialization, and compiled the Flet module.
- **Security decision:** UI state is not authority; protected reads and writes resolve the token through the service layer.
- **Learned / next:** All screens need server-side checks even when the UI presents role-specific navigation. Next, validate PT01–PT10.

## 2026-11-30, M4 Entry 2 — Codex-assisted session

- **Built or decided:** Added isolated tests for the ten attack categories and a SQLite backup/restore comparison.
- **Problem:** The first restore drill exposed open SQLite handles on Windows; the initial Bandit scan did not complete.
- **Found and fixed:** Changed backup/restore helpers to close both SQLite connections explicitly; recorded Bandit as pending instead of claiming a pass.
- **Security decision:** Keep exact scan and peer-test status visible; a successful unit test is not evidence of a peer exchange.
- **Learned / next:** The latest test suite passed 107 tests and pip-audit found no known vulnerabilities. Next, finish the external peer exchange, Bandit run, and recorded demo.
