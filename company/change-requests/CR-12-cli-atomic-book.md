# CR-12: cli-atomic-book

_Requesting agent/task: developer, bb-lane-e. Date: 2026-12-20._
_Status: REJECTED_

## Frozen surface affected
`company/checks/single_writer.py`, the `ALLOW` entry for `brandos/cli.py` (registry entry "Gate and allow-table for
the single writer (BR-P0-04, ADR-006)").

## Why (cite the requirement)
CEO ruling on the lane E audit, finding 1 (MEDIUM): `brandos book --out` must "write to a temp file in the same
folder, then rename it into place" (FR-BB-10). `cli.py` may today use only `open:w`. The rename is `os.replace` and
the clean-up of a failed write is `os.unlink`; the gate flags both (and `Path.replace`), so the ruling cannot be met
without this entry. The other parts of the ruling (refuse the brands folder, a link, a folder, an existing file
without `--force`) need no gate change and are done.

## Exact proposed change
```diff
-    "brandos/cli.py": {"open:w"},                                                # brandos studio report --html FILE
+    "brandos/cli.py": {"open:w", "os.replace", "os.unlink", "unlink"},          # report --html FILE; book --out FILE (temp, then rename)
```
The gate reports `os.unlink(...)` twice, as `os.unlink` and as the method name `unlink`, so both idioms are listed.
Both calls are in `cli._book` only: `os.replace(temp, target)` and `os.unlink(temp)` in its `finally`. `target` has
passed `_book_target` (never inside a brands folder, never a link or a folder); `temp` is
`.<name>.<pid>.tmp` beside it.

## Blast radius
- Gate `single-writer`: red on `task/bb-lane-e` until this entry lands, with exactly these offenders (run of
  2026-12-20): `cli.py:745 os.replace`, `cli.py:748 os.unlink`, `cli.py:748 unlink`. No other module changes.
- `tests/test_gates.py::test_both_gates_green_on_the_real_tree` runs the same gate and is red for the same reason;
  it goes green with the entry, unchanged.
- `tests/test_gates.py`: its planted cli.py violation is `open(path, 'a')`, still red after the change.
- ADR-006: the single writer of brand files is unchanged; `cli.py` still writes no brand file (the target is
  refused inside every brands folder, tested in `tests/test_cli_builder.py`).

## Owner sign-off needed?
no - an allow-table entry for a person's own output file outside the brand records.

## Workaround if rejected
`book --out` writes with `open(target, "w")` after the same refusals: a crash mid-write leaves a partial book.

---
_CEO decision and remarks:_
REJECTED (CEO, 2026-12-20): os.replace and unlink in cli.py are what the single-writer gate watches. Fallback used: after every refusal, a plain `open(target, "w")` with the link check repeated just before opening; no temp file, no rename.
