# ADR-024: Who may create or change a project and add or end an exception is contracts data read by policy; the store names no role

Status: accepted (CEO, 2026-12-21)
Date: 2026-12-21

## Context

FR-P2-02, FR-P2-05 and FR-P2-17 make project and exception changes person-only, but the first waist let any
person in company.yaml make them: `new_project` took no person at all. Role words written into `store.py` would be
a second copy of policy in the frozen kernel, changed only by CR, and would drift from `DECIDER_ROLES`.

## Decision

`contracts.MANAGE_BY` maps each act to who may take it: `create-project`, `add-exception`, `end-exception` to
`DECIDER_ROLES`; `change-project` to the project's lead or `DECIDER_ROLES` (// OQ-P2-09 assumption, // OQ-P2-14
assumption). `policy.may_manage(company, person, act, project=None)` is the one reader. `Store.new_project` takes
`created_by`, `Store.change_project` `changed_by`, `Store.add_exception` `added_by` (recorded on the
`RuleException`), `Store.end_exception` `ended_by`; each calls `may_manage` under the lock. `store.py` contains no
role word (`tests/test_p2_waist.py::test_store_names_no_role`).

## Consequences

- An owner's policy change (say, designers may open projects) is one table entry plus a CR, never a kernel edit.
- `validate` can re-check recorded acts against the same table.
- Cost: as with decisions, `--as` is self-declared before logins (BR-P2-01).

## Scope

- `brandos/projects/contracts.py` (`MANAGE_BY`), `brandos/projects/policy.py`
- `brandos/store.py` (`new_project`, `change_project`, `add_exception`, `end_exception`)
- `brandos/models.py` (`RuleException.added_by`, `RuleException.login`)

## Supersedes

none
