# BRIEF: wave2-lane-d

_Type: program-workstream. Date: 2026-12-19._

**Spec: `company/specs/spec-wave1-phase0.md`** - read it in full, especially FR-P0-05, 10, 11, 12, 13, 14, BR-P0-01, 02,
and Part 2: ownership map, "D guarantees", the Wave 2 lane D exit criteria. Read the ADRs in `company/adr/`
(all accepted), CLAUDE.md, AGENTS.md, company/METHOD.md, `brandos/adapters/MODULE.md`.

Lane D - command line: `brandos init`, `brandos brand new [--extends]`, `brandos review` (md and json, exit 1 on a
code error, same result as MCP review_design via service.py/review.py), `brandos migrate`, `brandos validate` with no
brand reading company.yaml. Lanes A, B, C are on main: call `brandos.service`, `brandos.review`, `Store.new(extends=)`,
`Store.new_company`, `Store.migrate`, `Store.company()`, `Store.config`. Never import `brandos.adapters` or
`brandos.server` (importing them without mcp exits the process).

Carry-ins from Wave 1 audits (part of done):
- `validate` loads rules (`store.rules()`), so an unknown id in `rules.off` fails loudly.
- Every check call in cli.py passes `store.config`; then remove the `"brandos/cli.py": "lane D"` entry from
  CONFIG_OFFENDERS in `tests/test_waist.py` (authorised one-line edit to a frozen file; note it in your report).
- Studio `_art_flags` in `brandos/studio/engine.py` drops flags for switched-off rules (`work-with-tradition-makers`),
  with a test.
- Golden tests: the 4 remaining `@pending(..., "D")` tests in `tests/test_golden_phase0.py` must pass; remove their
  markers (authorised edit to a frozen, integrator-owned file; markers only).

## You own
- `brandos/cli.py`
- `brandos/scaffold.py` (new)
- `brandos/studio/engine.py` (`_art_flags` only)
- `tests/test_cli.py` (new)
- `tests/test_waist.py` (the one CONFIG_OFFENDERS line only)
- `tests/test_golden_phase0.py` (the 4 lane D `@pending` markers only)

Everything else is read-only. Any other waist change needs a CR in company/change-requests/: file it and stop.
Never run `brandos approve/reject/rollback` on real brands; never edit brands/** records.

## Done means
Lane D exit criteria in the spec, each proven by a named test. Single-writer gate green with scaffold.py limited to
`write_text` and `mkdir`. `bash company/run-gates.sh` green. Commit on your branch; do not merge. Report: commits,
criteria -> tests, anything not done.
