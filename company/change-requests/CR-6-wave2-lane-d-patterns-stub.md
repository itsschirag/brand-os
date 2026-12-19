# CR-6: wave2-lane-d-patterns-stub

_Requesting agent/task: developer, wave2-lane-d. Date: 2026-12-19._
_Status: APPROVED_

## Frozen surface affected
- `brandos/store.py` (the kernel; lane C's in Wave 1, read-only to lane D in Wave 2; the spec proposes freezing it
  after Wave 2). One new method; no existing line changes, no seam signature changes.
- Follow-on edits in lane D's own paths once approved: `brandos/scaffold.py` (one call), `tests/test_cli.py` (one
  expected file), and removing the last two `@pending` markers in `tests/test_golden_phase0.py`.

## Why (cite the requirement)
FR-P0-11: `brandos init` creates `brands/<id>/` with "core.yaml from the template, patterns.yaml stub, empty
projects/". BR-P0-04 and ADR-006: patterns.yaml is a brand file, written only by store.py. The golden tests
`test_init_then_validate_in_an_empty_folder` and `test_init_writes_brand_files_only_through_the_store` require
`brands/acme/patterns.yaml` to exist and to come from `store._write` / `store._write_new`.

No store method writes a patterns.yaml today: `Store.new` writes core.yaml only, `Store.new_company` company.yaml
only, and `Store.migrate` only rewrites an existing old-version file. `scaffold.py` may not write it (single-writer
gate: `write_text` and `mkdir` only, and the golden test checks the writer). So lane D cannot make FR-P0-11 true in
its own paths. Everything else in lane D is done and green without this CR.

## Exact proposed change
In `brandos/store.py`, insert this method in `class Store` directly before `def own(self, brand: str)`. It uses only
names store.py already has (`Patterns`, `SCHEMA_VERSION`, `_validated`, `_dump`, `_write_new`, `BrandError`, `Path`).

```python
    def new_patterns(self, brand: str) -> Path:
        """Start an empty patterns.yaml for a brand that has none (FR-P0-11, BR-P0-04). A person writes the patterns."""
        record = _validated(Patterns, {"schema_version": SCHEMA_VERSION, "version": "0.1", "patterns": []}, "new patterns")
        path = self._dir(brand) / "patterns.yaml"
        text = "# Patterns for recurring jobs. A person writes them; agents read them with get_patterns.\n" + _dump(record.model_dump())
        if not _write_new(path, text):
            raise BrandError(f"{path} already exists")
        return path
```

Then lane D, in its own paths:
- `brandos/scaffold.py`, in `init()`: `made = [store.new_company(target, company), store.new(brand, name)]` becomes
  `made = [store.new_company(target, company), store.new(brand, name), store.new_patterns(brand)]`.
- `tests/test_cli.py::test_init_lays_out_a_company_repo`: add `"brands/acme/patterns.yaml"` to the expected file set,
  and assert `Store().patterns("acme").patterns == []`.
- `tests/test_golden_phase0.py`: remove `@pending` from `test_init_then_validate_in_an_empty_folder` and
  `test_init_writes_brand_files_only_through_the_store` (markers only; the brief authorises this edit).

Verified: a scratch copy of `task/wave2-lane-d` with exactly the store method and the scaffold line above gives
`pytest --runxfail tests/test_golden_phase0.py`: 9 passed; full suite there 374 passed, with only the three
git-dependent wheel/launcher tests in `tests/test_adapters.py` failing because the scratch copy has no `.git`;
`single_writer.py --root <copy>` green.

## Blast radius
`brandos/store.py` gains one public method; no caller changes, no seam signature changes
(`test_seam_signatures` pins `new`, not this). Readers of patterns.yaml (`Store.patterns`, `review()`,
`service.patterns_view`) already accept an empty `patterns: []` list. Gate `tests` and `single-writer` re-run. No
other lane is active on store.py.

## Owner sign-off needed?
no - it adds a writer inside the single writer; no invariant moves.

## Workaround if rejected
`init` makes no patterns.yaml (patterns.yaml is optional: `Store.patterns` returns None and `review()` works without
one). FR-P0-11's "patterns.yaml stub" stays unmet and the two golden tests keep their `@pending` markers, so the
`golden-p0` gate stays red. The spec or the golden test would have to drop the stub.

---
_CEO decision and remarks:_ Approved 2026-12-19 by the CEO; store.py is integrator-owned since lane C merged; applied as written.
