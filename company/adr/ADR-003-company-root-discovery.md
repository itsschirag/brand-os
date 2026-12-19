# ADR-003: The company root is found in layout.py and slots into the existing brands lookup

Status: accepted (CEO, 2026-12-19, after audit and CR-2 Amendment 1)
Date: 2026-12-19

## Context

FR-P0-06 adds a company repo root (marked by brandos.toml) to a lookup that already has four steps
(BRANDOS_BRANDS, nearest .brand-os/brands, BRANDOS_PROJECT, bundled). BR-P0-03 requires unchanged behaviour when
there is no company repo. The plugin currently sets `BRANDOS_BRANDS=${CLAUDE_PROJECT_DIR}/.brand-os/brands`, which
wins over every other step, so as shipped the plugin would never see a company repo.

## Decision

`brandos/layout.py` owns `find_company_root(start=None) -> Path | None`: BRANDOS_CONFIG's folder, else the nearest
folder from `start` (default cwd) upward holding brandos.toml, not above the git root and never above `$HOME`; with
no git root above `start`, only `start` is checked. Company settings come from the same place as the brands: when a
brands folder is named (`Store(brands=...)` or BRANDOS_BRANDS), `layout.company_root_beside(brands)` gives the root
(BRANDOS_CONFIG's folder, else the brands folder's parent when it holds brandos.toml, else None) and nothing is
discovered from cwd (CEO decision, 2026-12-19). `store.brands_dir()` order is:
BRANDOS_BRANDS; `<company root>/brands`; nearest .brand-os/brands; BRANDOS_PROJECT; bundled. `Store(company=...)`
pins a root explicitly; `Store.company_root`, `Store.config` and `Store.company()` are the only ways other modules
reach the company level. The plugin stops setting BRANDOS_BRANDS and the launcher starts the server from
`$CLAUDE_PROJECT_DIR`, so discovery runs from the project folder.

## Consequences

- Library users and tests pass `company=` or `brands=` and never depend on cwd.
- A repo checked out outside any git repo, or a home folder holding a stray brandos.toml, cannot capture an
  unrelated run: the walk is bounded by the git root and `$HOME`.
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

## CEO note (2026-12-19, lane C audit)
Discovery walks the real (resolved) path of the current folder. A current folder that is a symlink pointing outside the
repo finds no company root even when the shell path sits inside the repo. Intended: the repo a file really lives in
decides its settings. Pinned by a lane C test.
