# RBAC Gate Check

This evidence map describes the eight implementation gates for the B1 prototype. Run the commands from the repository root with the project's Python environment.

| Gate | Evidence in this project | How to verify |
|---|---|---|
| G1 — Password storage | `app/auth.py` hashes passwords with bcrypt; registration enforces length and blocklist rules. | `pytest -q tests/test_authz_matrix.py -k password` |
| G2 — Login abuse controls | Generic failure text, attempt tracking, and temporary lockout are in the local auth service. | `pytest -q tests/test_authz_matrix.py -k lockout` |
| G3 — Session controls | Signed, expiring JWTs are checked against current account state; logout revokes the token. | `pytest -q tests/test_authz_matrix.py -k 'token or logout or deactivated'` |
| G4 — Role and permission data | SQLite schema seeds four roles and sixteen distinct permissions. | `pytest -q tests/test_authz_matrix.py -k role_permission_matrix` |
| G5 — Central authorization | Protected service methods use the central permission check, deny by default, and apply owner and separation-of-duties rules. | `pytest -q tests/test_authz_matrix.py -k 'IDOR or vertical or requester or horizontal'` |
| G6 — User administration | Create, role change, deactivation/reactivation, and password reset require an active administrator and reauthentication; last-admin and self-demotion safeguards are tested. | `pytest -q tests/test_authz_matrix.py -k admin_lifecycle` |
| G7 — Audit integrity | Security/data events are chained and the signed external head detects final-row deletion. | `pytest -q tests/test_authz_matrix.py -k PT09` |
| G8 — Matrix and regression | The matrix test exercises every role against every seeded permission; the full suite covers the remaining security behaviors. | `pytest -q` |

## Current run record

The latest recorded full run is **107 passed** on 2026-11-30. Re-run the commands above after code changes. See [test_and_pentest_report.md](test_and_pentest_report.md) for PT01–PT10, dependency-audit, and outstanding evidence status.

These automated tests are implementation evidence. The checklist's running-app demonstration and peer-team test are still external submission tasks.
