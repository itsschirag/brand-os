# CR-17: init-gitignore-phase0-golden

_Requesting agent/task: developer, p2-lane-e. Date: 2026-12-21._
_Status: APPROVED (CEO, 2026-12-21; applied by the CEO)_

## Frozen surface affected
`tests/test_golden_phase0.py` (registry entry `tests/test_golden_phase0.py`),
`test_init_writes_brand_files_only_through_the_store`, the set of files `brandos init` writes outside the store.

## Why (cite the requirement)
Spec `spec-phase2-projects.md`, "E exits when": "`brandos init` writes `.gitignore` with `.brandos-tmp/`"; Known
hazards ("`brandos init` writes `.brandos-tmp/` into `.gitignore` (lane E)"); ADR-016; CR-13 item 6. Golden
`tests/test_golden_p2.py::test_init_ignores_the_staging_folder` requires it. The Phase 0 golden test pins the exact
set of non-store files `init` writes, so the new `.gitignore` (written by scaffold.py, as the brief allows: "the
`.gitignore` line only") makes it fail. Lane E may not edit that file.

## Exact proposed change
In `tests/test_golden_phase0.py`, `test_init_writes_brand_files_only_through_the_store`:

```diff
-    assert files - by_store == {"brandos.toml", "rules/README.md", ".github/workflows/brand.yml", "CODEOWNERS",
-                                "README.md", "brands/acme/projects/.gitkeep", "brands/acme-kids/projects/.gitkeep"}
+    assert files - by_store == {"brandos.toml", "rules/README.md", ".github/workflows/brand.yml", "CODEOWNERS",
+                                "README.md", ".gitignore", "brands/acme/projects/.gitkeep",
+                                "brands/acme-kids/projects/.gitkeep"}
```

Nothing else in the file changes. The test keeps its claim: brand files and company.yaml come only from the
store's writers; `.gitignore` is not a brand file, so scaffold.py writes it, as it writes README.md.

## Blast radius
Only this test. Lane E's branch `task/p2-lane-e` has the scaffold change; the `tests` gate is red on that one test
until this CR is applied. No other lane reads the file.

## Owner sign-off needed?
no

## Workaround if rejected
None that keeps both tests: writing `.gitignore` through the store's private `_write` would make the Phase 0 test
pass by hiding a non-brand file among the store's writes, which defeats its claim. If rejected, the CEO decides
which requirement gives way (the golden P2 test or the Phase 0 pin).

---
_CEO decision and remarks:_
