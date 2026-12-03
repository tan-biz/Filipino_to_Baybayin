# Threat Model and Risk Register

## 1. Assets

Account credentials and active status; translation text and results; review decisions and private review notes; role assignments; JWT, Fernet, and audit keys; SQLite database; signed audit-head sidecar; backups; and application availability.

## 2. Data Flow Diagram and Trust Boundaries

```mermaid
flowchart LR
  U[User device] -->|username, password, text| F[Flet interface]
  F -->|token, untrusted IDs and fields| S[Service functions]
  S -->|identity check| A[Authentication]
  S -->|permission and ownership check| R[RBAC]
  S -->|parameterized query| D[(SQLite database)]
  S -->|event| L[Audit service]
  L --> D
  L --> H[Signed audit-head sidecar]
  K[Environment secrets] -.-> A
  K -.-> L
  K -.-> C[Fernet]
  O[Operator] -->|backup and restore| D
```

**TB1:** user device to Flet process. The user controls all input and may alter requests. **TB2:** Flet to service functions. The client may forge identifiers or invoke hidden functions directly. **TB3:** application process to SQLite and environment keys. A host user with file access may inspect or alter the database. **TB4:** database to sidecar and backup storage. A backup can disclose data or be replaced. The prototype is a local-file app and has no network tenant isolation.

## 3. STRIDE Analysis by Boundary

| Boundary | Spoofing | Tampering | Repudiation | Information disclosure | Denial of service | Elevation of privilege |
|---|---|---|---|---|---|---|
| TB1 device to Flet | stolen credentials or token | altered form values | deny an action | shoulder surfing | oversized OCR upload | spoofed role in local UI |
| TB2 Flet to services | forged/expired JWT | changed record ID or status | claim an action was not taken | request another user's data | repeated costly calls | direct call to admin service |
| TB3 app to DB/keys | compromised local process | SQL alteration or direct DB edit | delete/change audit entries | read DB or secrets | fill disk or lock accounts | alter role mappings directly |
| TB4 DB to sidecar/backups | impersonate backup operator | replace database or checkpoint | missing backup/restore trail | expose copied data | exhaust backup storage | restore modified roles or records |

## 4. Risk Register

Scores are qualitative: likelihood and impact each range from 1 (low) to 5 (high); score is their product. Treatment names indicate the current approach. Residual scores are estimates for this classroom prototype.

| ID | Risk | Inherent L×I | Treatment and implemented control | Evidence / test | Residual L×I |
|---|---|---:|---|---|---:|
| R01 | Password guessing | 4×4=16 | Mitigate with bcrypt, generic response, account lockout, and login event | `test_PT02_brute_force_is_locked_and_attempts_are_logged` | 2×3=6 |
| R02 | Weak or overlong passwords | 4×4=16 | Mitigate with 12-character minimum, blocklist, and bcrypt byte maximum | `test_password_enforces_bcrypt_byte_limit_and_common_blocklist` | 2×3=6 |
| R03 | Token tampering or replay | 3×5=15 | Mitigate with fixed HS256, expiry, revocation, and active-account lookup | `test_expired_tampered_and_unsigned_tokens_rejected`; `test_logout_revokes_token` | 1×5=5 |
| R04 | Horizontal access to another user's translation | 4×4=16 | Mitigate with owner checks on read, update, and delete | `test_PT03_idor_denial_is_recorded` | 1×4=4 |
| R05 | Vertical access to administrator or reviewer action | 3×5=15 | Mitigate with service-layer permission checks | `test_PT04_vertical_escalation_is_denied_and_logged` | 1×5=5 |
| R06 | Unauthenticated direct service call | 3×4=12 | Mitigate by resolving every protected token at the service boundary | `test_PT05_unauthenticated_service_call_is_denied` | 1×4=4 |
| R07 | Self-approval of submitted work | 3×4=12 | Mitigate by requiring requester and reviewer to differ | `test_requester_cannot_approve_own_and_reviewer_can_approve` | 1×4=4 |
| R08 | Plaintext disclosure of private review notes | 3×5=15 | Mitigate by Fernet encryption and environment key | `test_PT08_encrypted_review_notes_are_unreadable_at_rest` | 2×4=8 |
| R09 | Audit entry edit or tail deletion | 3×5=15 | Mitigate with HMAC chain and signed external head checkpoint | `test_PT09_editing_or_deleting_an_audit_row_is_detected`; `test_PT09_deleting_the_last_audit_row_is_detected` | 2×4=8 |
| R10 | Unauthorized role grant or stale role use | 3×5=15 | Mitigate with admin-only role service, reauthentication, self-change guard, live DB permission lookup | `test_admin_lifecycle_reauthentication_role_and_password_reset`; `test_PT07_role_removal_takes_effect_on_the_next_request` | 2×4=8 |
| R11 | Removal of the last active administrator | 2×5=10 | Mitigate with last-admin guard and protected self-deactivation | `test_last_admin_and_self_demotion_protected` | 1×5=5 |
| R12 | SQL injection through input | 3×5=15 | Mitigate with parameterized queries and bounded text validation | `test_PT01_parameterized_login_rejects_sql_injection` | 1×5=5 |
| R13 | Malformed or oversized input | 3×3=9 | Mitigate with type, length, status, and identifier validation | `test_PT10_invalid_and_oversized_inputs_are_rejected` | 1×3=3 |
| R14 | Corrupt restore or data loss | 2×5=10 | Mitigate with SQLite backup API, copied audit checkpoint, row and digest comparison | `test_sqlite_backup_restore_preserves_rows_and_audit_chain` | 1×5=5 |
| R15 | Database or backup file stolen from the host | 3×5=15 | Mitigate operationally with OS file permissions and encrypted backup storage; whole SQLite file encryption is not implemented | PT08 inspection and operator backup procedure | 3×4=12 |

Residual risks remain: a local database administrator can bypass service checks; a person with access to both the database and sidecar can replace both; account lockout can be abused to interrupt a known user's access; and the prototype has no MFA, centralized alerting, or distributed rate limiter.
