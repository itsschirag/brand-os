# OPTIONS MEMO: how a builder step records several brand changes for one approval

_Engagement: bb-waist (Phase 0.5 Brand Builder). Author: architect. Date: 2026-12-19._
_Patterns used: constraint variation (what if proposals stayed single-path?), inversion (propose the result, not
the edits), extreme scaling (a 60-change palette swap on a sub-brand with 3 parents and many open proposals)._

## The question
How a builder step (a new palette, a voice guide, a strategy) is proposed, stored, approved, rejected, rolled back
and resumed as one decision, next to today's single-path proposals that must behave exactly as before (BR-BB-05).

## Options

| # | Option | Reasoning (why it could win) | Production risks | Trade-offs |
|---|---|---|---|---|
| 1 | **Change-set record beside the old one.** A second proposal shape in `proposals/` (`kind: change_set`, a list of typed changes: set, add, remove, replace pairs/competitors, set name), same id sequence. One `Decision` per set with an optional `changes` list. The store applies the list to `own()` in one lock, validates the resolved whole, writes once. | Old files never change: a file without `kind` is today's `Proposal`, a decision without `changes` dumps byte-identically. Sub-brands work the way single paths already do (apply to `own()`, resolve, check). Staleness is per path, so unrelated approvals do not invalidate a set. One applier, used by every step. | Readers that assume `p.path` (CLI list, studio dashboard) meet a new shape: mitigated by read-only `path`, `old_value`, `new_value` properties on the model. `retired_colors` and the staleness check must learn to read `changes` (missed = a retired colour not flagged). An older Brand OS refuses a change-set file by name (unknown key), never misreads it. 10x: a 60-change set is one validation and one write. Rollback: unchanged (whole-record history copy). | A small op language to specify and test (5 ops). Two proposal shapes for every reader. |
| 2 | **Inversion: propose the whole result.** A builder step stores a complete draft `core.yaml` (or child record) as `proposals/d<n>.yaml`; approval swaps the file whole; the decision stores a computed diff. | No op language at all: validation is simply "is the draft a valid Core". Easiest for agents (write the palette you want). Diff is exact by construction. | Any approval between draft and approval makes the draft stale as a whole (all-or-nothing), so parallel builder steps block each other. A sub-brand draft must be its own record, so an agent must know which keys are inherited; a draft built from the resolved view silently copies the parent into the child (the hazard ADR-004 exists to prevent). Reviewers read a whole file to find what changed. Hand edits since the draft are overwritten unseen. | Simplest kernel, riskiest data; reopens ADR-004's main hazard. |
| 3 | **Constraint variation: groups of single-path proposals.** No new record: N ordinary proposals share a `group` id; `brandos approve <brand> g0003` applies them in order inside one lock. New single-path ops for add/remove/replace. | Reuses `Proposal` and `Decision` as they are; each change has its own record and can be rejected alone. | Intermediate states are invalid (remove `glow` before replacing `pairs` fails `Core`), so ordering rules or "validate only at the end" logic leak into every op. N decisions, not one (the acceptance example asks for one). Partial approval after a crash leaves half a palette; resume must be rebuilt per group. Old proposals gain a `group` field, so their dumps change (breaks BR-BB-05). | Least new shape, most new failure modes; fights the acceptance criteria. |

Raw directions considered and dropped: a git-branch per step (needs git in the store, rollback across branches);
an event log replacing decisions.yaml (rewrites every existing record); per-section draft files (a palette also
touches `pairs`, so sections are not independent).

## Scoring

Criteria: client value (builder steps work, sub-brands safe), production risk (old records, partial writes),
cost to build, cost to operate (agents and people reading proposals), reversibility. 1 = worst, 5 = best.

| # | Value | Prod risk | Build cost | Op cost | Reversible | Verdict |
|---|---|---|---|---|---|---|
| 1 | 5 | 4 | 3 | 4 | 5 | **recommended** |
| 2 | 3 | 2 | 5 | 3 | 4 | rejected: whole-file staleness, ADR-004 hazard returns |
| 3 | 2 | 2 | 3 | 3 | 3 | rejected: invalid intermediate states, N decisions, old dumps change |

## Recommendation

**Option 1: change-set record beside the old one.** It leaves every existing file and the single-path path untouched
(BR-BB-05), keeps sub-brand writes on `own()` (ADR-004) and gives one decision per step (FR-BB-09). It costs a five-op
change language and a second proposal shape for readers. The risk we will watch: readers that only know
`Proposal` (CLI list, studio dashboard, `retired_colors`, the staleness check); each is named in lane A's exit
criteria or covered by the model's read-only properties.

**Strongest rejected option:** #2 - whole-draft proposals are the simplest kernel and the easiest for agents to
write; they lost because any approval makes a draft wholly stale and a draft of a sub-brand invites copying the
parent into the child. If agents keep failing to express palettes as change lists, we reopen this memo; the first
mitigation is lane C's `palette_changes(core, palette)`, which turns a whole palette into a change list.

**Decisions that are yours:** none. The open policy questions (name changes bump the major version; evidence per
locked change) carry fallbacks in the spec (OQ-BB-04, OQ-BB-05).

> Proceeding on Option 1 unless you object. No action needed to approve.
