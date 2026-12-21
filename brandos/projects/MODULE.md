# MODULE: projects (Phase 2: projects, submissions, memory, exceptions)

| What | Where |
|---|---|
| Spec | `company/specs/spec-phase2-projects.md` (Part 1 FR-P2-01..21, BR-P2-01..07; Part 2 waist, lanes, waves) |
| Brief | `company/briefs/brief-p2-waist.md`; lane briefs `brief-p2-lane-a..e.md` (CEO writes them) |
| Decisions | ADR-012 (layout), 013 (append-only), 014 (derived state), 015 (ids), 016 (file copy), 017 (one kernel entry and who may act), 018 (basis and staleness), 019 (references), 020 (exceptions), 021 (this package), 022 (stored review), 023 (connector surface) |
| Contracts | `brandos/models.py` (persisted shapes, "Phase 2" section), `brandos/projects/contracts.py` (transition table, decider roles, staleness fields, DTOs; frozen) |
| Owned surfaces | pure functions only: `workflow.py` (lane A), `exceptions.py`, `access.py`, `checks.py` (lane B), `patterns.py`, `references.py`, `record.py`, `brief.py` (lane C) |
| Registrations | none: the kernel calls `workflow` and `exceptions.check_exception`; `review.py` calls `exceptions`, `patterns`, `references`; `service.py` calls the rest |

## What lives here
- Pure functions over `brandos.models`: no file, no store, no connector, no proposal, no decision. Imports only the
  allow-table in `tests/test_p2_waist.py` (the builder's, ADR-011), pinned with planted violations.
- `contracts.py` holds the submission state machine as data (`TRANSITIONS`, `START_STATE`, `OUTCOMES`), who may
  act (`DECIDER_ROLES`, `WITHDRAW_BY`), `STALE_FIELDS`, reference limits and the DTOs `SourcedPattern`,
  `SubmissionSummary`, `Staleness`. A status or role written as a string literal elsewhere fails review.
- Every stub raises `NotImplementedError("lane X: ...")`; the lane that owns the module replaces it and keeps the
  signature pinned by `tests/test_p2_waist.py::test_p2_seam_signatures`.

## Seams
- Upstream: records come from `Store` readers (lane A) as models; `today` is passed in (the store's `Store.today()`
  is the one clock). Brand patterns arrive as `SourcedPattern` (holder from `Store.pattern_owner`).
- Downstream: `workflow` raises `BrandError` with a reason a person can read; the kernel shows it unchanged.
  `exceptions.apply_exceptions` returns every finding it was given, in order (none dropped). `record.stored_review`
  returns a `StoredReview` the kernel stores as is. `brief_html` is self-contained (no `://` but the SVG namespace,
  no script).

## Changelog notes
- 2026-12-21 architect (p2-waist): package created with contracts and stubs (CR-13).
