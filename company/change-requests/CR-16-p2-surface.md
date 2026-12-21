# CR-16: Phase 2 surface - 42 tools, submit_work a writer, version 0.5.0

_Requesting: CEO for lane E (p2-lane-e). Date: 2026-12-21._
_Status: APPROVED (CEO, 2026-12-21)_

## Frozen surfaces affected
1. `tests/test_fixes.py`, `test_server_tools_in_process`: `len(tools) == 36` becomes `len(tools) == 42`, and
   `submit_work` joins `writes`. Nothing else in the file changes.
2. `.claude-plugin/plugin.json`: version 0.4.0 becomes 0.5.0 (as CR-8 did
   for 0.4.0).
3. `brandos/server.py` only if the tool list is declared there (FR-P2-14 names the six new tools).

## Why
Spec `spec-phase2-projects.md`, "E exits when": 42 tools of the golden `ALL_TOOLS` set; only `propose_change`,
`propose_changes`, `submit_work` and the studio writers are WRITE; versions agree at 0.5.0, plugin.json via CR.

## Guard
The read-only hint assertion stays: every tool not in `writes` must be read-only. No person-only operation becomes
reachable (tests/test_p2_waist.py negative space).
