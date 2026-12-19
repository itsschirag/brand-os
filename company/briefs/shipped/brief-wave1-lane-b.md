# BRIEF: wave1-lane-b

_Type: program-workstream. Date: 2026-12-19._

**Spec: `company/specs/spec-wave1-phase0.md`** - read it in full, especially Part 2 (ownership map, seams each
lane guarantees, Wave 1 exit criteria for your lane). Read the ADRs in `company/adr/` (all accepted), CLAUDE.md,
AGENTS.md and company/METHOD.md.

Lane B - company settings: brandos.toml, company rule folders, company.yaml, thresholds and switched-off rules in every check and in the studio's palette flags (FR-P0-03, 04, 05; BR-P0-02).

## You own
- `brandos/config.py`
- `brandos/checks.py`
- `brandos/studio/engine.py` (whole file for this wave)
- `tests/test_config.py` (new)

Everything else is read-only. A waist change (models.py, errors.py, test_waist.py, test_golden_phase0.py,
test_gates.py, conftest.py, gate scripts) needs a CR in company/change-requests/: file it and stop on that point.
The 127 old tests (test_brandos.py, test_fixes.py, test_studio.py) must pass unchanged.

## Done means
Your lane's Wave 1 exit criteria in the spec, each proven by a test you name in your report. `bash company/run-gates.sh`
green in your worktree. Commit on your branch; do not merge. Report: commits, criteria -> tests, anything you could
not do, and any golden-test marker you believe the CEO can now remove.
