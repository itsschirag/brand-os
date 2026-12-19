# CR-4: wave1-lane-c

_Requesting agent/task: developer, wave1-lane-c. Date: 2026-12-19._
_Status: APPROVED_

## Frozen surface affected
- `tests/test_waist.py` (registry entry `tests/test_waist.py`): one test replaced, nothing else.

## Why (cite the requirement)
FR-P0-08, ADR-004, spec Part 2 lane C exit: "`test_store_refuses_a_sub_brand_until_resolution_lands` is replaced by
CR with its resolved counterpart". Lane C lands resolution, so `Store.core()` now reads a sub-brand as its parent
overlaid with itself instead of refusing it; the old test asserts the pre-resolution refusal and goes red on
`task/wave1-lane-c` by design (the only red test on the branch).

## Exact proposed change
In `tests/test_waist.py`, delete the whole function `test_store_refuses_a_sub_brand_until_resolution_lands` (from its
`def` line to the blank lines before `def test_sub_brand_file_holds_only_what_differs`) and put this in its place.
It uses only names the file already imports (`yaml`, `pytest`, `Core`, `SubBrand`, `BrandRef`, `Store`,
`BrandError`, `SAMPLE`); no import changes.

```python
def test_store_resolves_a_sub_brand_and_leaves_its_file_partial(tmp_path):
    """FR-P0-08, ADR-004: a core.yaml with extends reads as its parent overlaid with itself, as a Core that names
    its parent; own() gives the stored SubBrand; the file on disk is untouched. An unknown parent is named.
    Replaces test_store_refuses_a_sub_brand_until_resolution_lands (CR-4)."""
    brands = tmp_path / "brands"
    (brands / "sample").mkdir(parents=True)
    (brands / "sample" / "core.yaml").write_text(SAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
    (brands / "kids").mkdir()
    text = yaml.safe_dump({"schema_version": 1, "id": "kids", "name": "Kids", "version": "0.1", "extends": "sample"})
    (brands / "kids" / "core.yaml").write_text(text, encoding="utf-8")
    store = Store(brands=brands)
    parent, kids = store.core("sample"), store.core("kids")
    assert isinstance(kids, Core) and kids.extends == "sample" and (kids.id, kids.name, kids.version) == ("kids", "Kids", "0.1")
    assert kids.colors == parent.colors and kids.strategy == parent.strategy and kids.pairs == parent.pairs
    assert isinstance(store.own("kids"), SubBrand) and store.own("kids").colors == {}
    assert store.lineage("kids") == [BrandRef(id="kids", version="0.1"), BrandRef(id="sample", version=parent.version)]
    assert (brands / "kids" / "core.yaml").read_text(encoding="utf-8") == text
    (brands / "orphan").mkdir()
    (brands / "orphan" / "core.yaml").write_text(yaml.safe_dump(
        {"schema_version": 1, "id": "orphan", "name": "Orphan", "version": "0.1", "extends": "nobody"}), encoding="utf-8")
    with pytest.raises(BrandError, match="'orphan' extends 'nobody'"):
        store.core("orphan")
```

What it pins: the resolved view is a `Core` naming its parent with the child's identity; inherited sections equal
the parent's; `own()` is the stored `SubBrand` with no inherited key; `lineage()` is child first; the child's file is
byte-identical after reading; an unknown parent is a BrandError naming both brands. It fails on main (main refuses
the file) and on any regression that writes or misreads the child.

Verified: the swapped file run against `task/wave1-lane-c` gives 53 passed, 2 xfailed (the two lane A/D
`test_every_check_call_passes_config` xfails).

## Blast radius
`tests/test_waist.py` only. No lane reads this test. After the swap, lanes A and B rebase as usual; gate `tests`
re-runs. Lane C's branch goes fully green with the swap and red without it.

## Owner sign-off needed?
no - a test of a stub is replaced by the test of the behaviour the spec asks for; no invariant is weakened (the
write-side invariant is covered in `tests/test_inherit.py`).

## Workaround if rejected
None that keeps the ladder green: the old test asserts behaviour FR-P0-08 removes. Lane C would stay red on that
one test until the CEO decides.

---
_CEO decision and remarks:_ Approved 2026-12-19 by the CEO; applied as written.

## Amendment 1 (CEO, 2026-12-19, Wave 1 integration)
- `tests/test_golden_phase0.py` (frozen, integrator-owned): markers removed from the 5 golden tests that lanes A+B+C make pass (company root, settings and people, sub-brand read, sub-brand writes, review with resolved view and settings). 4 remain, all lane D.
- `tests/test_config.py` (lane B, merged): two assertions updated to the behaviour the CEO asked lane C for (one load_config call per review via Store.pinned; clash message names folders).
