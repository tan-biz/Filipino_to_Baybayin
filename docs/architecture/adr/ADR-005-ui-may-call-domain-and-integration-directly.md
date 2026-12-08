# ADR-005: Allow the UI to call the domain engine and the integration module directly

- **Status:** Accepted (trade-off)
- **Date:** 2026-12-08

## Context
`flet_app.py` imports `baybayin` (transliteration, quiz logic) and `app.api_client` (dictionary lookup and text-to-speech URL) directly. These calls read or compute only. They touch no protected data and need no permission.

## Decision
The `ALLOWED` map lets the ui layer import services, domain, and integration. Anything that reads or writes protected data must still go through the service layer.

## Alternatives considered
- **Route every call through services.** Stricter, but it adds forwarding functions that do nothing except call another function.

## Consequences
- Good: less code, and transliteration stays fast and local (QAS-5).
- Risk: a future developer could put a protected action behind a domain or integration call. Code review must check that protected operations use `services`.
