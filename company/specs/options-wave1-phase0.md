# OPTIONS MEMO: how company settings and sub-brands enter Brand OS (Wave 1, Phase 0)

_Engagement: wave1-phase0. Author: architect. Date: 2026-12-19._
_Patterns used: constraint variation (what if files were the only interface), inversion (what if the child never
inherits at read time), extreme scaling (1 brand vs 200 brands with 3-deep sub-brands, 10 connectors)._

## The question
Where do inheritance (sub-brands) and company settings (brandos.toml, company.yaml) get applied, so that every
connector gives the same answer and only a person ever changes an approved value?

## Options

| # | Option | Reasoning (why it could win) | Production risks | Trade-offs |
|---|---|---|---|---|
| 1 | **Resolve in the store at read time.** `store.core()` returns the parent overlaid with the child; writes start from the stored record; settings come from one `Store.config` passed into every check. Module paths stay; MCP moves to `brandos/adapters/`. | One read path that every connector already uses (MCP, CLI, review, studio), so BR-P0-02 holds by construction. Parent changes flow down at once (plan section 6 rule 2). No new files on disk. | Failure: a write path that starts from the resolved view writes the parent into the child (guarded: `Core.extends` never dumps, `store.own()` for writes, a golden test). Observability: `lineage` in every output names what was read. 10x: 4 file reads per sub-brand read, no cache; fine at 200 brands. Rollback: revert the branch; no file format migration since `extends` is additive. | The store grows (it is already the largest module). Resolution cost is paid on every read. |
| 2 | **Compile resolved files.** `brandos build` writes `brands/<id>/.resolved/core.yaml` for each sub-brand; every reader reads the compiled file; CI checks it is fresh. Settings compiled into the same output. | Readers stay dumb and fast; the resolved brand is inspectable in git and diffable in review. | Failure: stale compiled files after a parent approval give different answers per connector until rebuilt (breaks BR-P0-02 in the window). Two copies of every value for a person to confuse. 10x: rebuild fan-out on every parent change across 200 brands. Rollback: delete generated files; easy. | A new generated-file class to freeze and gate (like agents/*.md). Approval must trigger a rebuild, which couples approve to build. |
| 3 | **Inversion: no inheritance at read time.** A sub-brand is a full copy; `extends` is only a link that a `brandos sync` command uses to propose the parent's changes to the child as ordinary proposals a person approves. | Every brand file is complete and self-explaining; no resolution code; each child change is a recorded human decision. | Failure: children drift from the parent whenever a person ignores sync proposals; plan section 6 says parent changes "flow down", which this replaces with proposals. 10x: a parent colour change produces 200 proposals. Rollback: easy. | Contradicts FR-P0-08 ("never written into the child's file"); would need the owner to change the spec. |

A considered physical move of the core into `brandos/core/` (OQ-P0-01) was rejected inside every option: it breaks
every library import path for a boundary the no-mcp gate already enforces.

## Scoring

Criteria: client value (spec fit, plan section 6), production risk, cost to build, cost to operate, reversibility.
1 is worst, 5 best.

| # | Value | Prod risk | Build cost | Op cost | Reversible | Verdict |
|---|---|---|---|---|---|---|
| 1 | 5 | 4 | 4 | 5 | 5 | **Recommended** |
| 2 | 3 | 2 | 3 | 2 | 5 | Rejected |
| 3 | 2 | 4 | 4 | 2 | 5 | Rejected (needs a spec change) |

## Recommendation

**Option 1: resolve in the store at read time.** It meets FR-P0-08/09/10 as written, keeps one read path for all
connectors, and adds no file class. Its cost is a larger store and one sharp edge, write paths that must never start
from the resolved view; ADR-004 puts that rule in code and the golden-path test checks it.

**Strongest rejected option:** #2, compiled resolved files. It loses on the stale window between a parent approval
and a rebuild, during which connectors disagree. If read cost becomes a problem at scale, an in-memory cache inside
the store gives the same speed without a second copy on disk; we reopen this memo only if that fails.

**Decisions that are yours:** none required. The spec's fallbacks (OQ-P0-01 to OQ-P0-04) are applied; new
structural fallbacks OQ-P0-05 to OQ-P0-09 are in the spec, Part 2.

> Proceeding on Option 1 unless you object. No action needed to approve.
