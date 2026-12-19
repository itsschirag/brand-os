# MODULE: adapters (and service.py, server.py, home.py, packaging)

| What | Where |
|---|---|
| Spec | `company/specs/spec-wave1-phase0.md` (FR-P0-01, 02, 10 MCP side; BR-P0-01, 02) |
| Brief | `company/briefs/brief-wave1-lane-a.md` |
| Decisions | ADR-001 (split by module), ADR-003 (plugin finds brands from the project folder), ADR-005 (config on every check) |
| Contracts | `brandos/store.py` (`Store`, `core`, `lineage`, `config`), `brandos/review.py` (`review`), `brandos/checks.py` |
| Owned surfaces | 24 MCP tools (`adapters/mcp.py`), `brandos.server` alias, `brandos/service.py`, `scripts/brandos-mcp`, `.claude-plugin/`, `pyproject.toml` |
| Tests | `tests/test_adapters.py`; old surface: `tests/test_brandos.py::test_server_over_stdio`, `tests/test_fixes.py` |

## What lives here
- `adapters/mcp.py`: the MCP server. Argument parsing (`PairIn`, Literals), error mapping (`tool`, `_message`) and
  transport only. Without the `mcp` extra, importing it exits with one line naming `pip install 'brandos[mcp]'`.
- Importing `adapters.mcp` without the extra raises `SystemExit`, not `ImportError`: `try: import ... except
  ImportError` does not catch it. No connector, CLI path or core module may import the adapter optionally; only the
  `brandos-mcp` entry point and `python -m brandos.server` import it.
- `../server.py`: replaces itself in `sys.modules` with `adapters.mcp`, so `brandos.server.store` patching reaches the
  real store; run as `__main__` it starts the server.
- `../service.py`: the result dicts every connector returns (brand view, tokens, palette and design reports, rules,
  patterns, art catalog). Results about one brand carry `brand`, `version` and `lineage` (child first). Every check
  call passes `store.config`. Name new functions so they do not shadow `check_core`/`check_design`/`check_pattern`:
  `tests/test_waist.py` treats any call by those names as a check call that must pass `config`.
- `../home.py`: program data: `BRANDOS_HOME`, else the source checkout, else `brandos/_data` inside a wheel.
- `scripts/brandos-mcp` builds from a temp copy of the plugin folder (never in place: setuptools reuses `build/lib`,
  so deleted files would stay installed), and starts in `CLAUDE_PROJECT_DIR`, warning and staying put when it is not
  a usable folder.
- Packaging: `pyproject.toml` maps `rules/`, `art/`, `studio/` and `brands/sample/` into `brandos/_data` with
  `package-dir`; a new data folder needs an entry there and in `package-data`.

## Seams
- Upstream: `Store.core()` returns the resolved view and `Store.lineage()` the chain (lane C); `Store.config` the
  company settings (lane B). Adapters never read brand files or brandos.toml themselves.
- Downstream: the CLI (lane D) calls `service` for the same results; no adapter holds brand logic that `service.py`
  or `review.py` does not. No tool approves, rejects or rolls back (`tests/test_waist.py`).

## Changelog notes
- 2026-12-19 lane A: server body moved here from `brandos/server.py` (CR-3).
