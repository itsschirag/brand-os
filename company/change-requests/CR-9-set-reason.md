# CR-9: set-reason

_Requesting agent/task: developer, bb-lane-c. Date: 2026-12-19._
_Status: APPROVED (CEO, 2026-12-19)_

## Frozen surface affected
`brandos/models.py` (`SetValue`), registry entry for models.py; read by `brandos/store.py` (lane A, ADR-008 applier).

## Why (cite the requirement)
CEO decision on lane C (2026-12-19): a colour that `palette_changes` sets must not keep its old reason; the new
reason is the palette's "why each colour was placed" (FR-BB-05: "each palette carries ... why each colour was
placed"). `SetValue` has fields `op, path, value, old, evidence` only and the class is `Strict` (extra="forbid"), so
a set cannot carry a reason. A remove plus an add on the same path is refused by `ChangeSet._one_change_per_path`,
and it would also drop the item's status, so there is no compliant way inside lane C.

## Exact proposed change
In `brandos/models.py`, class `SetValue`, add after `value`:
```python
    reason: Text | None = None  # the item's new reason; None keeps the current one. Not allowed on path 'name'.
```
and in a `model_validator(mode="after")`: `if self.reason is not None and self.path == NAME_PATH: raise
ValueError("the name has no reason to set")`.
Store (lane A, ADR-008 rule for set): when `reason` is set, write it to the item's `reason` with the value; status
and role unchanged. Old reason is kept in the stored change for rollback (store fills `old_reason`, or rollback
restores the whole item from history; lane A's choice).

Byte safety (spec hazard 1): default None and change sets are written with `exclude_none=True`, so existing
proposal and decision files are unchanged; `Proposal` untouched. `tests/test_bb_waist.py` round-trip and replay
tests must stay green unchanged.

## Blast radius
- models.py (CEO), store.py applier and rollback (lane A), `palette_changes` (lane C: one line, `reason=c.why`),
  `voice_changes`/`strategy_changes`/`type_changes` may use it too (lanes B, C), approve screen shows it (lane E).
- Gates: models, tests (waist byte tests), seams.

## Owner sign-off needed?
no - additive optional field, no change to stored bytes of existing records.

## Workaround if rejected
`palette_changes` keeps setting values only; stale reasons stay and the approve screen must show them. The lane C
test "no set colour keeps its old reason" is not written.

---
_CEO decision and remarks:_
APPROVED (CEO, 2026-12-19). The models.py change is exactly the one `reason` field on `SetValue` plus its validator
refusing a reason on path `name`. There is no `old_reason` field: a set's old reason is not stored on the change.
Rollback restores whole cores from history, so old reasons come back that way.

## Applied (bb-lane-a, 2026-12-19)
- `brandos/models.py`: `SetValue.reason: Text | None = None` after `value`; `model_validator` `_no_reason_on_name`
  refuses a reason on path `name`. No other model change; no `old_reason`.
- `brandos/store.py` (`_apply_changes`, set branch): a set with a reason writes it to the item's `reason`; status
  and role are kept; a set without one keeps the item's current reason (a sub-brand's first override still takes
  the set's reason, ADR-008 rule 1). A set to the current value is allowed only when it carries a new reason.
- `tests/test_bb_waist.py`: no pin added. `SetValue`'s field list is not pinned there, and the round-trip, fixture
  and replay tests pass unchanged (default None; change sets are written with `exclude_none`).
- Tests: `tests/test_changesets.py` (`test_cr9_*`).
