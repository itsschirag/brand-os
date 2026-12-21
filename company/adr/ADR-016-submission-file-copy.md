# ADR-016: Submitted files are checked, copied and hashed into <company root>/.brandos-tmp/ outside the lock and published by one rename under it

Status: accepted (CEO, 2026-12-21)
Date: 2026-12-21

## Context

FR-P2-06 allows 20 files of 25 MB per revision: up to 500 MB of copying. The brand lock also serialises every
brand approval, so copying under it would block a person's `brandos approve` for minutes. The files come from an
agent (`submit_work`) or a person: links (at the file or at any folder above it), hard links to files the agent
may not publish, FIFOs (an `open` blocks forever), devices, a file swapped for another between check and open, a
file that grows while read, and two names that differ only in case are all possible. The rival copier follows links
(CEO ruling F7); the spec says submissions take regular files only. A staging folder inside the record tree would
be committed by `git add -A` if a process died, and would be read as a record.

## Decision

`_stage_files` copies each source into a fresh folder under `<company root>/.brandos-tmp/` (same file system as
the brands folder, so the final rename is atomic; outside every record tree), before the lock. For each source:

1. `os.path.realpath(source) == os.path.abspath(source)`: no link at any level of the path;
2. `lstat` shows a regular file with `st_nlink == 1` (no link, hard link, FIFO or device);
3. it is opened with `O_RDONLY | O_NOFOLLOW | O_NONBLOCK`, and `fstat` on the open descriptor must show a regular
   file with the same `st_dev` and `st_ino` as the `lstat` (no swap between check and open);
4. at most `MAX_SUBMISSION_FILE_BYTES + 1` bytes are read and hashed; more is refused, never cut;
5. it is written with `_write_new` under its `FileName`.

Count, size, extension and case-insensitive duplicates are refused before any byte is kept. Under the lock the
store checks people, state and basis, takes the id, writes the records into the staging folder and renames it into
place (`s<n>/` or `s<n>/r<k>/`). On any failure the staging folder is removed; nothing else is touched.
`brandos init` writes `.brandos-tmp/` into the scaffold's `.gitignore`.

## Consequences

- The lock is held for milliseconds; a failed submit leaves no record and no file.
- The sha256 recorded is of the bytes kept, so `validate` can prove a later edit (FR-P2-20).
- `_stage_files` joins `STORE_WRITERS` (CR-13 item 4). A leftover staging folder (a killed process) sits outside
  every record, is ignored by every reader and git, and is reported by `validate` for a person to remove.
- Cost: staging needs space on the repo's disk; a rename across file systems is never attempted (the store refuses
  when `.brandos-tmp` is on another device).

## Scope

- `brandos/store.py` (`_stage_files`, `submit`, `revise`), `brandos/scaffold.py` (`.gitignore`, lane E)
- `brandos/models.py` (`SubmittedFile`, `SUBMISSION_FILE_TYPES`, `MAX_SUBMISSION_FILES`, `MAX_SUBMISSION_FILE_BYTES`)

## Supersedes

none
