# BRIEF: wave1-lane-c

_Type: program-workstream. Date: 2026-12-19._

**Spec: `company/specs/spec-wave1-phase0.md`** - read it in full, especially Part 2 (ownership map, seams each
lane guarantees, Wave 1 exit criteria for your lane). Read the ADRs in `company/adr/` (all accepted), CLAUDE.md,
AGENTS.md and company/METHOD.md.

Lane C - layout and inheritance (the kernel): company-root discovery, projects folder, sub-brand resolution at read time, own() for every write path, lineage, migrate (FR-P0-06 to 10, 14 store side; BR-P0-03, 04). Other lanes call store.py; keep every signature the waist pinned.

## You own
- `brandos/store.py`
- `brandos/layout.py`
- `brandos/inherit.py`
- `brandos/review.py`
- `tests/test_layout.py` (new)
- `tests/test_inherit.py` (new)

Everything else is read-only. A waist change (models.py, errors.py, test_waist.py, test_golden_phase0.py,
test_gates.py, conftest.py, gate scripts) needs a CR in company/change-requests/: file it and stop on that point.
The 127 old tests (test_brandos.py, test_fixes.py, test_studio.py) must pass unchanged.

## Done means
Your lane's Wave 1 exit criteria in the spec, each proven by a test you name in your report. `bash company/run-gates.sh`
green in your worktree. Commit on your branch; do not merge. Report: commits, criteria -> tests, anything you could
not do, and any golden-test marker you believe the CEO can now remove.
