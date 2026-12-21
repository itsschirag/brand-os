# CR-18: review-sourced-patterns-public

_Requesting agent/task: p2-lane-e (audit fix 6). Date: 2026-12-21._
_Status: PROPOSED_

## Frozen surface affected
`tests/test_p2_waist.py`, `CONNECTOR_FROM["brandos.review"]` (the import allow-list for `service.py` and
`adapters/`). Also `brandos/review.py` (lane C, not frozen, outside lane E's write-set).

## Why (cite the requirement)
FR-P2-03 (the patterns a project sees, with their source) is computed twice: `review._sourced` and
`service._sourced` / `service._brand_patterns`. The lane E audit (finding 6) asks service to call review's. It is
private, and the allow-list admits only `review` from `brandos.review`, so service cannot import it without this
change. Two copies can drift: a fix to one (as CR-15 made in the kernel) would leave the other behind.

## Exact proposed change
1. `brandos/review.py`: rename `_sourced` to `sourced_patterns`, same signature
   `(store, brand, core, patterns, project) -> list[SourcedPattern]`; update its one caller in `_review`.
2. `tests/test_p2_waist.py`: `"brandos.review": {"review"}` becomes `"brandos.review": {"review", "sourced_patterns"}`.
3. `brandos/service.py` (lane E): `_sourced(store, brand, core, project)` becomes
   `sourced_patterns(store, brand, core, store.patterns(brand), project)`; `_brand_patterns` stays only for
   validate's fallback when the project's patterns.yaml cannot be read.

## Blast radius
review.py (lane C), service.py (lane E), tests/test_p2_waist.py. Gates: tests, waist. No tool, file or result
changes.

## Owner sign-off needed?
no

## Workaround if rejected
service.py keeps its copy (today's state). Both copies merge the same way through `patterns.merge_patterns`, so
they agree today; the risk is only future drift.

---
_CEO decision and remarks:_
