# ADR-003: The company root is found in layout.py and slots into the existing brands lookup

Status: proposed
Date: 2026-12-19

## Context

FR-P0-06 adds a company repo root (marked by brandos.toml) to a lookup that already has four steps
(BRANDOS_BRANDS, nearest .brand-os/brands, BRANDOS_PROJECT, bundled). BR-P0-03 requires unchanged behaviour when
there is no company repo. The plugin currently sets `BRANDOS_BRANDS=${CLAUDE_PROJECT_DIR}/.brand-os/brands`, which
wins over every other step, so as shipped the plugin would never see a company repo.

## Decision

`brandos/layout.py` owns `find_company_root(start=None) -> Path | None`: BRANDOS_CONFIG's folder, else the nearest
folder from `start` (default cwd) upward holding brandos.toml, not above the git root. `store.brands_dir()` order is:
BRANDOS_BRANDS; `<company root>/brands`; nearest .brand-os/brands; BRANDOS_PROJECT; bundled. `Store(company=...)`
pins a root explicitly; `Store.company_root`, `Store.config` and `Store.company()` are the only ways other modules
reach the company level. The plugin stops setting BRANDOS_BRANDS and the launcher starts the server from
`$CLAUDE_PROJECT_DIR`, so discovery runs from the project folder.

## Consequences

- Library users and tests pass `company=` and never depend on cwd.
- The program's own repo must never hold a brandos.toml at its root, or the bundled sample stops being the default
  when run from the checkout.
- Plugin users without a company repo keep today's folder: `.brand-os/brands` found from the project folder upward,
  else `./.brand-os/brands` via BRANDOS_PROJECT. A `.brand-os/brands` in a PARENT of the project folder is now found
  where before it was ignored; lane A states this in the CHANGELOG.
- Cost: cwd-based discovery for the MCP server depends on the launcher's `cd`; lane A tests it.

## Scope

- `brandos/layout.py`
- `brandos/store.py` (brands_dir, Store.__init__, company_root, config, company)
- `.claude-plugin/plugin.json`
- `scripts/brandos-mcp`

## Supersedes

none
