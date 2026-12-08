# ADR-002: Keep the flat file layout and use our own layer names

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
The course layout expects `src/views`, `src/viewmodels`, `src/services`, and `src/data`. ISALIN was built as a flat project: `flet_app.py`, `baybayin.py`, and an `app/` package. Section 12.3 of the project instructions lets a team use its own layer names in the `ALLOWED` map if an ADR explains the change.

## Decision
Keep the existing layout. Name the layers by what the code does and enforce them in `tools/check_layers.py`:

| Layer | Files | May import |
|---|---|---|
| ui | `flet_app.py`, `app/main.py` | services, domain, integration |
| services | `app/services.py` | security, data, domain |
| security | `app/auth.py`, `app/rbac.py`, `app/audit.py`, `app/crypto.py` | data |
| data | `app/db.py` | nothing |
| domain | `baybayin.py` | nothing |
| integration | `app/api_client.py` | nothing |

## Alternatives considered
- **Restructure into the course layout.** Moving the files would risk breaking imports, tests, and the deployment file shortly before the deadline, for no gain in the quality attributes.

## Consequences
- The diagrams, the checker, and the code all use the same layer names.
- The layers do not match the template names, so the manuscript explains the mapping (ui is the view layer; services plays the role of both viewmodel logic and services).
