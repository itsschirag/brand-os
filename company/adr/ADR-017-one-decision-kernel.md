# ADR-017: One kernel entry takes every submission transition, from a table, and enforces who may act

Status: proposed
Date: 2026-12-21

## Context

FR-P2-09 to FR-P2-12 define five states, four person actions and a revision, plus who may take each. A CLI that
checks roles and states itself leaves every other caller (a later HTTP API, a script, a test) free to skip them
("server-side enforcement is the enforcement", EXTENDING.md). Separate approve, reject and withdraw functions would
each re-implement the state check.

## Decision

The states and transitions are data in `brandos/projects/contracts.py` (`TRANSITIONS`, `START_STATE`,
`OUTCOMES`, `DECIDER_ROLES`, `WITHDRAW_BY`). `Store.decide_submission(..., action, ...)` is the only writer of
submission decisions for every action; `Store.revise` is the only path for a revision. Under the brand lock both
call `workflow.after` (refuses any pair not in the table) and `workflow.may_act` (deciders hold a role in
`DECIDER_ROLES` and are not the submitter; withdraw is the submitter or the lead; revise is the lead or a team
member). The CLI adds only the terminal and the typed path. A new action is a table entry plus a CR, never a new
writer.

## Consequences

- The golden test checks the generated complement of the table against the real kernel (every pair not listed is
  refused and changes no byte).
- `decide_submission` is person-only: named only in `store.py` and `cli.py`, reached by no MCP tool
  (`tests/test_p2_waist.py`).
- Cost: `--as` is self-declared before logins (BR-P2-01); the role check stops accidents, not fraud.

## Scope

- `brandos/projects/contracts.py`, `brandos/projects/workflow.py`
- `brandos/store.py` (`decide_submission`, `revise`, `submit`)
- `brandos/cli.py` (the `submission` person commands)

## Supersedes

none
