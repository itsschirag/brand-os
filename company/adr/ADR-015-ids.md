# ADR-015: Submission, revision and exception ids are per-scope sequences taken under the brand lock

Status: proposed
Date: 2026-12-21

## Context

The spec names submissions `s<n>` and revisions `r<k>` (FR-P2-06, FR-P2-08) and paths like `acme/spring/s1`
(FR-P2-11). Proposals use zero-padded `p0001`. Two writers on one machine must never take the same id; two clones
of the repo can (OQ-P2-05).

## Decision

`s<n>` per project, `r<k>` per submission, `e<n>` per project's exceptions: the prefix and the largest number
present plus one, from 1, no padding, sorted by number (`workflow.next_id`). The store takes the id under the brand
lock and creates the record by one rename (submissions, revisions) or one append (exceptions). Projects are named
by a person (a Slug). A reference is written `<brand>/<project>/s<n>`; `models.SUBMISSION_REF` is its pattern.

## Consequences

- Ids match the spec and read well in a terminal; `s10` sorts after `s9` everywhere through `next_id`'s order.
- Cost: ids are unique per clone, not across clones; two people submitting from two branches both make `s3`, and
  git reports an add/add conflict. Documented; the fallback is OQ-P2-05.

## Scope

- `brandos/models.py` (`SubmissionId`, `RevisionId`, `ExceptionId`, `SUBMISSION_REF`)
- `brandos/projects/workflow.py` (`next_id`), `brandos/store.py`

## Supersedes

none
