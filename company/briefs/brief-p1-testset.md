# BRIEF: p1-testset

_Type: feature. Date: 2026-12-20._

**Spec: `company/specs/spec-phase1-test-set.md`.** Read it in full.

Also read:
- docs/PLAN.md, Phase 1 and section 8b;
- `brandos/review.py`, `brandos/store.py` (change sets, person-only writers, start_patterns) and `brandos/scaffold.py`;
- tests/test_golden_bb.py, which shows how to build a company repo through Store methods only;
- CLAUDE.md, AGENTS.md and company/METHOD.md.

## You own
- `testset/**` (new)
- `scripts/run_testset.py` (new)
- `tests/test_testset.py` (new)

Everything else is read-only. A Brand OS defect that the set exposes is reported to the CEO, not fixed here.

## Done means
- The spec's FRs and acceptance are met, each proven by a named test or a script run shown in the report.
- Every expectation was written from the sample's intent before running (BR-T1-01).
- Report mismatches you investigated and what you concluded.
- `bash company/run-gates.sh` is green.
- Commit on your branch. Do not merge.
