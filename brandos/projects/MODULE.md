# MODULE: projects (Phase 2: projects, submissions, memory, exceptions)

| What | Where |
|---|---|
| Spec | `company/specs/shipped/spec-phase2-projects.md` (Part 1 FR-P2-01..21, BR-P2-01..07; Part 2 waist, lanes, waves) |
| Brief | `company/briefs/brief-p2-waist.md`; lane briefs `brief-p2-lane-a..e.md` (CEO writes them) |
| Decisions | ADR-012 (layout), 013 (append-only), 014 (derived state), 015 (ids, clone merges), 016 (file copy), 017 (one kernel entry on a named revision, who may act), 018 (basis and staleness), 019 (references), 020 (exceptions), 021 (this package), 022 (stored review), 023 (connector surface), 024 (who may manage) |
| Contracts | `brandos/models.py` (persisted shapes, "Phase 2" section), `brandos/projects/contracts.py` (transition table, who may act and manage, staleness fields, DTOs; frozen) |
| Built in the waist | `policy.py` (`person_of`, `may_manage`, `exception_problem`, `check_exception`, `visible_projects`, `decision_problem`), `patterns.py` (`merge_patterns`); integrator-owned, frozen, lanes consume them |
| Owned surfaces | pure functions only: `workflow.py` (lane A), `exceptions.py`, `checks.py` (lane B), `references.py`, `record.py`, `brief.py` (lane C) |
| Registrations | none: the kernel calls `workflow`, `policy` and `patterns`; `review.py` calls `exceptions`, `patterns`, `references`, `policy`; `service.py` calls the rest |

## What lives here
- Pure functions over `brandos.models`: no file, no store, no connector, no proposal, no decision. Imports only the
  allow-table in `tests/test_p2_waist.py` (the builder's, ADR-011), pinned with planted violations.
- `contracts.py` holds the submission state machine as data (`TRANSITIONS`, `START_STATE`, `OUTCOMES`), who may
  act (`DECIDER_ROLES`, `WITHDRAW_BY`, `SUBMIT_BY`) and manage (`MANAGE_BY`), `STALE_FIELDS`, reference limits and
  the DTOs `SourcedPattern`, `Applied`, `Picked`, `SubmissionSummary`, `Staleness`. A status or role written as a string
  literal elsewhere fails review; `store.py` names none (`test_store_names_no_role`).
- Every lane stub raises `NotImplementedError("lane X: ...")`; the lane that owns the module replaces it and keeps
  the signature pinned by `tests/test_p2_waist.py::test_p2_seam_signatures`. No lane module calls another lane's
  module; a lane's tests stand in for another lane's function with its documented behaviour.

## Seams
- Upstream: records come from `Store` readers (lane A) as models; `today` is passed in (the store's `Store.today()`
  is the one clock). Brand patterns arrive as `SourcedPattern` (holder from `Store.pattern_owner`).
- Downstream: `workflow` raises `BrandError` with a reason a person can read; the kernel shows it unchanged.
  `exceptions.apply_exceptions` returns every finding it was given, in order (none dropped), and never applies an
  exception `policy.exception_problem` refuses. `references.pick_references` keeps a project pattern's references
  in its project, drops projects the person may not see (scoped by brand) and withholds a doubled memory entry. `record.stored_review`
  returns a `StoredReview` the kernel stores as is. `brief_html` is self-contained (no `://` but the SVG namespace,
  no script).

## Changelog notes
- 2026-12-21 architect (p2-waist): package created with contracts and stubs (CR-13).
- 2026-12-21 architect (p2-waist, audit HALT): `access.py` folded into `policy.py`; `policy.py` and
  `patterns.merge_patterns` built in the waist; `MANAGE_BY`, `SUBMIT_BY`, `Applied` added.
- 2026-12-21 architect (p2-waist, second audit): `policy.decision_problem`, brand-scoped `visible_projects`,
  `Picked`; memory duplicates fail closed.
