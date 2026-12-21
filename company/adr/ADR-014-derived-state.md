# ADR-014: Mutable state is derived from append-only records, journal first

Status: accepted (CEO, 2026-12-21)
Date: 2026-12-21

## Context

A project has a current record (FR-P2-01) that changes (FR-P2-05); a submission has a state (FR-P2-09); a final
decision adds a memory entry (FR-P2-15). Storing each as a second, separately written fact lets them drift, and a
crash between two writes leaves them disagreeing. The brand kernel already treats the decision as the journal entry
and core.yaml as its result (ADR-008). The second audit of the waist (sequence F) showed that a repair which trusts
every recorded decision turns a hand-written self-approval into memory, and from there into every later review.

## Decision

- `project.yaml` is a copy of the record in the last `history.yaml` entry. The entry is appended first, then
  project.yaml written; a reader finding them different trusts the history and `validate` reports it.
- A submission's state is never stored. It is folded from its revisions and decisions with
  `contracts.TRANSITIONS` (`workflow.state_of`).
- A decision is appended to `s<n>/decisions.yaml` first, then its memory entry to `memory/index.yaml`. Before each
  new decision the kernel appends any memory entry missing for an earlier final decision, but only for a decision
  `policy.decision_problem` passes (the decider is in company.yaml, recorded a decider role, and made neither the
  submission nor any revision of it). Any other decision is never repaired into memory; `validate` reports it as an
  error. A missing entry for a decision that passes is a `validate` warning.

## Consequences

- No status field can disagree with the record of what happened.
- An interrupted write is repaired by the next write, never by rewriting a past entry.
- The repair cannot launder a decision the kernel itself would have refused.
- Cost: listing submissions reads every submission's decisions (small files; fine to thousands).

## Scope

- `brandos/store.py` (`change_project`, `decide_submission`, readers)
- `brandos/projects/workflow.py` (`state_of`)
- `brandos/projects/checks.py`, `brandos/projects/policy.py` (`decision_problem`)

## Supersedes

none
