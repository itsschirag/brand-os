# ADR-021: brandos/projects/ is pure functions over models, one file per owner, with a frozen contracts module

Status: accepted (CEO, 2026-12-21)
Date: 2026-12-21

## Context

Phase 2's rules (state machine, who may act, staleness, exceptions, references, pattern merging, briefs, validate
checks) are most of its logic. Put in store.py (1,429 lines, frozen) they would make the kernel one lane's serial
bottleneck and mix I/O with policy; spread across service.py and cli.py they would be re-implemented per connector.
The Phase 0.5 builder (ADR-011) proved the pattern: pure modules, a frozen contracts file, an import allow-table.
The audit of 7f70178 found that lane A's kernel called lane B's `check_exception` and lane C's `merge_patterns`, so
no lane could prove its exit on its own branch.

## Decision

`brandos/projects/` holds integrator files built in the waist: `contracts.py` (tables and DTOs), `policy.py`
(who may manage, `exception_problem`, `check_exception`, `visible_projects`) and `patterns.py`
(`merge_patterns`); and pure modules assigned per file to a lane: `workflow.py` (A), `exceptions.py`, `checks.py`
(B), `references.py`, `record.py`, `brief.py` (C). They import only the allow-table pinned in
`tests/test_p2_waist.py` (the builder's, without file access), write nothing, and name no store mutator or
connector. The store calls `workflow` (its own lane's), `policy` and `patterns`; `review.py` calls `exceptions`,
`patterns`, `references`, `policy`; `service.py` calls the rest. No lane's code calls another lane's module except
through a seam pinned in `tests/test_p2_waist.py`, and each lane's exit tests replace the other lanes' modules, and
for lane C the Store readers, with fakes written from the pinned docstrings, not their merge. Each lane's exit
includes the mutants of its own code (kernel: A; `apply_exceptions` and checks: B; review and references: C). The
full mutant set with the golden tests is the integrator's Wave 1 gate, in `tests/test_p2_kernel_mutants.py`.

## Consequences

- Lanes A, B and C work in parallel on disjoint files; store.py changes only in lane A; each lane's exit is
  provable on its own branch.
- Negative space with planted violations: imports, write idioms, mutator names, person-only names.
- Cost: `policy.py` and `patterns.py` are frozen with the waist; a lane needing a change files a CR.

## Scope

- `brandos/projects/`
- `tests/test_p2_waist.py` (the allow-table and lane map)

## Supersedes

none
