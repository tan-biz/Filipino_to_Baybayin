# Security Design

## 1. Scenario and Organization

ISALIN is a small learning application for practicing Filipino-to-Baybayin translation. The fictional organization is a school learning group. All demo accounts, translations, and review notes are fictional.

**One-sentence test:** The system lets administrators manage accounts, content, and the audit trail, editors approve/reject submitted translations and maintain learning content, contributors submit work for review, and users save their own translations and quiz scores while stopping IDOR, self-approval, role abuse, and token tampering; protected actions are attributable to an account.

## 2. Track and Scope

Track B1: add the IAS access-control work to the existing Flet learning application. The IAS submission is a separate security deliverable even though it reuses the Flet application. SQLite is the chosen database. The app does not use Supabase Auth.

## 3. Security Requirements and Traceability

| ID | Security requirement | CIA goal | OWASP risk addressed | Code and evidence |
|---|---|---|---|---|
| S1 | Create, deactivate, reactivate accounts; assign roles; reset passwords; protect last admin | Integrity, availability | Broken Access Control | `app/services.py`; admin lifecycle test |
| S2 | bcrypt, password policy, generic failures, lockout, password re-entry for admin changes | Confidentiality | Identification and Authentication Failures | `app/auth.py`; lockout and password tests |
| S3 | Short HS256 token, logout revocation, live account/permission lookup | Confidentiality, integrity | Identification and Authentication Failures | `app/auth.py`; PT06 and PT07 tests |
| S4 | Data-driven roles and permissions, deny by default | Confidentiality, integrity | Broken Access Control | `data/schema.sql`, `app/rbac.py`; role-permission matrix |
| S5 | Three business resources with CRUD, ownership and separation of duties | Confidentiality, integrity | Broken Access Control | `app/services.py`; PT03, review separation, CRUD tests |
| S6 | Chained, keyed events for logins, denials, role and data changes | Integrity, accountability | Security Logging and Monitoring Failures | `app/audit.py`; PT09 tests |
| S7 | Fernet encryption for private review notes; keys outside source; safe display | Confidentiality | Cryptographic Failures | `app/crypto.py`, `review_requests.notes_enc`; PT08 test |
| S8 | Bounded text, positive IDs, bound SQL parameters, generic UI errors | Integrity, availability | Injection; Security Misconfiguration | `app/services.py`, `flet_app.py`; PT01 and PT10 |
| S9 | SQLite online backup, restore, and audit-head copy | Availability, integrity | Data loss / Security Misconfiguration | `app/db.py`; restore test and BIA evidence |

## 4. Data Classification

| Table and fields | Classification | Handling |
|---|---|---|
| `users.id`, `created_at` | Internal | Database-only identifiers and timestamps |
| `users.username`, `active`, `failed`, `locked_until` | Confidential / internal | Account data; show only to administrators; generic login errors |
| `users.pw_hash` | Restricted | bcrypt only; never displayed or logged |
| `users.contact_enc` | Confidential, encrypted field reserved for future use | No current UI collects this field; do not store plaintext here |
| `roles.id`, `roles.name`, `permissions.id`, `permissions.name` | Internal | Used by authorization checks |
| `user_roles`, `role_permissions` identifiers | Restricted internal | Role assignment data; admin-only changes |
| `translations.id`, `owner_id`, `created_at`, `final_consonant` | Internal | Used for ownership and workflow |
| `translations.source_text`, `result_text` | Confidential | Fictional demo text; only owner or authorized reviewer/admin reads it |
| `glossaries.id`, `latin`, `baybayin`, `description`, `created_by`, `created_at` | Public / internal attribution | Guide content is public; curator identity is internal |
| `review_requests.id`, `translation_id`, `requested_by`, `reviewed_by`, `status`, `created_at` | Confidential workflow metadata | Reviewer/admin permissions; separation of duties |
| `review_requests.notes_enc` | Confidential, Fernet-encrypted | Decrypted only for authorized review workflow; key is environment-only |
| `audit_log.id`, `stamp`, `actor_id`, `action`, `target`, `outcome` | Restricted internal | No passwords, tokens, contact data, or translation text in targets |
| `audit_log.prev_hash`, `entry_hash` | Restricted integrity metadata | HMAC-SHA256 chain |
| `revoked_tokens.jti`, `expires_at` | Restricted | Token identifiers only; never display or log token values |

The prototype has no real personal data. If real student information is ever considered, the data owner and instructor must first approve the collection and handling plan.

## 5. Architecture and Data Model

```mermaid
flowchart LR
  User[User] -->|credentials and text| UI[Flet client]
  UI -->|token and requested operation| S[Service layer]
  S -->|active subject| A[Authentication]
  S -->|permission and ownership| R[RBAC checks]
  S -->|bound SQL| DB[(SQLite)]
  S -->|event| L[HMAC audit service]
  L --> DB
  L --> H[Signed audit-head sidecar]
  K[Environment keys] -.-> A
  K -.-> L
  K -.-> C[Fernet field encryption]
```

Trust boundaries are the user's device to Flet, Flet to service functions, application process to SQLite and environment secrets, and the host database to its audit-head sidecar and backups. UI state is untrusted. Services resolve the token subject and look up current permissions from the database. The signed sidecar head allows detection of deletion of the last audit row, which a database-only hash chain cannot prove.

The core tables are `users`, `roles`, `permissions`, `user_roles`, `role_permissions`, `translations`, `glossaries`, `review_requests`, `audit_log`, and `revoked_tokens`. SQLite foreign keys are enabled on each application connection.

## 6. Permission Matrix and Least Privilege

| Permission | Admin | Editor | Contributor | User |
|---|---:|---:|---:|---:|
| `translation:create` | ✓ | — | ✓ | ✓ |
| `translation:read` | ✓ | ✓ | own | own |
| `translation:update` | ✓ (own) | — | own | own |
| `translation:delete` | ✓ (own) | — | own | own |
| `review:create` | ✓ | — | ✓ | — |
| `review:read` | ✓ | ✓ | — | — |
| `review:approve` | ✓ | ✓ | — | — |
| `review:delete` | ✓ | ✓ | — | — |
| `glossary:create` | ✓ | ✓ | — | — |
| `glossary:read` | ✓ | ✓ | ✓ | ✓ |
| `glossary:update` | ✓ | ✓ | — | — |
| `glossary:delete` | ✓ | ✓ | — | — |
| `user:read` | ✓ | — | — | — |
| `user:manage` | ✓ | — | — | — |
| `audit:read` | ✓ | — | — | — |
| `audit:verify` | ✓ | — | — | — |

The administrator receives full access across user management, analytics, audit read/verification, guide/content CRUD, review workflow, and own translations. Editors read submitted translations, make independent review decisions, and maintain glossary, Word of the Day, and quiz content. Contributors get CRUD and favorites on their own translation rows, create review requests, and read the public guide. Users get CRUD and favorites on their own translation rows, read the public guide, and save practice quiz scores. `own` permissions are narrowed further by `owner_id` checks.

## 7. Ownership and Separation of Duties

Users and contributors (and admins on their own rows) can update, favorite, or delete a translation only when its `owner_id` matches the token subject. A review requester cannot approve or reject their own request (even an administrator cannot self-approve). Review functions check the pending state and re-check the requester identity on the server. Client-supplied IDs and roles are never treated as proof of authority.

## 8. Access-Control Model

RBAC is the primary model, with ownership as an additional attribute check. This is a practical RBAC-plus-ownership design rather than a claim of formal MAC. The user/contributor owner-only view follows the confidentiality idea of limiting reads to authorized records (Bell-LaPadula-inspired). Independent review and separation of duties protect integrity in the spirit of Biba: a creator cannot promote their own work to approved status. Editors receive explicit access to submitted items because their assigned job requires it.

## 9. Authentication, Session, and Encryption

Passwords use bcrypt with a 12-character minimum, a common-password blocklist, and a maximum of 72 UTF-8 bytes. Five failed attempts lock that account for 15 minutes. Unknown, inactive, locked, and incorrect-password attempts use the same user-facing failure. A dummy bcrypt comparison reduces username timing differences.

Tokens are HS256, expire after 20 minutes, and contain a subject, issue/expiry times, and random token ID. Permissions are loaded from the database on each service call. Logout revokes the token ID; deactivation immediately prevents further use. `JWT_SECRET`, `AUDIT_KEY`, and `FERNET_KEY` are read from environment variables. Review notes are encrypted with Fernet before storage and decrypted only for authorized reviewers. SQLite itself is not encrypted as a whole; host file permissions and protected backup storage remain required.
