# ADR-021: brandos/projects/ is pure functions over models, one file per lane, with a frozen contracts module

Status: proposed
Date: 2026-12-21

## Context

Phase 2's rules (state machine, who may act, staleness, exceptions, references, pattern merging, briefs, validate
checks) are most of its logic. Put in store.py (1,429 lines, frozen) they would make the kernel one lane's serial
bottleneck and mix I/O with policy; spread across service.py and cli.py they would be re-implemented per connector.
The Phase 0.5 builder (ADR-011) proved the pattern: pure modules, a frozen contracts file, an import allow-table.

## Decision

`brandos/projects/` holds `contracts.py` (integrator, frozen: tables and DTOs) and pure modules assigned per file to
a lane: `workflow.py` (A), `exceptions.py`, `access.py`, `checks.py` (B), `patterns.py`, `references.py`,
`record.py`, `brief.py` (C). They import only the allow-table pinned in `tests/test_p2_waist.py` (the builder's,
without file access), write nothing, and name no store mutator or connector. The store calls `workflow` and
`exceptions.check_exception`; `review.py` calls `exceptions`, `patterns`, `references`; `service.py` calls the
rest.

## Consequences

- Lanes A, B and C work in parallel on disjoint files; store.py changes only in lane A.
- Negative space with planted violations: imports, write idioms, mutator names, person-only names.
- Cost: the store imports a package other lanes own (`workflow` is lane A's own; `exceptions.check_exception` is
  lane B's), so the exception golden tests need A and B merged.

## Scope

- `brandos/projects/`
- `tests/test_p2_waist.py` (the allow-table and lane map)

## Supersedes

none
