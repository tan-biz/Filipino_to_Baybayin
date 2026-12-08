# ADR-003: Enforce deny-by-default RBAC in the service layer, with permissions stored as data

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
Four roles (`user`, `contributor`, `editor`, `admin`) hold different permissions. The screens hide buttons by role, but hiding a button does not stop a direct call.

## Decision
- All checks happen in the service layer. `services._actor` resolves the caller from the token and calls `rbac.has_permission`. If either step fails, it writes an `authz.denied` audit event and raises `PermissionDenied`.
- Permissions live in the `ROLE_PERMISSIONS` table in `rbac.py` and are stored in the database (`roles`, `permissions`, `role_permissions`). A role may do only what it is listed for.
- The screens show or hide controls for usability only. They enforce nothing.

## Alternatives considered
- **Checks in the screens.** A direct call would skip them.
- **Role names in `if` statements** (`if role == "admin"`). This spreads the rules across the code and makes them hard to audit or change.

## Consequences
- Good: one choke point to review and test (QAS-1), and permission changes are a data edit in one file (QAS-6).
- Bad: every new protected operation must remember to call `_actor`. The authorization test matrix guards against forgetting.
