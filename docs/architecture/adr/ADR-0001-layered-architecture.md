# ADR-0001: Use a layered architecture with a service layer

- **Status:** Accepted
- **Date:** 2026-12-08

## Context

ISALIN must enforce role-based access, audit protected actions, and remain straightforward to deploy. The high-priority qualities are authorization, authentication, and audit integrity (QAS-01 to QAS-03). The application uses a Flet interface, a Python service layer, SQLite persistence, a domain transliteration engine, and external dictionary and speech integrations.

## Decision

Use a layered architecture with `flet_app.py` as the primary interface and `app/services.py` as the application service layer. Protected service operations use one underlying permission check, `rbac.has_permission`, through two service entry paths: the `@require` decorator and `services._actor()`. The service layer coordinates authorization, validation, audit events, and calls to security, data, and domain modules. For non-protected operations, the UI may call the domain engine and integration module directly as documented in ADR-0005.

## Alternatives considered

- **MVVM** with views, ViewModels, services, and data. It offers better separation of screen state and UI testability, but requires refactoring the existing large Flet interface. It scores 4.32 in the weighted matrix (Option A scores 4.68).
- **Client-server** with a separate API. It creates a stronger network boundary for multiple clients, but introduces another deployable service and a network hop for API-backed actions. It scores 4.20.

## Consequences

- **Good:** application-level authorization and audit behavior are concentrated in the service/security design rather than implemented independently in each screen.
- **Good:** transliteration and local database operations do not require a new client-to-API network hop.
- **Trade-off:** the Flet interface remains large and combines layout with presentation state; extracting ViewModels is a possible future improvement.
- **Verification limit:** `tools/check_layers.py` reports imports only for files listed in its configured map. Its zero-violation result is not proof that every Python file in the repository was checked; see ADR-0002 and the layer-check evidence in Part II.
