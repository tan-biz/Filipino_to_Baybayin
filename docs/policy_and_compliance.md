# IT Security Policy and Privacy Compliance

This policy describes how the ISALIN classroom prototype protects its fictional learning records. It applies to the student operator and anyone using the demo. The database is local SQLite, so protecting the computer and backup files is part of the control plan. This document is a project mapping, not a claim that the prototype is legally compliant or ready for real student data.

## 1. Access Control Policy

Use an individual account; do not share accounts. Administrators create and manage users, assign one role at a time (`user`, `contributor`, `editor`, or `admin`), view analytics and the audit trail, and re-enter their current password for role changes, account status changes, and password resets. The application refuses administrator self-demotion and self-deactivation, and refuses removal of the final active administrator. Editors and administrators may process other users' review requests but cannot approve their own. Contributors may submit translations for review, and both users and contributors may view, favorite, and edit only translations they own.

All protected actions must pass through a service function. The service checks the token subject, current active-account state, current database permission, and any ownership or separation-of-duties rule. A hidden button is only a user-interface convenience. If a permission, key, or audit write cannot be checked, the action must fail closed. Administrators should review account roles at each milestone and remove access when it is no longer needed.

## 2. Password and Authentication Policy

Use a unique password with at least 12 characters. The application blocks a small list of common passwords and rejects passwords longer than bcrypt's 72-byte input limit. Passwords are stored as salted bcrypt hashes; they are not encrypted for later recovery. Five failed attempts lock the account for 15 minutes. Login responses do not distinguish an unknown username, a wrong password, an inactive account, or a locked account. The application performs a dummy bcrypt check for an unknown username to reduce timing differences.

Sessions use an HS256 token that expires after 20 minutes. Logout revokes the token ID. Every protected call checks whether the account remains active and reads permissions from the database, so a role removal or deactivation takes effect on the next request. Administrator changes require the administrator's current password again. The prototype does not provide MFA or distributed IP-based rate limiting; do not treat it as a production sign-in service.

## 3. Data Classification and Handling

The public character guide may be displayed to all visitors. Usernames, role assignments, translation text, results, and review workflow are confidential within the demo. Password hashes, token IDs, and cryptographic keys are restricted. Review notes are Fernet-encrypted in `review_requests.notes_enc`. `users.contact_enc` is reserved for future encrypted contact data and is not collected by the current interface. Never add real student names, contact details, grades, or other personal data to demo records.

Keep `.env`, the SQLite database, the audit-head sidecar, and backups out of Git and out of the submission zip. Set restrictive file-system permissions on these files. Store backups in an access-controlled location, preferably encrypted by the host or backup tool, and keep the encryption key separately. Do not place credentials, tokens, full translation text, or personal data in audit targets, screenshots, or error messages. Retain demo data only as long as the class exercise needs it; delete it when the instructor or data owner directs.

## 4. Logging and Monitoring Policy

The application records login success and failure, authorization denials, account changes, role changes, review decisions, glossary changes, translation changes, and protected reads. Each event contains an actor identifier where available, action, target identifier, timestamp, and outcome. The target should identify a resource or account by an internal ID, not include the resource contents. Passwords, raw tokens, encryption keys, contact data, and translation text must never be logged.

Audit entries use an HMAC-SHA256 chain. A signed head checkpoint is stored beside the database so that deleting the final row is detectable when the sidecar is intact. Run `python -m app.db verify-audit` after a restore or suspected modification. A database administrator who can replace both the database and its sidecar is outside the protection this local prototype can provide. There is no remote collector or alerting service; the operator should inspect denied attempts and account changes during each milestone.

## 5. Incident Response

1. Stop using the affected account or host and notify the instructor or project lead promptly. Record the time and what was observed.
2. Preserve a protected copy of the database, sidecar, and relevant output before making changes. Do not post credentials, keys, or another team's data in chat or Git.
3. Determine which accounts and records may be affected. Deactivate affected accounts, revoke sessions, and rotate secrets through the operator's environment configuration.
4. Restore only from a known backup after checking row counts, the logical data digest, and the audit chain. Document what was restored and when.
5. The organization or data controller decides whether the event is a personal data breach and what notifications are required. Students should not send an external notice on their own.
6. Record the fix and retest. Keep the incident notes access-controlled and remove unnecessary copies when the review is complete.

## 6. RA 10173 Mapping

The Data Privacy Act requires personal-information processing to follow transparency, legitimate purpose, and proportionality, and requires reasonable and appropriate organizational, physical, and technical security measures. The NPC breach rules also set notification duties when their criteria are met. The assignment's references are [Republic Act No. 10173](https://officialgazette.gov.ph/2012/08/15/republic-act-no-10173/), [NPC guidance on breach reporting](https://privacy.gov.ph/exercising-breach-reporting-procedures/), and [NPC Circular No. 16-03](https://privacy.gov.ph/wp-content/uploads/2022/01/sgd-npc-circular-16-03-personal-data-breach-management.pdf).

| Principle or measure | Project application | Limit |
|---|---|---|
| Transparency | The README describes what the demo stores and why: account access, translation history, review, and glossary functions. | A real deployment needs a complete privacy notice and accountable contact. |
| Legitimate purpose | The demo uses data only for Filipino-to-Baybayin learning and security testing. | Do not reuse records for another purpose without an approved basis. |
| Proportionality | The account model collects a username and password hash; demo content is fictional. | The current prototype has no retention automation or privacy-rights screen. |
| Data quality and retention | Account owners can request correction or removal through the project administrator; translation ownership identifies the responsible user. | A documented request and deletion workflow remains an operational responsibility. |
| Security measures | bcrypt, role checks, ownership checks, reauthentication for admin changes, Fernet-encrypted review notes, parameterized SQL, audit HMAC, host permissions, and backup/restore procedures. | SQLite file protection depends on the host; the whole DB is not encrypted by the application. |
| Accountability | The project records security events and keeps a development and test record. | Assign a real data controller/contact before any real data is processed. |

This table is an educational mapping and does not establish that ISALIN is subject to, or complies with, every legal requirement in a real deployment. Consult the instructor and appropriate privacy personnel before processing real people’s information.

## 7. Breach Notification Procedure

Escalate any suspected breach to the project lead or instructor as soon as it is noticed. The responsible controller assesses the facts and the notification criteria. NPC Circular 16-03 describes a 72-hour notification period for qualifying breaches, with required contents and procedures; the exact duty depends on the incident and current rules. The controller documents the assessment, submits required notice through the current NPC process when triggered, and communicates with affected data subjects as required. A later complete report may be required under NPC procedures. The student prototype cannot file, certify, or decide a regulatory notification.
