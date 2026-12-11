# ISALIN Architectural Style Decision: Weighted Decision Matrix

## Options compared

| Option | Short description |
|---|---|
| **A. Layered with a service layer (chosen)** | The Flet interface calls the service layer for protected operations. The service layer coordinates authorization, validation, audit logging, and access to security, data, and domain modules. The interface also calls the domain and integration modules directly for operations that do not access protected data (ADR-0005). |
| **B. Model–View–ViewModel (MVVM)** | Each screen has a ViewModel that holds presentation state and calls application services. This separates screen state from the Flet view and improves UI testability. |
| **C. Client-server** | A separate API server owns the application rules and database; the Flet application becomes a client that communicates with the API over HTTP. |

## Criteria and weights

Weights follow the priorities in `quality_attribute_scenarios.md`: High = 5 points and Medium = 3 points. The points are divided by their total (19) and rounded to two decimals, so the weights sum to 1.00. The unsupported team-size criterion has been removed. Scores range from 1 (poor) to 5 (excellent).

| Criterion | Source | Points | Weight |
|---|---|---:|---:|
| Authorization and authentication enforcement | QAS-01, QAS-02 | 5 | 0.26 |
| Tamper-evident audit | QAS-03 | 5 | 0.26 |
| Recoverability | QAS-04 | 3 | 0.16 |
| Performance | QAS-05 | 3 | 0.16 |
| Modifiability | QAS-06 | 3 | 0.16 |

## Scores

| Criterion (weight) | A. Layered | B. MVVM | C. Client-server |
|---|---|---|---|
| Authorization and authentication (0.26) | **5** — authorization is implemented in the service layer through two entry paths (`@require` and `_actor`), both using `rbac.has_permission`. | **4** — can retain the same service-side authorization, but the additional ViewModel layer requires disciplined routing of protected actions through services. | **5** — a server-side API boundary can centralize authorization, provided every protected endpoint enforces it. |
| Tamper-evident audit (0.26) | **5** — the existing service/security design uses the HMAC-chained audit log and signed head checkpoint. | **4** — can use the same audit mechanism, but the additional presentation layer does not itself improve audit integrity. | **5** — a centralized API can centralize audit handling; the audit mechanism would still need to be implemented. |
| Recoverability (0.16) | **4** — the current SQLite database and signed checkpoint are backed up and restored together. | **4** — MVVM does not materially change the database recovery mechanism. | **3** — recovery includes the server-side database and its operational environment. |
| Performance (0.16) | **5** — core transliteration and database operations run in the application process; dictionary and speech integrations use external services. | **5** — ViewModels add a presentation abstraction but do not require a network hop. | **3** — client-to-API communication adds a network hop for API-backed actions. |
| Modifiability (0.16) | **4** — the service layer centralizes application operations, but the Flet UI remains large and mixes view and state concerns. | **5** — ViewModels separate presentation state and make screen behavior easier to test independently. | **4** — the API boundary separates clients from server-side rules, but introduces another deployable component. |

## Weighted totals (maximum 5.00)

| Option | Calculation | Total |
|---|---|---:|
| **A. Layered** | 0.26×5 + 0.26×5 + 0.16×4 + 0.16×5 + 0.16×4 | **4.68** |
| B. MVVM | 0.26×4 + 0.26×4 + 0.16×4 + 0.16×5 + 0.16×5 | 4.32 |
| C. Client-server | 0.26×5 + 0.26×5 + 0.16×3 + 0.16×3 + 0.16×4 | 4.20 |

## Limits of the matrix

- Scores are qualitative architectural judgments, not measured performance or security results.
- The weights reflect the priorities recorded in Section 1. If those priorities change, the matrix should be revisited.
- B scores highest for modifiability. Separating Flet screen state into ViewModels is a reasonable future improvement.
- C becomes more attractive if multiple independent clients must share a centralized API. For the current application, it adds a network boundary and another deployable service.
- A ranks first (4.68), followed by B (4.32) and C (4.20). A also ranks first if any single criterion is dropped and the remaining weights are renormalized.

## Decision

Choose **Option A: layered architecture with a service layer**. See `adr/ADR-0001-layered-architecture.md`.
