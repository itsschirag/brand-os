# ADR-023: Connectors read projects and submit work; only a person's terminal decides or changes records

Status: proposed
Date: 2026-12-21

## Context

FR-P2-14: no MCP tool and no service function reachable from MCP can decide, withdraw, change a project or add an
exception; MCP gains five read tools and `submit_work`. ADR-009 set the same wall for rivals and logo files, and
the Phase 0.5 audit found that naming a private store method from a tool bypassed it.

## Decision

The person-only store methods `new_project`, `change_project`, `decide_submission`, `add_exception` and
`end_exception` are named only in `brandos/store.py` and `brandos/cli.py`. `service.py` gains read functions and
`submission_made`, which reaches only `Store.submit` and `Store.revise`. MCP gains `list_projects`, `get_project`,
`get_brief`, `list_submissions`, `get_submission` (read) and `submit_work` (WRITE), and `review_design` gains a
trailing optional `project`. No tool name contains approve, reject, decide, withdraw or exception.

## Consequences

- `tests/test_p2_waist.py` checks the call graph from every tool, the names, and a planted decision; that
  `Store.submit`, `Store.revise` and every store-private method under them name no person-only method and no
  decision or memory record; and that `service.py` and `adapters/` use no dynamic lookup (`getattr` with a computed
  name, `operator.methodcaller`, `__dict__`, `vars`), no process call and no module loaded by name, against an
  allow-table of today's one `getattr(core, section)`. Each check has planted violations, the audit's among them.
- `tests/test_golden_p2.py` pins the exact set of 42 tool names, so a synonym (`retract_work`) cannot slip in.
- Tool count 36 to 42: `tests/test_adapters.py` (lane E) and frozen `tests/test_fixes.py` (CR by lane E) change.
- Cost: a designer without a terminal cannot withdraw their own work through an agent.

## Scope

- `brandos/adapters/mcp.py`, `brandos/service.py`, `brandos/cli.py`, `brandos/store.py`

## Supersedes

none
