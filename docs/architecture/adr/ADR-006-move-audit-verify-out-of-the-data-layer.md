# ADR-006: Move the audit verification command from the data layer to the security layer

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
`tools/check_layers.py` reported one violation: `app/db.py:94` (data layer) imported `app.audit` (security layer) to run `verify-audit`. The data layer must not depend on the security layer.

## Decision
Remove the `verify-audit` command from `app/db.py`. Provide it in `app/audit.py` as `python -m app.audit verify [database]`. Update the README and the policy document to use the new command.

## Alternatives considered
- **Keep it and document the exception.** It would leave a known upward dependency in the code.

## Consequences
- `check_layers.py` reports 0 violations (see `docs/evidence/check_layers.txt`).
- The old command `python -m app.db verify-audit` no longer exists.
- The test suite must be run in the target project environment before reporting a final pass count. Do not treat the layer checker output as a test-suite result.
