# ISALIN Quality Attribute Scenarios

These scenarios state the quality attributes that guide the architecture. Each scenario identifies its source, stimulus, environment, affected artifact, response, measurable fit criterion, tactics, and repository evidence. The priorities at the end provide the weights used in the architectural decision matrix in Section 2.1.

## QAS-01: Security — authorization (deny by default)

| Part | Content |
|---|---|
| Source | A signed-in user with the `user` role, or a caller with no valid token |
| Stimulus | Calls a protected service operation requiring a permission the caller does not hold (for example, `user:manage`, `audit:read`, or access to another user's translation) |
| Environment | Normal operation, through either the UI or a direct service call |
| Artifact | `app/services.py` (`@require` decorator and `_actor()`); `app/rbac.py` (`has_permission()` and `ROLE_PERMISSIONS`) |
| Response | The operation raises `PermissionDenied` before the protected change is made, and an `authz.denied` audit event is recorded |
| Response measure | All covered vertical-escalation, horizontal-access (IDOR), and unauthenticated-call test cases are denied; a denied operation changes 0 protected rows and records 1 denial event |
| Tactics | Authenticate and authorize actors; deny by default; restrict access; detect denied attempts through audit logging |
| Evidence | `tests/test_authz_matrix.py`: `test_PT04_vertical_escalation_is_denied_and_logged`, `test_PT03_idor_denial_is_recorded`, `test_PT05_unauthenticated_service_call_is_denied`, and `test_horizontal_access_denied_and_own_rows_only` |
| Implementation note | Protected service operations reach the same `rbac.has_permission()` check through two entry paths: the `@require` decorator or `services._actor()`. The scenario does not claim that every operation uses only one of these paths. |

## QAS-02: Security — brute-force resistance

| Part | Content |
|---|---|
| Source | An attacker attempting to guess an account password |
| Stimulus | Submits repeated failed sign-in attempts against one account |
| Environment | Normal operation, through the public sign-in flow |
| Artifact | `app/auth.py`: `login()`, `MAX_FAILED_ATTEMPTS`, `LOCKOUT_SECONDS`, `BCRYPT_ROUNDS`, and `TOKEN_MINUTES` |
| Response | After the fifth failed attempt, the account is locked for 15 minutes. A correct password submitted during the lockout is still refused. Failure messages remain generic, and sign-in attempts are audited. |
| Response measure | Lockout begins at 5 failed attempts and lasts 15 minutes; unknown-user, wrong-password, and locked-account failures return the same generic message; bcrypt cost is 12; issued tokens expire after 20 minutes |
| Tactics | Limit exposure through account lockout; resist guessing with bcrypt and a dummy hash for unknown accounts; avoid account enumeration with generic errors; detect attempts through audit logging |
| Evidence | `tests/test_authz_matrix.py`: `test_PT02_brute_force_is_locked_and_attempts_are_logged`, `test_password_hash_and_generic_lockout`, `test_expired_tampered_and_unsigned_tokens_rejected`, and `test_logout_revokes_token` |

## QAS-03: Integrity — tamper-evident audit trail

| Part | Content |
|---|---|
| Source | A database administrator or an attacker with access to the database file |
| Stimulus | Edits an existing audit row or deletes the last audit row |
| Environment | During an audit verification, including after a restore |
| Artifact | `app/audit.py`: `log_event()` and `verify_chain()`; the signed `.audit-head` checkpoint sidecar |
| Response | `python -m app.audit verify` reports the first detected damaged entry and exits with code 1; an intact chain exits with code 0 |
| Response measure | The tested audit-row modification and last-row-deletion cases are detected; an intact chain verifies successfully |
| Tactics | Maintain an audit trail; detect tampering through an HMAC-SHA256 hash chain and a signed head checkpoint |
| Evidence | `tests/test_authz_matrix.py`: `test_PT09_editing_or_deleting_an_audit_row_is_detected` and `test_PT09_deleting_the_last_audit_row_is_detected` |
| Limit | The protection does not cover an attacker who can replace both the database and its checkpoint file. The current tests do not separately demonstrate deletion of a middle row, so that case is not claimed as verified here. |

## QAS-04: Recoverability — database backup and restore

| Part | Content |
|---|---|
| Source | The system operator |
| Stimulus | Needs to recover the database after data loss or corruption |
| Environment | The application is stopped or idle, and a backup file is available |
| Artifact | `app/db.py`: `backup_db()` and `restore_db()`; the `.audit-head` checkpoint sidecar |
| Response | Backup and restore copy the SQLite database and its audit-head checkpoint; the restored audit chain remains verifiable |
| Response measure | The test confirms the expected row counts and audit entries are preserved, and `verify_chain()` returns success for the restored database |
| Tactics | Recover from faults through database backup and restore; preserve consistency between the audit log and its checkpoint |
| Evidence | `tests/test_authz_matrix.py`: `test_sqlite_backup_restore_preserves_rows_and_audit_chain` |

## QAS-05: Performance — transliteration speed

| Part | Content |
|---|---|
| Source | A signed-in learner |
| Stimulus | Submits a 50-word Filipino text for Baybayin transliteration |
| Environment | Normal application operation; this fit criterion measures the domain transliteration function, not OCR, browser latency, or external dictionary/speech services |
| Artifact | `baybayin.py`: `to_baybayin()` |
| Response | The function returns the transliterated text within the application process without database access or a network call from the domain function |
| Response measure | The 95th-percentile execution time is at most 50 ms for a 50-word input. The repository benchmark script runs 200 iterations; the recorded repository result is 3.67 ms at the 95th percentile on the author's MacBook Air. |
| Tactics | Reduce computational overhead; keep the domain engine pure and free of I/O |
| Evidence | `tools/time_baybayin.py` for the 200-run timing procedure; `test_baybayin.py` for transliteration correctness |
| Measurement scope | The timing is a local benchmark of `to_baybayin()`. It is not a measurement of end-to-end response time on the deployed server. |

## QAS-06: Modifiability — adding a permission grant to a role

| Part | Content |
|---|---|
| Source | A developer maintaining the role-permission policy |
| Stimulus | Needs to grant an existing permission to an existing role |
| Environment | Design and maintenance time |
| Artifact | `app/rbac.py`: `ROLE_PERMISSIONS` and `seed_rbac()` |
| Response | The grant is represented in the centralized role-permission mapping and seeded into the database without changing service functions or UI screens |
| Response measure | Target: 1 source file changed for the permission grant, with 0 changes to `app/services.py` and `flet_app.py` |
| Tactics | Defer binding by representing permissions as data; increase cohesion by centralizing access policy; use the service layer to separate UI operations from authorization rules |
| Evidence | `app/rbac.py` shows the centralized mapping and seeding mechanism. `tools/check_layers.py` checks selected import-layer boundaries; it does not test the one-file-change criterion. |
| Limit | `seed_rbac()` only adds missing grants (`INSERT OR IGNORE`), so revoking a permission from an existing database also needs a data change. |
| Verification method | For a permission-grant change, inspect the version-control diff and confirm that only `app/rbac.py` changed and that the existing service and UI code still works. |

## Priorities for the architectural decision matrix

| ID | Quality attribute | Priority | Rationale |
|---|---|---|---|
| QAS-01 | Security — authorization | High | Role-based access is a core system feature. |
| QAS-02 | Security — authentication | High | Accounts hold users' private history. |
| QAS-03 | Integrity — audit | High | Accountability is a stated system requirement. |
| QAS-04 | Recoverability | Medium | The application uses a local SQLite database with a single operator. |
| QAS-05 | Performance | Medium | The domain transliteration function has a substantial margin against the stated timing target in the recorded local benchmark. |
| QAS-06 | Modifiability | Medium | Role-permission grants are expected to change during maintenance. |
