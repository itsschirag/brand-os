# ADR-018: A review records a Basis; a decision is stale when its compared fields differ, by content hash

Status: accepted (CEO, 2026-12-21)
Date: 2026-12-21

## Context

FR-P2-07 and BR-P2-05: every review and decision records the brand, patterns and project versions, the brandos
version and the rule set. FR-P2-13: a decision is refused when the brand, patterns or project changed since the
review. A patterns.yaml `version` is typed by hand: a person who edits a pattern and forgets the version would make
the check silently pass. A sub-brand reads its parents, so a parent's approval changes what the child's work is
judged against.

## Decision

`models.Basis` holds: the lineage (each brand in the chain with its version), each patterns.yaml in the chain as
`PatternsRef` (holder, version, sha256 of the file bytes), the project id and version, the project patterns.yaml's
`PatternsRef`, the brandos version, and the sha256 of the switched-on rule set and settings. `Store.basis` computes
it; a review with a project carries it; `Store.submit` refuses a review whose basis differs from `basis()` under the
lock. Staleness compares only `contracts.STALE_FIELDS` (lineage, patterns, project_version, project_patterns);
brandos version and rules hash are recorded, not compared (OQ-P2-06). `--accept-stale` records the current basis
in the decision beside the reviewed one.

## Consequences

- A pattern edit without a version bump still makes a decision stale (hash compare).
- Upgrading Brand OS does not block every open decision.
- Cost: any project change (team, dates) makes open reviews stale; `--accept-stale` exists for that.

## Scope

- `brandos/models.py` (`Basis`, `PatternsRef`), `brandos/projects/contracts.py` (`STALE_FIELDS`)
- `brandos/store.py` (`basis`, `submit`, `revise`, `decide_submission`), `brandos/projects/workflow.py` (`stale`)

## Supersedes

none
