# ISALIN Architectural Style Decision: Weighted Decision Matrix

## Options compared

| Option | Short description |
|---|---|
| **A. Layered with a service layer** (chosen) | Screens call a service layer. The service layer applies permission checks, validation, and audit logging, then uses the security, data, and domain modules. This is what the code does now. |
| **B. MVVM** (views, viewmodels, services, data) | The course template layout. Each screen gets a viewmodel that holds its state and calls the services. |
| **C. Client-server** | The rules and the database move into a separate API service (for example FastAPI), and the Flet app calls it over HTTP, so two programs are deployed instead of one. |

## Criteria and weights

Weights come from the priorities in `quality_attribute_scenarios.md` (High = 5, Medium = 3), plus one delivery constraint.

| Criterion | Source | Weight |
|---|---|---|
| Authorization and authentication enforcement | QAS-1, QAS-2 | 5 |
| Tamper-evident audit | QAS-3 | 5 |
| Recoverability | QAS-4 | 3 |
| Performance | QAS-5 | 3 |
| Modifiability | QAS-6 | 3 |
| Fit for a four-person team and the semester deadline | Project constraint | 4 |

Scores run from 1 (poor) to 5 (excellent).

## Scores

| Criterion (weight) | A. Layered | B. MVVM | C. Client-server |
|---|---|---|---|
| Authorization and authentication (5) | 5 (one gate, `services._actor`) | 4 (same gate, but viewmodels can bypass it by habit) | 5 (enforced behind a network boundary) |
| Tamper-evident audit (5) | 5 (event written in the same transaction as the change) | 4 | 5 |
| Recoverability (3) | 4 (one SQLite file plus its checkpoint) | 4 | 3 (server and database to restore) |
| Performance (3) | 5 (core operations run inside the one application process; only dictionary and speech lookups call outside services) | 5 | 3 (an extra network hop between the Flet app and the API on every action) |
| Modifiability (3) | 4 | 5 (screens testable through viewmodels) | 4 |
| Team and deadline fit (4) | 5 (matches the existing code) | 3 (a 2,900-line `flet_app.py` would have to be split) | 1 (two deployables, hosting, new failure modes) |

## Weighted totals (maximum 115)

| Option | Calculation | Total |
|---|---|---|
| **A. Layered** | 25 + 25 + 12 + 15 + 12 + 20 | **109** |
| B. MVVM | 20 + 20 + 12 + 15 + 15 + 12 | 94 |
| C. Client-server | 25 + 25 + 9 + 9 + 12 + 4 | 84 |

## Sensitivity check

If the team-fit criterion were removed completely, A scores 89, B scores 82, and C scores 80. A still wins, so the result does not depend on that weight.

## Honest limits

- The scores are judgments by the team, not measurements.
- B is the best choice for modifiability. Splitting `flet_app.py` into viewmodels is the main improvement we would make with more time (see technical debt in Part IV).
- C would be the right choice if several clients, such as a mobile app, had to share one API. For a one-server prototype it adds cost without helping the high-priority qualities.

## Decision

Choose A, layered with a service layer. See `adr/ADR-001-layered-architecture.md`.
