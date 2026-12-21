# CR-11: tool-count-36

_Requesting agent/task: developer, bb-lane-e. Date: 2026-12-20._
_Status: APPROVED_

## Frozen surface affected
`tests/test_fixes.py` (registry entry "BR-P0-03: existing tests pass unchanged through Wave 1"), test
`test_server_tools_in_process`, lines 377-380.

## Why (cite the requirement)
Spec `spec-phase05-brand-builder.md`, Wave 2 exit for lane E: "the MCP server serves 36 tools (24 + the 12 of
FR-BB-14) ... only `propose_change`, `propose_changes` and the studio writers marked WRITE". FR-BB-14 adds 12 tools,
`propose_changes` among them as a writer. The frozen test pins the old surface exactly:
```python
writes = {"propose_change", "studio_start", "studio_claim", "studio_submit", "studio_review", "studio_respond",
          "studio_resolve", "studio_propose"}
assert len(tools) == 24 and writes <= tools.keys()
assert all(tools[n].annotations.read_only_hint is (n not in writes) for n in tools)
```
With lane E's tools it fails twice: 36 != 24, and `propose_changes` is a writer not in `writes`. No lane-E change
can meet the exit criterion and leave this test green; the spec's ownership map did not list this test (only
`tests/test_waist.py` and `tests/test_bb_waist.py`, whose counts are `>= 24` and hold).

## Exact proposed change
In `tests/test_fixes.py::test_server_tools_in_process`:
```diff
             writes = {"propose_change", "studio_start", "studio_claim", "studio_submit", "studio_review", "studio_respond",
-                      "studio_resolve", "studio_propose"}
-            assert len(tools) == 24 and writes <= tools.keys()
+                      "studio_resolve", "studio_propose", "propose_changes"}
+            assert len(tools) == 36 and writes <= tools.keys()
```
The read-only assertion on the next line stays as it is: with `propose_changes` in `writes` it holds for all 36.

## Blast radius
- Only this test. `tests/test_adapters.py::test_wheel_serves_the_tools_over_stdio` (lane E's file) moves to 36 in
  the lane E branch. `tests/test_waist.py` and `tests/test_bb_waist.py` assert `>= 24` and are unchanged.
- Gates: tests. Until it is applied, `tests` is red on `task/bb-lane-e` with exactly this one failure.

## Owner sign-off needed?
no - a test pin follows a planned, spec'd surface change; no invariant moves (the read-only check is kept and
widened to the new writer).

## Workaround if rejected
None that meets the spec: the server would have to serve 24 tools, dropping FR-BB-14.

---
_CEO decision and remarks:_

Approved 2026-12-20 by the CEO. Applied: tests/test_fixes.py lines 377-380 as proposed.
