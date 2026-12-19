# ADR-007: A change set is a second proposal record beside the single-path one, told apart by `kind`

Status: accepted (CEO, 2026-12-19, after audit and CR-7 Amendment 1)
Date: 2026-12-19

## Context

FR-BB-09 needs several changes (set a value, add or remove a key, replace `pairs` or `competitors`, set `name`)
proposed, approved, rejected and rolled back as one decision. BR-BB-05 requires every existing proposal, decision
and single-path `propose_change` to behave exactly as today. Today `proposals/p<n>.yaml` is written with
`Proposal.model_dump()` (every field, nulls included) and `decisions.yaml` is rewritten whole on every append with
`Decision.model_dump(exclude_none=True)`, so any new field with a non-None default on either model changes the
bytes of every existing record the next time it is written. `Proposal` and `Decision` are `extra="forbid"`, so an
older Brand OS refuses unknown keys. Readers that assume a proposal has `path`, `old_value` and `new_value`: the CLI
(`proposals`, `approve`, `reject`), `studio/dashboard.py`, the MCP `list_proposals` tool. The options memo
(`company/specs/options-phase05-change-sets.md`) compares this with whole-draft proposals and grouped single-path
proposals.

## Decision

We store a change set as a separate model, `ChangeSet` in `brandos/models.py`, in the same `proposals/` folder and
the same `p<n>` id sequence as `Proposal`, told apart by a required `kind: change_set` key that `Proposal` does not
have. A proposal file with a `kind` key is a `ChangeSet`; any other is a `Proposal` (the same dispatch-on-a-key rule
as `extends` for sub-brands, ADR-004). `Proposal` is unchanged. A change is one of five typed records, selected by
`op` (and `path` for `replace`): `SetValue` (an item value at `section.key`, or `name`), `AddItem`, `RemoveItem`,
`ReplacePairs`, `ReplaceCompetitors`; each records the value it replaces in `old` (filled by the store) and its own
`evidence`. One path appears at most once per set. A change-set file is written with `model_dump(exclude_none=True)`.

A decided change set is one `Decision` with `path: "+"` (`CHANGE_SET_PATH`), `old_value` the brand version it was
made against, `new_value` the summary from `models.change_summary(changes)`, and a new optional field
`changes: list[Change] | None = None` holding the changes with their old values; a decision has `path: "+"` if and
only if `changes` is a non-empty list. A change set's id is `p<n>` (never `rollback`), and a removed item's `old`
is a Color under `colors` and an Item elsewhere (CR-7 Amendment 1). Because decisions are dumped with
`exclude_none=True`, a decision without `changes` dumps byte for byte as today. `ChangeSet` exposes read-only
properties `path`, `old_value` and `new_value` with the same three values, so readers that only know `Proposal`
show a change set as one line instead of failing.

## Consequences

- Existing proposals, decisions and history load and dump byte-identically: `tests/test_bb_waist.py` pins fixture
  files written by main at 4c48ac5 (`tests/fixtures/bb/`) and their sha256.
- An older Brand OS reading a change-set file or a decision with `changes` refuses it by key name; it never
  misreads it. `schema_version` does not change (same reasoning as OQ-P0-05 for `extends`).
- `Store.proposals`, `_get` and `_open` return `Proposal | ChangeSet` (lane A). Every reader of decisions that
  matches on `path` must also read `changes`: the staleness check in `_plan` and `retired_colors` (lane A exit
  criteria).
- `studio/dashboard.py` and the CLI list keep working through the properties; the CLI `approve` screen shows each
  change (lane E).
- Cost: two proposal shapes for every reader, and a five-op language to test. A sixth op is a CR against
  `models.py` and a superseding note here.

## Scope

- `brandos/models.py` (`ChangeSet`, `Change` and its five records, `Decision.changes`, `CHANGE_SET_PATH`,
  `change_summary`)
- `brandos/store.py` (proposal and decision reading and writing)
- `tests/fixtures/bb/`

## Supersedes

none
