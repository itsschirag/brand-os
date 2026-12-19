# BRIEF: bb-lane-d

_Type: program-workstream. Date: 2026-12-19._

**Spec: `company/specs/spec-phase05-brand-builder.md`** - read it in full, especially Part 2: the ownership map, the
seams lane D guarantees, and lane D's Wave 1 exit criteria. Read ADR-007..011 (accepted) in `company/adr/`,
ADR-001..006, CLAUDE.md, AGENTS.md, company/METHOD.md, `brandos/builder/contracts.py` and `builder/README.md`.

Lane D - logo, rivals, starter patterns, book: logo_brief, check_logo on bytes (non-brand fills and strokes, three versions, size and clear space; safe on hostile SVG: entity expansion, huge input), rival warnings, starter_patterns valid against the given core, book_html self-contained and escaped, pending proposals listed apart.

## You own
- `brandos/builder/logo.py`, `rivals.py`, `starter.py`, `book.py`
- `tests/test_builder_logo.py`, `tests/test_builder_book.py` (new)

Everything else is read-only. Waist files (models.py, builder/__init__.py, contracts.py, test_bb_waist.py,
test_golden_bb.py, fixtures/bb/**, conftest.py, gate scripts) change only by a CR in company/change-requests/: file it
and stop on that point. Existing tests pass unchanged.

## Done means
Lane D's Wave 1 exit criteria, each proven by a named test; the golden tests your lane alone unblocks pass (tell
the CEO which markers to remove; do not edit test_golden_bb.py). `bash company/run-gates.sh` green. Commit on your
branch; do not merge. Report: commits, criteria -> tests, deviations, worries.
