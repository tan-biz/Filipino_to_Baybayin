# ISALIN Quality Attribute Scenarios

These scenarios state the qualities the architecture must deliver. Each has a measurable response, the tactics used, the components that carry the tactic, and the evidence in the repository. The decision matrix (Section 2.1) weights its criteria from the priorities in the last table.

## QAS-1: Security, authorization (deny by default)

| Part | Content |
|---|---|
| Source | A signed-in user with the `user` role, or a caller with no token |
| Stimulus | Calls a protected service operation that needs a permission the caller lacks (for example `user:manage`, `audit:read`, or editing another person's translation) |
| Environment | Normal operation, any screen or direct service call |
| Artifact | `services._actor`, `rbac.has_permission`, `ROLE_PERMISSIONS` |
| Response | The operation is refused with `PermissionDenied` before any data changes, and an `authz.denied` audit event is written |
| Response measure | 100% of attempted vertical-escalation, horizontal-access (IDOR), and unauthenticated calls in the test suite are denied; 0 rows changed by a denied call; 1 audit entry per denial |
| Tactics | Authorize actors; limit access; deny by default; detect attacks (audit denials) |
| Evidence | `tests/test_authz_matrix.py`: `test_PT04_vertical_escalation_is_denied_and_logged`, `test_PT03_idor_denial_is_recorded`, `test_PT05_unauthenticated_service_call_is_denied`, `test_horizontal_access_denied_and_own_rows_only` |

## QAS-2: Security, brute-force resistance

| Part | Content |
|---|---|
| Source | An attacker guessing passwords |
| Stimulus | Repeated failed sign-in attempts against one account |
| Environment | Normal operation, public sign-in screen |
| Artifact | `auth.login` (called through `services.login_account`), `MAX_FAILED_ATTEMPTS`, `LOCKOUT_SECONDS` |
| Response | After the 5th failure the account locks for 15 minutes, a correct password during the lockout is still refused, the message stays generic, and every attempt is audited |
| Response measure | Lockout triggers at attempt 5 (limit of 5, window of 15 minutes); sign-in failure messages are identical for unknown user, wrong password, and locked account; passwords hashed with bcrypt cost 12; tokens expire in 20 minutes |
| Tactics | Limit exposure; resist attacks (slow hash, dummy hash against timing leaks, generic errors); detect attacks (audit) |
| Evidence | `test_PT02_brute_force_is_locked_and_attempts_are_logged`, `test_password_hash_and_generic_lockout`, `test_expired_tampered_and_unsigned_tokens_rejected`, `test_logout_revokes_token` |

## QAS-3: Integrity, tamper-evident audit trail

| Part | Content |
|---|---|
| Source | A database administrator or attacker with file access |
| Stimulus | Edits an audit row, deletes a row in the middle, or deletes the last row |
| Environment | After an incident, or after a restore |
| Artifact | `audit.log_event`, `audit.verify_chain`, the signed `.audit-head` checkpoint file |
| Response | `python -m app.audit verify` reports the first damaged entry and exits with code 1 |
| Response measure | 100% of the edit, middle-deletion, and last-row-deletion cases in the tests are detected; an intact chain exits with code 0 |
| Tactics | Maintain an audit trail; detect tampering (HMAC-SHA256 chain plus signed head checkpoint) |
| Limit | Someone who can replace both the database and its checkpoint file is outside this protection (stated in the policy document) |
| Evidence | `test_PT09_editing_or_deleting_an_audit_row_is_detected`, `test_PT09_deleting_the_last_audit_row_is_detected` |

## QAS-4: Recoverability, backup and restore

| Part | Content |
|---|---|
| Source | The operator |
| Stimulus | Needs to recover the database after data loss or corruption |
| Environment | The app is stopped or idle; a backup file exists |
| Artifact | `db.backup_db`, `db.restore_db`, the `.audit-head` file |
| Response | The backup and restore copy all rows and the audit checkpoint, and the restored audit chain still verifies |
| Response measure | 100% of rows restored; `python -m app.audit verify` exits with code 0 on the restored database |
| Tactics | Recover from faults (backup and restore); keep state consistent with its integrity check |
| Evidence | `test_sqlite_backup_restore_preserves_rows_and_audit_chain` |

## QAS-5: Performance, transliteration speed

| Part | Content |
|---|---|
| Source | A signed-in learner |
| Stimulus | Types or scans a 50-word Filipino text and requests the Baybayin result |
| Environment | Normal operation on a student laptop, no network needed |
| Artifact | `baybayin.to_baybayin` (domain engine) |
| Response | The Baybayin result is returned locally with no database or network call |
| Response measure | 95th percentile of at most 50 ms for 50 words. Measured with `tools/time_baybayin.py` (200 runs): median 0.69 ms, 95th percentile 3.67 ms on the author's MacBook Air |
| Tactics | Reduce computational overhead; keep the engine pure and local (no I/O in the domain layer) |
| Evidence | `tools/time_baybayin.py` output; `test_baybayin.py` for correctness |

## QAS-6: Modifiability, changing a role's permissions

| Part | Content |
|---|---|
| Source | The developer or administrator |
| Stimulus | Needs to give an existing permission to a role, or add a new role |
| Environment | Design time |
| Artifact | `rbac.ROLE_PERMISSIONS`, `rbac.seed_rbac` |
| Response | The change is made in the permission table in one source file; the services and the screens are not edited |
| Response measure | 1 source file changed for a permission grant (target: 0 changes in `services.py` and `flet_app.py`) |
| Tactics | Defer binding (permissions stored as data); increase cohesion (one place for access rules); use an intermediary (service layer between screens and data) |
| Evidence | `tools/check_layers.py` shows the layer boundaries hold (0 violations) |

## Priorities for the decision matrix

| ID | Quality attribute | Priority | Why |
|---|---|---|---|
| QAS-1 | Security (authorization) | High | Role-based access is the core feature of the system |
| QAS-2 | Security (authentication) | High | Accounts hold private history |
| QAS-3 | Integrity (audit) | High | Accountability is a stated requirement |
| QAS-4 | Recoverability | Medium | Local SQLite with a single operator |
| QAS-5 | Performance | Medium | Met with a large margin by a local engine |
| QAS-6 | Modifiability | Medium | Roles and rules will keep changing |
