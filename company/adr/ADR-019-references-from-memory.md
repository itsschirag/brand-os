# ADR-019: References are picked from the brand's own memory index by project and pattern, newest first

Status: proposed
Date: 2026-12-21

## Context

FR-P2-16: a review with a project and pattern lists up to 5 approved submissions (same project and pattern first,
then same brand and pattern, newest first) and up to 3 rejected ones as discouraged. Similar-look search is Phase 4
and must be able to replace the picker without touching reviews or records.

## Decision

`references.pick_references(memory, project, pattern)` is a pure function over the brand's `MemoryEntry` list. It
reads the brand's own memory only: a sub-brand does not list its parent's work (// OQ-P2-07 assumption). Each pick
is stored in the revision's review as a `ReferenceRef` (project, submission, revision, outcome, reason, date); the
files are found through the memory entry, never copied.

## Consequences

- Phase 4 swaps the function body or adds a second picker behind the same signature.
- The stored review names exactly what the reviewer was shown.
- Cost: a parent's approved work never reaches a sub-brand's reviews in this phase.

## Scope

- `brandos/projects/references.py`, `brandos/models.py` (`ReferenceRef`, `StoredReview`)
- `brandos/review.py` (calls it for a project review)

## Supersedes

none
