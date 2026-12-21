# ADR-015: Submission, revision and exception ids are per-scope sequences taken under the brand lock; a duplicate never stops a read

Status: proposed
Date: 2026-12-21

## Context

The spec names submissions `s<n>` and revisions `r<k>` (FR-P2-06, FR-P2-08) and paths like `acme/spring/s1`
(FR-P2-11). Proposals use zero-padded `p0001`. Two writers on one machine must never take the same id; two clones
of the repo can (OQ-P2-05). When two clones both append to `memory/index.yaml` or `exceptions.yaml`, git can merge
them "keep both" with no conflict, which leaves two entries for one submission or two `e1` entries. The audit of
7f70178 (sequence C) showed a schema rule across entries then makes every read of the brand fail, every review
included.

## Decision

`s<n>` per project, `r<k>` per submission, `e<n>` per project's exceptions: the prefix and the largest number
present plus one, from 1, no padding, sorted by number (`workflow.next_id`). The store takes the id under the brand
lock and creates the record by one rename (submissions, revisions) or one append (exceptions). Projects are named
by a person (a Slug). A submission is written `<brand>/<project>/s<n>` (`models.SUBMISSION_REF`); a revision
`<brand>/<project>/s<n>/r<k>` (`models.REVISION_REF`).

No schema rule spans entries of `MemoryIndex` or `ExceptionLog`. `Store.memory` keeps the first entry for a
(project, submission) and drops the rest; `Store.exception_log` returns every entry and every consumer
(`active_exceptions`, `pick_references`) uses the first entry for an id. `checks.check_memory` and
`checks.check_project` report each later duplicate, and an end without its exception, as an error naming the kept
entry and the fix ("remove the later entry by hand and commit"). Reviews and decisions still run.

## Consequences

- Ids match the spec and read well in a terminal; `s10` sorts after `s9` everywhere through `next_id`'s order.
- A clone merge degrades to a `validate` error with a fix, never an unreadable brand.
- Cost: ids are unique per clone, not across clones; two people submitting from two branches both make `s3`, and
  git reports an add/add conflict on the folder. Documented; the fallback is OQ-P2-05.

## Scope

- `brandos/models.py` (`SubmissionId`, `RevisionId`, `ExceptionId`, `SUBMISSION_REF`, `REVISION_REF`,
  `MemoryIndex`, `ExceptionLog`)
- `brandos/projects/workflow.py` (`next_id`), `brandos/projects/checks.py`, `brandos/store.py`

## Supersedes

none
