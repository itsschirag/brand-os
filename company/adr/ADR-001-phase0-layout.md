# ADR-001: Core and adapters split by module, not by moving the core

Status: accepted (CEO, 2026-12-19, after audit and CR-2 Amendment 1)
Date: 2026-12-19

## Context

FR-P0-01/02 need a core that imports no `mcp`, with MCP as an optional extra. Library users import
`brandos.store`, `brandos.checks`, `brandos.review` today, and `brandos-mcp` / `python -m brandos.server` must keep
working. `tests/test_fixes.py` patches `brandos.server.store` and then calls `brandos.server.get_rules()`, so a
`from .adapters.mcp import *` re-export would patch a copy and silently test the wrong object. Moving every core
module into `brandos/core/` (OQ-P0-01) would break every import path for a layout benefit the gate below already
gives. Adapter logic that shapes results (`get_tokens`, `check_palette`) would be copied by the CLI and the later
HTTP API, breaking BR-P0-02.

## Decision

We keep every core module at its current path and put each connector in `brandos/adapters/<name>.py`. The MCP server
moves to `brandos/adapters/mcp.py`; `brandos/server.py` becomes a module alias:
`sys.modules[__name__] = brandos.adapters.mcp` when imported, and `main()` when run as `__main__`. Result-shaping code
now in tool bodies moves to `brandos/service.py` (plain functions over a Store, returning dicts), which every adapter
calls; an adapter holds only argument parsing, error mapping and transport. New Wave 1 core modules sit beside the
old ones: `errors.py`, `home.py`, `layout.py`, `inherit.py`, `config.py`, `service.py`, `scaffold.py`.

## Consequences

- Every existing import path keeps working; `brandos.server.store` patching reaches the real module.
- The no-mcp gate (`company/checks/no_mcp_import.py`) is the enforcement: nothing outside `brandos/adapters/` and
  `brandos/server.py` may import `mcp`, and every other module must import with `mcp` blocked.
- Importing `brandos.adapters.mcp` without the extra raises SystemExit with one line naming
  `pip install 'brandos[mcp]'` (FR-P0-02); lane A tests it.
- `pyproject.toml` must list `brandos.adapters`; `scripts/brandos-mcp` must hash `brandos/**/*.py` and install
  `"$ROOT[mcp]"` (spec hazards).
- Cost: the core/adapter wall is a gate, not a directory, so it needs the gate to stay true.

## Scope

- `brandos/adapters/`
- `brandos/server.py`
- `brandos/service.py`
- `pyproject.toml`
- `scripts/brandos-mcp`
- `.claude-plugin/`

## Supersedes

none
