# ADR-019: References are picked from the brand's own memory index by pattern and its source, within what the person may see

Status: accepted (CEO, 2026-12-21)
Date: 2026-12-21

## Context

FR-P2-16: a review with a project and pattern lists up to 5 approved submissions (same project and pattern first,
then same brand and pattern, newest first) and up to 3 rejected ones as discouraged. A project's own pattern
(FR-P2-03) is a different pattern from another project's pattern of the same id: the audit of 7f70178 (sequence D)
showed spring's approved "hero" listed in autumn's review, carrying spring's decision reason into another project.
BR-P2-07 limits a freelancer to their projects. Similar-look search is Phase 4 and must be able to replace the
picker without touching reviews or records.

## Decision

`MemoryEntry` and `ReferenceRef` record `pattern_source`: `brand` (the pattern comes from the brand's chain) or
`project` (it is the entry's project's own). `references.pick_references(memory, brand, project, pattern, source,
company, person=None) -> contracts.Picked` is a pure function over the brand's `MemoryEntry` list: only entries of
the same pattern and source count; for a project pattern, only entries of the same project; entries of projects
`policy.visible_projects(company, person, brand, ...)` leaves out are dropped (a freelancer sees a brand's projects
only when the brand is in their `brands:` list); a submission with two memory entries is withheld (ADR-015). It reads the brand's own memory only: a
sub-brand does not list its parent's work (// OQ-P2-07 assumption). The review takes the person (`review(...,
project=, person=)`; `submit_work` and `brandos submit` pass the submitter). Each pick is stored in the revision's
review as a `ReferenceRef`; the files are found through the memory entry, never copied.

## Consequences

- Phase 4 swaps the function body or adds a second picker behind the same signature.
- The stored review names exactly what the reviewer was shown, and no reviewer is shown work from a project they
  may not see.
- Cost: a parent's approved work never reaches a sub-brand's reviews in this phase; a review with no person (a
  plain `review_design` with a project) shows every project's work.

## Scope

- `brandos/projects/references.py`, `brandos/projects/policy.py` (`visible_projects`)
- `brandos/models.py` (`PatternSource`, `MemoryEntry`, `ReferenceRef`, `StoredReview`)
- `brandos/review.py` (calls it for a project review)

## Supersedes

none
