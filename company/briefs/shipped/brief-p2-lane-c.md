# BRIEF: p2-lane-c

_Type: program-workstream. Date: 2026-12-21. Wave 1 of Phase 2._

**Spec: `company/specs/spec-phase2-projects.md`** - read it in full, both parts. Your lane is **C, review and brief**. Your exit
criteria are the "C exits when" paragraph under "Wave plan and hard exit criteria"; your guarantees are the "C
guarantees" line under "Ownership map". Also read ADR-012..024 (accepted), CR-13, `brandos/projects/MODULE.md`,
CLAUDE.md, AGENTS.md, company/METHOD.md. The waist (models.py, contracts.py, policy.py, patterns.py, the stubs and
their docstrings, tests/test_p2_waist.py, tests/test_golden_p2.py) is the contract: frozen, read-only to you.

Prove your exit on your own branch with your own tests, against the waist only. Do not depend on another lane's
merge. Golden tests stay @pending; you may run them with --runxfail for information.

## You own
- `brandos/review.py`
- `brandos/projects/references.py`, `brandos/projects/record.py`, `brandos/projects/brief.py`
- `tests/test_projects_review.py`, `tests/test_projects_brief.py` (new)

Executed by one developer. Never write under brands/. Never run brandos approve/reject/rollback. Keep
company/state/adherence.log (commit it, never reset it). Report: each exit criterion with the test that proves it,
the mutant results for your lane, gate results, and anything in the waist that blocked you (report it, do not
change the waist).
