# BRIEF: p2-waist

_Type: program-workstream. Date: 2026-12-21._

**Spec: `company/specs/spec-phase2-projects.md`** - read it in full. Also `docs/PLAN.md` sections 3, 6, 7, 11 and 13,
the shipped specs in `company/specs/shipped/` (Phase 0 and Phase 0.5), ADR-001..011 in `company/adr/`, CLAUDE.md,
AGENTS.md, company/METHOD.md, and how `brandos/store.py` (frozen), `brandos/service.py`, `brandos/review.py`,
`brandos/cli.py` (person commands: `_confirm`, the terminal check) and `brandos/adapters/` work today.

The architect lands the narrow waist for Phase 2 and writes Part 2 of the spec:
- Known hazards (concurrency under the brand lock, append-only records, file copy safety, staleness, sub-brands).
- Models: Project, ProjectPatterns, Submission, Revision, SubmissionDecision, MemoryEntry, Exception, with
  schema_version 1. Store writer signatures and stubs (single writer, brand lock, append-only), service seams, the
  MCP read tools plus `submit_work` (names and signatures), the CLI surface.
- ADRs from ADR-012 for every lasting choice (file layout, ids, append-only format, how references are picked, how an
  exception changes a finding, staleness rule, who may decide).
- Golden-path tests in `tests/test_golden_p2.py`, marked pending, from the spec's Acceptance list.
- Ownership map of disjoint paths per lane, wave plan with hard exit criteria, gate ladder entries (trace-p2,
  golden-p2), frozen-surface delta, and the CRs (CR-13 for models.py and store.py and any other frozen file).
- Answer or sharpen the spec's open questions; do not decide owner policy (OQ-P2-01..03 keep their fallbacks).

No interior implementation beyond stubs that raise NotImplementedError. Never write under `brands/`. Do not change
any existing behaviour: all current tests must still pass.

## You own
- `brandos/models.py` (CR-13 first)
- `brandos/store.py` (seam signatures and stubs only; CR-13)
- `brandos/projects/` (new package: stubs and data models only, if you choose one)
- `tests/test_p2_waist.py` (new)
- `tests/test_golden_p2.py` (new)
- `company/adr/` (new ADRs from ADR-012)
- `company/change-requests/CR-13-p2-waist.md` (new)
- `company/specs/spec-phase2-projects.md` (Part 2, and Part 1 corrections marked as such)

Executed by the architect. Report: the waist, the ownership map, the wave plan, open risks, and gate results.
