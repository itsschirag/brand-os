# BRIEF: bb-lane-a

_Type: program-workstream. Date: 2026-12-19._

**Spec: `company/specs/spec-phase05-brand-builder.md`** - read it in full, especially Part 2: the ownership map, the
seams lane A guarantees, and lane A's Wave 1 exit criteria. Read ADR-007..011 (accepted) in `company/adr/`,
ADR-001..006, CLAUDE.md, AGENTS.md, company/METHOD.md, `brandos/builder/contracts.py` and `builder/README.md`.

Lane A - the kernel: change sets in store.py by ADR-008 rules 0-11 (propose_changes, approve, reject, resume, rollback, staleness both ways, retired_colors), on main brands and sub-brands; split _with_value so single-path output stays byte-identical (the replay test is the guard); rival, logo and starter-pattern readers and the five person-only writers; logo_files.

## You own
- `brandos/store.py`
- `tests/test_changesets.py` (new)
- `tests/test_brand_assets.py` (new)

Everything else is read-only. Waist files (models.py, builder/__init__.py, contracts.py, test_bb_waist.py,
test_golden_bb.py, fixtures/bb/**, conftest.py, gate scripts) change only by a CR in company/change-requests/: file it
and stop on that point. Existing tests pass unchanged.

## Done means
Lane A's Wave 1 exit criteria, each proven by a named test; the golden tests your lane alone unblocks pass (tell
the CEO which markers to remove; do not edit test_golden_bb.py). `bash company/run-gates.sh` green. Commit on your
branch; do not merge. Report: commits, criteria -> tests, deviations, worries.
