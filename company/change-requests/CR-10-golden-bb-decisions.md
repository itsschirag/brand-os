# CR-10: align the Phase 0.5 golden tests with the CEO's lane B decisions

_Status: APPROVED (CEO, 2026-12-19). Applied on task/cr10-golden._

## Frozen file changed
- `tests/test_golden_bb.py` (frozen by CR-7).

## Why
The lane B audits showed three golden assertions that contradicted decisions taken during Wave 1:
- **D1:** `strategy.proof` is stored as an `add`. An `AddItem` has no `old`, so only set, remove and replace must carry one.
  The version after a locked strategy set is one major step above the brand's own version, not a hardcoded `2.0`:
  `brandos init` writes `0.1`, so the result is `1.0`.
- **D3 (final form):** every brand's name was typed by a person (`brandos init`, `brandos brand new`, or the template's
  author), so the name step is approved unless an open proposal touches `name`. A fresh brand therefore has the name
  step approved and every other step not started; `next` is still `strategy`.

## Changes
1. `test_a_new_brand_starts_at_strategy`: name approved, other steps not_started, next strategy.
2. `test_strategy_step_is_one_approved_change_set`: `old` required on every change except adds; version is the
   previous major plus one.
3. `test_name_step`: the name step is approved before the rename (typed at init) and after it.
4. `@pending` markers removed from every test lanes A to D satisfy (17 tests). The two lane E tests stay pending.

## Evidence
`pytest -q tests/test_golden_bb.py`: 19 passed, 2 xfailed (lane E). Full ladder green before merge.
