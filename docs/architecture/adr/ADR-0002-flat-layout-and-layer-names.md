# ADR-0002: Keep the flat file layout and use our own layer names

- **Status:** Accepted
- **Date:** 2026-12-08

## Context

The course layout expects `src/views`, `src/viewmodels`, `src/services`, and `src/data`. ISALIN uses a flat project layout with `flet_app.py`, `baybayin.py`, and an `app/` package. The project instructions permit a documented alternative layer map.

## Decision

Keep the existing layout and describe its logical layers as follows:

| Layer | Files represented in the checker map | May import |
|---|---|---|
| ui | `flet_app.py`, `app/main.py` | services, domain, integration |
| services | `app/services.py` | security, data, domain |
| security | `app/auth.py`, `app/rbac.py`, `app/audit.py`, `app/crypto.py` | data |
| data | `app/db.py` | none |
| domain | `baybayin.py` | none |
| integration | `app/api_client.py` | none |

The `ui` layer corresponds to the view layer in the course model. The `services` layer performs application-service and part of the ViewModel/application-logic role. This is a logical mapping, not a claim that the repository uses the course's exact directory structure.

## Alternatives considered

- **Restructure into the course layout.** Moving the existing modules would require changing imports and deployment assumptions. The current project can be described accurately without that structural refactor.

## Consequences

- The layer names provide a shared vocabulary for the architecture diagrams, ADRs, and import checker.
- The checker map is intentionally narrower than the full repository. In particular, `flet_app.py` imports `ocr_test.py`, and `app/services.py` imports `data/seed_demo.py`; neither file is represented in the checker map. Therefore, the checker result applies only to its configured files and import rules. The manuscript must state this limitation rather than describe the result as a repository-wide proof.
- Any future expansion of the layer policy should add these files (and any new modules) to the checker map and assign them explicit layers and allowed dependencies.
