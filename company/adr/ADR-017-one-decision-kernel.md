# ADR-017: One kernel entry takes every submission transition on a named revision, from a table, and enforces who may act

Status: accepted (CEO, 2026-12-21)
Date: 2026-12-21

## Context

FR-P2-09 to FR-P2-12 define five states, four person actions and a revision, plus who may take each. A CLI that
checks roles and states itself leaves every other caller (a later HTTP API, a script, a test) free to skip them
("server-side enforcement is the enforcement", EXTENDING.md). Separate approve, reject and withdraw functions would
each re-implement the state check. The audit of 7f70178 found two holes: an agent can add a revision between the
moment a person looks and the moment they type the path, so the person approves work they never saw (sequence B);
and a decider who made a later revision of someone else's submission could approve their own work (sequence A).

## Decision

The states and transitions are data in `brandos/projects/contracts.py` (`TRANSITIONS`, `START_STATE`,
`OUTCOMES`, `DECIDER_ROLES`, `WITHDRAW_BY`, `SUBMIT_BY`). `Store.decide_submission(brand, project, submission,
revision, action, ...)` is the only writer of submission decisions for every action; `Store.revise` is the only
path for a revision. `revision` is the revision the person saw; the kernel refuses it unless it is the latest. The
CLI shows the latest revision and asks the person to type its full path, `acme/spring/s1/r1`
(`models.REVISION_REF`). Under the brand lock both writers call `workflow.after` (refuses any pair not in the
table) and `workflow.may_act(company, person, action, submission, project, revisions)`: deciders hold a role in
`DECIDER_ROLES` and submitted no revision of the submission (any revision); withdraw is the submitter or the lead;
revise is the lead or a team member. Each decision records `decider_role`, the decider's role in company.yaml at
decision time. `policy.decision_problem` states the same rules over a recorded decision; the kernel's memory repair
(ADR-014) and `validate` both use it. The CLI adds only the terminal and the typed path. A new action is a table
entry plus a CR, never a new writer.

## Consequences

- The golden tests check the generated complement of the table against the real kernel (every pair not listed is
  refused and changes no byte), sequence A and sequence B.
- `decide_submission` is person-only: named only in `store.py` and `cli.py`, reached by no MCP tool
  (`tests/test_p2_waist.py`).
- `validate` re-checks every recorded decision against the same rules (`checks.check_submission`): an error for own
  work, a missing role or a recorded role that is not a decider role; a warning only when a recorded decider role
  has since changed in company.yaml (OQ-P2-15).
- Cost: `--as` is self-declared before logins (BR-P2-01); the role check stops accidents, not fraud.

## Scope

- `brandos/projects/contracts.py`, `brandos/projects/workflow.py`, `brandos/projects/checks.py`
- `brandos/store.py` (`decide_submission`, `revise`, `submit`)
- `brandos/cli.py` (the `submission` person commands)

## Supersedes

none
