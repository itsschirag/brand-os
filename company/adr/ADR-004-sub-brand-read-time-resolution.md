# ADR-004: Sub-brands resolve at read time in the store; writes start from the stored record

Status: accepted (CEO, 2026-12-19, after audit and CR-2 Amendment 1)
Date: 2026-12-19

## Context

FR-P0-08/09/10: a sub-brand's core.yaml holds `extends` and only what differs; every reader (MCP, CLI, review,
studio) must see the parent's values overlaid; the child file must never receive the parent's values; parent changes
must flow down. Today every write path (`propose`, `preview`, `approve`, `rollback`) starts from `store.core(brand)`
and writes `model_dump()` of it, so if `core()` simply returned the resolved view, the next approval on a child would
write the whole parent into the child file and freeze it. The options memo compares this with a compiled-file design
and with full copies plus a sync tool.

## Decision

`store.core(brand)` returns the resolved `Core` for every brand; for a sub-brand it is built by
`inherit.overlay(parent, child)` over `inherit.parent_chain(...)`, pure functions in `brandos/inherit.py`, and is
never written. `store.own(brand)` returns the record as stored (`Core` or `SubBrand`) and every write path in
`store.py` starts from it. A file with an `extends` key is read as a `SubBrand`. Dict sections overlay per key, list
sections replace when set, and an inherited key keeps the strictest status in its chain (`STATUS_ORDER`).
`store.lineage(brand)` names each brand and version read. The studio reads brands only through the store, so it sees
the resolved view with no studio change.

## Consequences

- Readers need no change; `Core` stays the one shape they consume.
- `Core.extends` is excluded from dumps, so a resolved view written by mistake can never claim a parent; lane C adds
  a test that an approval on a child leaves `extends` in place and no parent key in the file.
- Proposals on a child validate by resolving the changed child against its parent, and check the resolved result.
- `retired_colors` and `patterns` of a child read the whole chain (parent patterns apply; child patterns are added,
  an id clash is an error); references in a parent pattern resolve against the parent's folder.
- Cost: every read of a sub-brand reads up to four files; no cache in this wave.

## Scope

- `brandos/inherit.py`
- `brandos/store.py`
- `brandos/review.py`

## Supersedes

none
