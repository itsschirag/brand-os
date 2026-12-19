# CR-5: adr005-contrast-floor

_Requesting agent/task: wave1-lane-b developer, on the CEO's audit instruction. Date: 2026-12-19._
_Status: APPROVED_

## Frozen surface affected
`company/adr/ADR-005-config-seam.md` (accepted ADR; edits are hook-blocked by `guard_frozen.py`).

## Why (cite the requirement)
FR-P0-03 (thresholds in brandos.toml), BR-P0-02. The CEO ruled after the lane B audit that contrast thresholds may
be raised but never set below WCAG 2.2 AA, and asked for the ruling to be recorded in ADR-005 as a CEO decision.
Lane B cannot edit an accepted ADR, so this CR carries the text. The behaviour is already in `brandos/config.py`
on `task/wave1-lane-b` and is tested in `tests/test_config.py`.

## Exact proposed change
Insert this section in `company/adr/ADR-005-config-seam.md` directly above `## Consequences`. Alternatively, if
accepted ADRs must stay byte-stable, put it in a superseding ADR-007:

```markdown
## CEO decision (2026-12-19, after the lane B audit)

Contrast thresholds in brandos.toml may be raised but never set below the WCAG 2.2 AA defaults (text 4.5,
large_text 3.0, ui 3.0); a lower value is a BrandError naming the file, the key and the minimum. CVD and rival
distances only need to be finite and greater than 0. brandos.toml is validated strictly (no true for a number, no
"7" for 7.0; true/false, nan and inf are refused by name). Enforced in `config.load_config`; `Config` in models.py
keeps its wider bounds (contrast 1 to 21, distances 0 to 100), so a Config built in code is not subject to the floor.
```

## Blast radius
Documentation only. No code or gate reads ADR text. No lane needs to rebase. The behaviour lives in `brandos/config.py`
(lane B), and the tests are in `tests/test_config.py`.

## Owner sign-off needed?
no. This is a CEO ruling on a check threshold policy. It does not change money, data, schema or versioning.

## Workaround if rejected
The behaviour stays in config.py and is documented in its docstrings and in the lane B report. The ADR just would
not mention it.

---
_CEO decision and remarks:_
Approved 2026-12-19 by the CEO; applied to ADR-005 as written.
