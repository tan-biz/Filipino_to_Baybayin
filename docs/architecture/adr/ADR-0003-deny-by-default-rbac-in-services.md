# ADR-0003: Enforce deny-by-default RBAC in the service layer, with permissions stored as data

- **Status:** Accepted
- **Date:** 2026-12-08

## Context

The application defines four roles (`user`, `contributor`, `editor`, and `admin`) with different permissions. Hiding a control in the interface improves usability but does not prevent a caller from invoking a service operation directly.

## Decision

- Protected operations are authorized in the service layer. The implementation has two entry paths: the `@require` decorator for decorated service functions and `services._actor()` for service functions that perform the check internally.
- Both paths use the same underlying `rbac.has_permission()` lookup. A missing/invalid actor or a missing permission results in denial; denied authorization is recorded as an `authz.denied` audit event.
- The `ROLE_PERMISSIONS` mapping in `app/rbac.py` defines the role-to-permission seed data. The corresponding role and permission relationships are persisted in the database (`roles`, `permissions`, and `role_permissions`).
- Interface controls may be shown or hidden based on role for usability, but interface visibility is not an authorization control.

## Alternatives considered

- **Checks only in the screens.** A direct service call could bypass them.
- **Role names in conditional statements** such as `if role == "admin"`. This would spread authorization rules across modules and make them harder to review and maintain.

## Consequences

- **Good:** permission evaluation is implemented through one shared permission lookup and can be reviewed centrally.
- **Good:** role-to-permission defaults are declared in one source mapping and seeded into the database.
- **Trade-off:** each protected service operation must use one of the approved authorization entry paths. The authorization test matrix is important evidence for this requirement.
