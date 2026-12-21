# ADR-022: The review stored with a revision is a schema (StoredReview), not the review dict

Status: accepted (CEO, 2026-12-21)
Date: 2026-12-21

## Context

FR-P2-07 stores the review with each revision. `review.review` returns a free-form dict that connectors print and
that grows over time (Phase 3 adds AI findings). Persisting that dict would put an unversioned shape into the
company's records, breaking the one-schema rule (ADR-002) and the byte stability of old records.

## Decision

`models.StoredReview` holds what is kept: the basis, the pattern id, `passed_code_checks`, `code_findings`
(`Finding` or `ExceptedFinding`), expired exception ids, the rule ids in `judge_now` and `for_people`,
`not_checked`, and the `ReferenceRef`s shown. `record.stored_review(result)` (lane C, beside review.py) converts.
The model checks `passed_code_checks` against the findings. The kernel stores the model as given and refuses one
whose basis is not current.

## Consequences

- A change to what review returns does not change stored records unless StoredReview changes (a models.py CR).
- Cost: review.py and record.py must change together; both are lane C's. This is the coupling the program keeps.

## Scope

- `brandos/models.py` (`StoredReview`), `brandos/projects/record.py`, `brandos/review.py`

## Supersedes

none
