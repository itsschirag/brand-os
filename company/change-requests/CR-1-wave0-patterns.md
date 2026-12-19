# CR-1: wave0-patterns

_Requesting agent/task: CEO / wave0-patterns. Date: 2026-12-19._
_Status: APPROVED_

## Frozen surface affected
- `brandos/server.py` (add tools get_patterns, review_design; INSTRUCTIONS text)
- `brandos/models.py` (add Engine, Size, Reference, Pattern, Patterns; Rule.engines uses Engine)
- `.claude-plugin/plugin.json` (description mentions patterns; version stays 0.2.0)
- `company/frozen-surfaces.json` (register `brands/*/patterns.yaml`)
- `brands/sample/patterns.yaml`, `brands/sample/references/*.svg` (new files; core.yaml, decisions.yaml,
  history/ and proposals/ untouched)

## Why (cite the requirement)
FR-W0-01, FR-W0-05, FR-W0-07 in company/specs/spec-wave0-patterns.md; owner plan steps 1-2.

## Exact proposed change
The changes of commit 0aed483 to those paths, rebased onto main ba016de: additive only. No existing tool,
model field or validator is removed or renamed.

## Blast radius
MCP clients gain two tools. models.py additions are new classes; existing brand files load unchanged.
Gates rerun: tests, agents-sync. No other workstream in flight.

## Owner sign-off needed?
No: additive, owner already approved the plan that lists these steps as built.

## Workaround if rejected
Ship review.py as a library function only, without MCP tools.

---
_CEO decision and remarks:_ Approved 2026-12-19. Additive and owner-planned.
