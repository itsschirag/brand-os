# ADR-012: Phase 2 records live in the brand's own folder, one folder per project, submission and revision

Status: accepted (CEO, 2026-12-21)
Date: 2026-12-21

## Context

FR-P2-01, FR-P2-06, FR-P2-15 and FR-P2-17 add projects, project history, project patterns, exceptions,
submissions with revisions and their files, submission decisions and a memory index. They must sit in the company's
own repo (BR-P2-06), be readable in a git diff, survive a crash mid-write, and stay out of the brand records a
person approves (`core.yaml`, `decisions.yaml`). PLAN section 3 already draws `memory/` and `projects/` in the brand
folder, and Phase 0 reserved `projects/` (FR-P0-07). Sub-brands hold their own projects (PLAN section 3).

## Decision

Under the folder of the brand that holds the project (a sub-brand's own folder, never its parent's):
`projects/<project>/project.yaml`, `history.yaml`, optional `patterns.yaml`, `exceptions.yaml`;
`projects/<project>/submissions/s<n>/submission.yaml`, `decisions.yaml`, and `s<n>/r<k>/revision.yaml` with the
revision's files beside it; and `memory/index.yaml` for the brand. A record's id equals its folder name. No link
is followed anywhere below the brand folder (the store's `_inside`, ADR-009). Folders whose names start with `.`
are the store's own (staging, ADR-016) and are never read as records.

## Consequences

- Each revision is self-contained: its files and the review that judged them sit together and are never changed.
- A git diff of one submission touches one folder; memory is one file per brand.
- The registry gains `brands/*/projects/**` and `brands/*/memory/**` (CR-13).
- Cost: binary files in git grow the repo; Git LFS is the company's choice (OQ-P2-03).

## Scope

- `brandos/models.py` (Phase 2 section, the layout comment)
- `brandos/store.py` (Phase 2 readers and writers)
- `brands/*/projects/`, `brands/*/memory/`

## Supersedes

none
