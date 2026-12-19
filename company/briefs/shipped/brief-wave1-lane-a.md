# BRIEF: wave1-lane-a

_Type: program-workstream. Date: 2026-12-19._

**Spec: `company/specs/spec-wave1-phase0.md`** - read it in full, especially Part 2 (ownership map, seams each
lane guarantees, Wave 1 exit criteria for your lane). Read the ADRs in `company/adr/` (all accepted), CLAUDE.md,
AGENTS.md and company/METHOD.md.

Lane A - adapters and packaging: core/MCP split, optional [mcp] extra, service.py, launcher, plugin, lineage on MCP outputs, wheel install without -e (FR-P0-01, 02, 10 MCP side).

## You own
- `brandos/adapters/**` (new)
- `brandos/server.py` (frozen: file CR-3 before your first commit to it)
- `brandos/service.py` (new)
- `brandos/home.py`
- `pyproject.toml`
- `scripts/brandos-mcp`
- `.claude-plugin/**` (frozen: CR-3)
- `tests/test_adapters.py` (new)
- `company/change-requests/CR-3-wave1-lane-a.md` (new)

Everything else is read-only. A waist change (models.py, errors.py, test_waist.py, test_golden_phase0.py,
test_gates.py, conftest.py, gate scripts) needs a CR in company/change-requests/: file it and stop on that point.
The 127 old tests (test_brandos.py, test_fixes.py, test_studio.py) must pass unchanged.

## Done means
Your lane's Wave 1 exit criteria in the spec, each proven by a test you name in your report. `bash company/run-gates.sh`
green in your worktree. Commit on your branch; do not merge. Report: commits, criteria -> tests, anything you could
not do, and any golden-test marker you believe the CEO can now remove.
