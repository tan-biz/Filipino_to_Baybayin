# ADR-001: Use a layered architecture with a service layer

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
ISALIN must enforce role-based access, audit every protected action, and stay fast and simple to deploy. The team has four members and a fixed deadline. The high-priority qualities are authorization, authentication, and audit integrity (QAS-1 to QAS-3).

## Decision
Use a layered architecture. The screens (`flet_app.py`) call `app/services.py`. Every protected operation passes through one gate, `services._actor`, which checks the permission, validates input, and writes the audit event. The service layer uses the security modules (`auth`, `rbac`, `audit`, `crypto`), the data module (`db`), and the domain engine (`baybayin`).

## Alternatives considered
- **MVVM** with views, viewmodels, services, and data. Better for testing screens, but it needs a large refactor of a 2,900-line UI file. Total 94 against 109 in the decision matrix.
- **Client-server** with a separate API. Strong boundary, but two deployed programs and an extra network hop on every action. Total 84.

## Consequences
- Good: one place to enforce and audit access, so a new screen cannot forget the check by accident.
- Good: core operations (transliteration, database) run inside one application process with no extra network hop, so performance is high (QAS-5).
- Bad: `flet_app.py` is large and mixes screen layout with screen state. This is recorded as technical debt.
- Verified by `tools/check_layers.py` (0 violations).
