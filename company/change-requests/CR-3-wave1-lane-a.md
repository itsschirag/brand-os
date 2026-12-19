# CR-3: wave1-lane-a

_Requesting agent/task: developer / wave1-lane-a. Date: 2026-12-19._
_Status: APPROVED_

## Frozen surface affected
- `brandos/server.py` (registry entry `brandos/server.py`)
- `tests/test_waist.py` (registry entry `tests/test_waist.py`), one line, see item 3
- `.claude-plugin/plugin.json` (registry entry `.claude-plugin/**`)

## Why (cite the requirement)
FR-P0-01 (the MCP server lives in an adapter module; `brandos-mcp` and `python -m brandos.server` keep working),
FR-P0-02 (`mcp` is an optional extra), FR-P0-10 (MCP outputs name the lineage), BR-P0-02 (every connector calls the
same core function); ADR-001 (server.py becomes a module alias of `brandos/adapters/mcp.py`), ADR-003 (the plugin
stops setting `BRANDOS_BRANDS` and the launcher starts in the project folder); spec Part 2 "CRs" names this CR.

## Exact proposed change
1. `brandos/server.py`: the whole MCP server body moves to `brandos/adapters/mcp.py`. `server.py` keeps only:
   - when imported, `sys.modules[__name__] = brandos.adapters.mcp`, so `from brandos import server` and
     `brandos.server.store` patching reach the real adapter module (tests/test_fixes.py);
   - when run as `__main__` (`python -m brandos.server`), it calls `brandos.adapters.mcp.main()`.
   The public tool surface is unchanged: the same 24 tool names, parameters, annotations and instructions. Result
   shaping moves to `brandos/service.py` (plain functions over a Store). Tool outputs change additively only:
   `get_brand`, `get_tokens`, `check_palette` and `check_design` gain `"brand"`, `"version"` and `"lineage"`
   (child first) where they lacked them (FR-P0-10). Every check call passes `store.config` (ADR-005).
2. `.claude-plugin/plugin.json`: replace `mcpServers.brand-os.env` `{"BRANDOS_BRANDS": "${CLAUDE_PROJECT_DIR}/.brand-os/brands"}`
   with `{"CLAUDE_PROJECT_DIR": "${CLAUDE_PROJECT_DIR}"}` (the launcher needs the project folder; passing it
   explicitly does not rely on the client exporting it), and bump `version` 0.2.0 -> 0.3.0 so installed plugins pick
   up the new launcher. pyproject.toml and the server's reported version move to 0.3.0 with it.
   `scripts/brandos-mcp` (not frozen, lane A) starts the server from `$CLAUDE_PROJECT_DIR`, so company-root discovery
   and the `.brand-os/brands` lookup run from the project folder.

3. `tests/test_waist.py` (frozen, integrator-owned): remove the `"brandos/server.py": "lane A"` entry from
   `CONFIG_OFFENDERS`, since server.py now makes no check calls (they live in service.py, which passes the same test
   unmarked). One-line removal authorised by the CEO under this CR, 2026-12-19, after the lane A audit.

## Blast radius
- Agents and the plugin: same tools; four outputs gain keys. No key is removed or renamed.
- Behaviour change for plugin users: brands are no longer pinned to `${CLAUDE_PROJECT_DIR}/.brand-os/brands`. The
  lookup order now applies from the project folder: `<company root>/brands` when a brandos.toml is found (bounded by
  the git root and `$HOME`), else the nearest `.brand-os/brands` from the project folder upward (a parent's folder is
  now found where before it was ignored), else `./.brand-os/brands` (BRANDOS_PROJECT). A project with
  `.brand-os/brands` in its own folder sees no change.
- Tests: `tests/test_fixes.py` patches `brandos.server.store` and keeps working through the alias;
  `tests/test_brandos.py::test_server_over_stdio` runs `python -m brandos.server`; `tests/test_waist.py` scans
  `server.py` and `adapters/*.py` for tools. Gates re-run: tests, no-mcp, single-writer, seams.
- Lanes B, C, D: none edit these files. Lane D's CLI calls `brandos/service.py` for the same results.

## Owner sign-off needed?
no - additive outputs on the frozen MCP surface, no tool renamed or removed; the plugin env change is the ADR-003
decision the CEO accepted.

## Workaround if rejected
None that meets FR-P0-01/02: the server would keep importing `mcp` at the path every user runs, and the plugin's
`BRANDOS_BRANDS` would keep outranking company-root discovery (ADR-003).

---
_CEO decision and remarks:_
Approved 2026-12-19 by the CEO. Matches ADR-001 and ADR-003; outputs additive only; 24 tools unchanged. Version 0.3.0 accepted (new capability, semver minor).
