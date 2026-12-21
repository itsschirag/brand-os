# ADR-016: Submitted files are copied and hashed outside the lock and published by one rename under it

Status: proposed
Date: 2026-12-21

## Context

FR-P2-06 allows 20 files of 25 MB per revision: up to 500 MB of copying. The brand lock also serialises every
brand approval, so copying under it would block a person's `brandos approve` for minutes. The files come from an
agent (`submit_work`) or a person: links, FIFOs (an `open` blocks forever), devices, names with folders, a file
that grows while read, and two names that differ only in case are all possible. The rival copier follows links
(CEO ruling F7); the spec says submissions take regular files only.

## Decision

`_stage_files` copies each source into a fresh `.staging-*` folder inside the project's `submissions/` folder,
before the lock: `lstat` must show a regular file (no link, FIFO or device), opened with `O_NOFOLLOW | O_NONBLOCK`,
read at most `MAX_SUBMISSION_FILE_BYTES + 1` bytes, hashed from the bytes read, written with `_write_new` under its
`FileName`. Count, size, extension and case-insensitive duplicates are refused before any byte is kept. Under the
lock the store checks people, state and basis, takes the id, writes the records into the staging folder and renames
it into place (`s<n>/` or `s<n>/r<k>/`). On any failure the staging folder is removed; nothing else is touched.

## Consequences

- The lock is held for milliseconds; a failed submit leaves no record and no file.
- The sha256 recorded is of the bytes kept, so `validate` can prove a later edit (FR-P2-20).
- `_stage_files` joins `STORE_WRITERS` (CR-13 item 4). A leftover `.staging-*` (a killed process) is ignored by
  readers and reported by `validate`.
- Cost: staging needs space on the repo's disk; a rename across file systems is never attempted.

## Scope

- `brandos/store.py` (`_stage_files`, `submit`, `revise`)
- `brandos/models.py` (`SubmittedFile`, `SUBMISSION_FILE_TYPES`, `MAX_SUBMISSION_FILES`, `MAX_SUBMISSION_FILE_BYTES`)

## Supersedes

none
