# ADR-008: The store applies a change set to the brand's own record in one lock, as one decision

Status: accepted (CEO, 2026-12-19, after audit and CR-7 Amendment 1)
Date: 2026-12-19

## Context

ADR-007 fixes how a change set is stored. This record fixes how the kernel (`brandos/store.py`, ADR-006) proposes,
approves, rejects, rolls back and resumes one, so every builder step (strategy, rivals, name, voice, colours, type,
art) uses one path instead of hand-rolling its own. Forces: a palette swap passes through invalid intermediate
states (a removed colour still named by a pair), so changes cannot be applied and validated one at a time;
sub-brand writes must start from `Store.own()` and hold only the child's keys (ADR-004, FR-P0-09); the interrupted
approval resume must not apply a set twice or apply a different set; single-path proposals must not change
(BR-BB-05).

## Decision

`Store.propose_changes(brand, changes, reason, evidence, proposed_by)` and the change-set branch of `approve`,
`preview`, `reject` live in `store.py` and share one applier: all changes are applied in memory to `own(brand)`,
the changed record is validated as its own type (`Core` or `SubBrand`), resolved (`_resolve`), validated as a
`Core` and checked with `check_core(view, store.config)`. Rules, in order:

0. The changes are applied in list order to a plain dict, `own(brand).model_dump()`, and the result is validated
   once, at the end. Nothing is validated in between: a palette swap passes through states no `Core` accepts (a
   removed colour still named by the old pairs, or a new pair naming a colour added later in the list), and no
   ordering of the ops avoids that (found by the Wave 0 scratch run). Because a path appears once per set, every
   old value and status is read from the resolved view taken BEFORE the first change.
1. `set` on `section.key` follows the single-path rule of `_with_value` without its per-call validation (lane A
   splits it into a dict-level helper that both paths use, so single-path output stays byte-identical): the old
   value and status come from the resolved view; a sub-brand overriding an inherited item gets a copy with the new
   value, the resolved status and the set's reason; a key that does not exist is refused (use `add`), except
   `art.medium`, `art.style` and `art.system`, which `set` adds as `flexible` exactly as `propose()` does. `art.medium`
   and `art.style` values must be catalogue ids, as in `propose()`, whether they arrive by `set` or by `add` (rule
   2). `set` on `name` changes the record's own `name`.
2. `add` puts a new key in the record's own section; the key must not exist in the resolved view. An added
   `art.medium` or `art.style` value must be a catalogue id (CR-7 Amendment 1).
3. `remove` deletes a key from the record's own section; a key that only a parent holds is refused naming
   OQ-P0-08 (a child cannot remove a parent's key). Removing a child's override restores inheritance.
4. `replace` sets the record's own `pairs` or `competitors` list (on a sub-brand it then replaces the parent's).
5. A `set` or `remove` on an item whose resolved status is `locked` needs non-empty evidence on that change
   (OQ-BB-04). The set's own `evidence` is context for the person and does not count.
6. A schema or `Core` failure (unknown colour in a pair, two lead colours, missing strategy key, unknown path)
   refuses the proposal and writes nothing. `check_core` findings are saved on the set; an error finding blocks
   approval, as for a single path. // OQ-BB-06 assumption
7. Version: major when any change touches a locked item, adds a locked item or sets `name`; otherwise minor.
   // OQ-BB-05 assumption
8. Staleness at approval: the set is refused ("reject it and propose it again") if any change's `old` differs from
   the brand now, or a non-rejected decision dated at or after the set's `created` touches any of its paths (a
   single path, another set's paths, or `*`). The single-path staleness check learns the same: a later change set
   touching its path makes it stale.
9. Approve writes, under the brand lock and in today's order: history copy of `own()` (`_snapshot`), one
   `Decision` with `changes` (old values filled) and `core_sha256`, `core.yaml`, the proposal's status.
   Resume (a decision for the set exists, core not yet at its version): re-apply the decision's changes to
   `own()`, set the version, and write only when the text hashes to the decision's `core_sha256`; otherwise refuse
   with a message naming hand edits, write nothing.
10. Reject records one `Decision` (`outcome: rejected`, `changes` as proposed) and marks the file rejected. Rollback
    is unchanged: it restores a whole own record from history, so a rollback across a change set restores every key
    the set changed.
11. `retired_colors` reads change-set decisions too: the `old` of every approved `set` and `remove` under `colors.`.

## Consequences

- One kernel path for every builder step; no lane writes its own approve. `propose_change` and the single-path
  branches of `approve`, `reject`, `preview` keep their code and output (pinned by `tests/test_brandos.py`,
  `tests/test_fixes.py` and the fixture round-trips in `tests/test_bb_waist.py`).
- Lane A's exit criteria name a test per numbered rule, each on a main brand and on a sub-brand.
- The person still approves at the terminal with the same command (`brandos approve <brand> p0007`); no MCP tool
  reaches `approve`, `_approve`, `reject` or `rollback` (negative-space tests in `tests/test_waist.py` and
  `tests/test_bb_waist.py`).
- Wave 0 evidence: a throwaway kernel written only against the waist (models plus existing store helpers) passed
  the four lane-A golden tests and the spec's palette-swap example (new, removed and kept keys, new pairs, one
  decision, earlier decision bytes unchanged, rollback restoring the old palette). Its first version validated after
  each change and failed the palette swap, which is why rule 0 exists.
- A new brand from `brandos init` carries the sample's locked strategy and lead colour, so the first strategy and
  palette sets need evidence on those changes; the agent cites the person's dialogue answers (OQ-BB-09).
- Cost: a set is all or nothing; a person who wants half of it rejects it and asks for a smaller one.

## Scope

- `brandos/store.py`
- `brandos/cli.py` (approve and reject screens for a change set)

## Supersedes

none
