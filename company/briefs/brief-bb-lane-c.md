# BRIEF: bb-lane-c

_Type: program-workstream. Date: 2026-12-19._

**Spec: `company/specs/spec-phase05-brand-builder.md`** - read it in full, especially Part 2: the ownership map, the
seams lane C guarantees, and lane C's Wave 1 exit criteria. Read ADR-007..011 (accepted) in `company/adr/`,
ADR-001..006, CLAUDE.md, AGENTS.md, company/METHOD.md, `brandos/builder/contracts.py` and `builder/README.md`.

Lane C - palettes and fonts: suggest_palettes in OKLab (deterministic, every pair meets the config contrast floor, CVD distance on all three types, lead clear of every rival; never return a failing palette; say which constraint blocked), palette_changes; the fonts catalogue and suggest_type. Every fonts.yaml entry's licence must be read at its license_source URL by you (fetch the page) with the date read; include only families you verified; prefer a small, correct catalogue (12-20 families) over a large one.

## You own
- `brandos/builder/palettes.py`, `fonts.py`
- `builder/fonts.yaml`
- `tests/test_builder_palettes.py`, `tests/test_builder_fonts.py` (new)

Everything else is read-only. Waist files (models.py, builder/__init__.py, contracts.py, test_bb_waist.py,
test_golden_bb.py, fixtures/bb/**, conftest.py, gate scripts) change only by a CR in company/change-requests/: file it
and stop on that point. Existing tests pass unchanged.

## Done means
Lane C's Wave 1 exit criteria, each proven by a named test; the golden tests your lane alone unblocks pass (tell
the CEO which markers to remove; do not edit test_golden_bb.py). `bash company/run-gates.sh` green. Commit on your
branch; do not merge. Report: commits, criteria -> tests, deviations, worries.
