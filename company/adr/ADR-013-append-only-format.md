# ADR-013: Append-only records are a YAML mapping whose last key is an entries list, appended as text

Status: accepted (CEO, 2026-12-21)
Date: 2026-12-21

## Context

BR-P2-02: submissions, decisions, memory and history are append-only; nothing rewrites a past entry. The brand's
`decisions.yaml` today is re-dumped whole on every append (`_append_decision`), so "append-only" there is a
promise, not a property: one dump change rewrites every old byte. FR-P2-21 also needs `schema_version` on every
new format, which a bare list cannot carry.

## Decision

`history.yaml`, `exceptions.yaml`, `s<n>/decisions.yaml` and `memory/index.yaml` are a mapping
`schema_version: 1` then `entries:` as the last key, a block list. The file is created with its first entry (never
empty). The store appends by writing the old text followed by `_dump([entry.model_dump(exclude_none=True)])` in one
atomic replace (`_append_entry`, under the brand lock), after validating the whole new text against the file's
model. So the old bytes are always a byte prefix of the new bytes. `submission.yaml` and `revision.yaml` are written
once with `_write_new` and never again.

## Consequences

- "Append-only" is testable: `tests/test_p2_waist.py` proves the format keeps the prefix for every log model;
  golden tests check the prefix after real decisions.
- A hand edit of an earlier entry is not detected by the format (no hash chain): the check is against accidents
  (BR-P2-01); `validate` re-validates every entry.
- `_append_entry` joins `STORE_WRITERS` in the single-writer gate (CR-13 item 4).
- Cost: two branches appending to one file conflict in a git merge; see OQ-P2-05.

## Scope

- `brandos/models.py` (`ProjectHistory`, `ExceptionLog`, `SubmissionDecisions`, `MemoryIndex`)
- `brandos/store.py` (`_append_entry` and every Phase 2 writer)

## Supersedes

none
