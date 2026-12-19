# SPEC: Wave 0 - land brand patterns and review_design on main
_Type: feature. Author: CEO, with the owner. Date: 2026-12-19._
_Status: SHIPPED (ad53d61)_

## Part 1 - Product requirements
### Problem
See owner's plan (steps 1 and 2, "Already built"). The work exists as commit 0aed483 on
`origin/claude/gifted-wozniak-coeequ`, based on 134d8ea. Local `main` has since gained the studio
(8ace637, ae1bda0) and the company adoption (ba016de); a plain merge conflicts in 10 files.

### Goal
Patterns and review_design run on top of the studio, with no studio behaviour lost.

### Functional requirements
- FR-W0-01 `Pattern`/`Patterns`/`Reference` models and the `Engine`/`Size` aliases exist in `brandos/models.py`,
  built on main's hardened `Text`/`Line`/`Slug` types (control-char and length validation kept).
- FR-W0-02 `Store.patterns(brand)` and `Store.folder(brand)`: patterns.yaml optional; unknown colours, fonts,
  rules and duplicate ids rejected with `BrandError`.
- FR-W0-03 `checks.check_pattern` warns (rule `follow-the-pattern`) on brand colours/fonts/sizes the pattern omits.
- FR-W0-04 `brandos/review.py` `review()` as on the branch, hardened per audit (references outside the brand folder or non-http(s) links are not resolved; `pattern` and `size` validated before echo): code findings, judge_now, for_people, not_checked,
  how_to_report, patterns_to_consider; no score, approves nothing.
- FR-W0-05 MCP tools `get_patterns` and `review_design`, registered through main's `tool(...)` wrapper with READ
  annotations and main's `list | None = None` parameter style. All 22 existing tools unchanged (24 in total after this change).
- FR-W0-06 Rule `follow-the-pattern` in `rules/design.yaml` (169 rules total). `brandos validate` reports patterns.
- FR-W0-07 Sample `brands/sample/patterns.yaml` + 2 reference SVGs; docs (README, AGENTS.md, skill) describe both
  studio and patterns; plugin.json version single-sourced with pyproject (both 0.2.0).
- FR-W0-08 Branch tests ported; all 109 main tests still pass.

### Business rules
- BR-W0-01 Only a person approves. review_design and get_patterns are read-only.
- BR-W0-02 Studio files and behaviour are not changed except where a conflict forces a textual merge.

### Scope
In: the 16 files of 0aed483, conflict resolution, version alignment. Out: Phase 0 restructure, any new behaviour.

## Part 2 - Build readiness
- Execution: self (one seam: a rebase). Worktree `.claude/worktrees/wave0-patterns`, branch `task/wave0-patterns`.
- Frozen surfaces touched: brandos/server.py, brandos/models.py, .claude-plugin/**, brands/*/... (new
  patterns.yaml and references only; core.yaml untouched) -> CR-1.
- Verification: gates (models, tests, agents-sync), `brandos validate sample`, hand-exercise review_design with an
  unknown pattern id (error) and a pattern-omitted colour (warning), auditor pass.

### Open questions
- OQ-W0-01 Where 0aed483 and main disagree on README wording: fallback, keep main's text and add the branch's
  patterns sections. // OQ-W0-01 assumption
