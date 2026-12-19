# BRIEF: bb-lane-b

_Type: program-workstream. Date: 2026-12-19._

**Spec: `company/specs/spec-phase05-brand-builder.md`** - read it in full, especially Part 2: the ownership map, the
seams lane B guarantees, and lane B's Wave 1 exit criteria. Read ADR-007..011 (accepted) in `company/adr/`,
ADR-001..006, CLAUDE.md, AGENTS.md, company/METHOD.md, `brandos/builder/contracts.py` and `builder/README.md`.

Lane B - dialogues and text checks: builder_steps, the six dialogue files, check_strategy, check_names (house naming rules in rules/naming.yaml, kind house_rule, no evidence quotes), check_voice, and the *_changes helpers. Every name and the strategy step return the person checks (BR-BB-03).

## You own
- `brandos/builder/steps.py`, `strategy.py`, `names.py`, `voice.py`
- `builder/strategy.yaml`, `name.yaml`, `voice.yaml`, `colors.yaml`, `type.yaml`, `logo.yaml`
- `rules/naming.yaml` (new, house rules only)
- `tests/test_builder_text.py` (new)

Everything else is read-only. Waist files (models.py, builder/__init__.py, contracts.py, test_bb_waist.py,
test_golden_bb.py, fixtures/bb/**, conftest.py, gate scripts) change only by a CR in company/change-requests/: file it
and stop on that point. Existing tests pass unchanged.

## Done means
Lane B's Wave 1 exit criteria, each proven by a named test; the golden tests your lane alone unblocks pass (tell
the CEO which markers to remove; do not edit test_golden_bb.py). `bash company/run-gates.sh` green. Commit on your
branch; do not merge. Report: commits, criteria -> tests, deviations, worries.
