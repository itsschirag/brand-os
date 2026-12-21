# CR-14: `checks.check_submission` takes the project

_Status: APPROVED (CEO, 2026-12-21)_

**Surface:** `tests/test_p2_waist.py` (SEAMS), `brandos/projects/checks.py` (stub signature and docstring),
`company/specs/spec-phase2-projects.md` (connector contract line).

**Why:** `policy.decision_problem` needs `project.lead` to judge a withdrawal (FR-P2-12: the submitter or the lead).
`check_submission` had no project, so validate could not flag a withdrawal by a team designer or a brand manager
who is not the lead. Found by lane B and confirmed by the lane B audit (F4). Nothing else in check_submission needs
the project.

**Change:** add a final parameter `project: Project`. The docstring drops a duplicated stray line. No behaviour
outside lane B changes; nothing calls check_submission yet.

**Lane B** merges main and resolves the stub conflict by keeping its implementation with the new parameter.
