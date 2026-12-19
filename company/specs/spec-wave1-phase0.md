# SPEC: Wave 1 - Phase 0, restructure so companies can adopt Brand OS
_Type: program. Author: CEO, with the owner. Date: 2026-12-19._
_Status: DRAFT (starts after wave0-patterns merges; architect pass before SPEC-READY)_

## Part 1 - Product requirements
### Problem
See owner's plan, `docs/PLAN.md` sections 1-7 and 11 Phase 0. A company must be able to install Brand OS as a
dependency, keep its brand(s) in its own repo with its people and settings, configure it without code edits, run
several brands and sub-brands, and use it without MCP.

### Functional requirements
Packaging and adapters
- FR-P0-01 Core/adapter split. The core (models, store, checks, color, art, review, studio engine) imports no `mcp`.
  The MCP server lives in an adapter module; `brandos-mcp` and `python -m brandos.server` keep working.
- FR-P0-02 `mcp` is an optional extra: `pip install brandos` gives library + CLI; `pip install brandos[mcp]` adds the
  server. Importing the server without the extra exits with one plain-language line naming the install command.

Company level
- FR-P0-03 `brandos.toml` at the company repo root: rules on/off by id, thresholds (contrast per use, CVD distance,
  rival distance), extra rule folders, AI reviewer = none (only value in this wave). Unknown keys and unknown rule ids
  are errors. No file means today's defaults exactly.
- FR-P0-04 Company rule folders load beside built-in rules, same schema; an id clash with a built-in rule is an error.
- FR-P0-05 `company.yaml` at the company repo root: company name; `people` with `id` (slug, unique), `name`, `role`
  (one of founder, creative-director, brand-manager, designer, agency, ai-agent), optional `type` (in-house,
  freelance, agency), optional `brands` and `projects` lists. Unknown brand ids, duplicate ids or unknown roles are
  errors. Loaded and validated by `brandos validate`; roles are recorded, not enforced, in this wave. // OQ-P0-03 assumption
- FR-P0-06 The company repo root is found by: `BRANDOS_CONFIG` (path to brandos.toml), else the nearest folder from
  cwd upward containing `brandos.toml`, stopping at the git root. When found, brands live in `<root>/brands/`. Today's
  lookup order (`BRANDOS_BRANDS`, `.brand-os/brands`, bundled) still applies when no company root is found, and
  `BRANDOS_BRANDS` still wins when set. // OQ-P0-02 assumption

Brands, sub-brands, projects
- FR-P0-07 A brand folder may hold `projects/<project-id>/`; the store lists project ids and ignores the folder
  otherwise. `project.yaml`, project commands and submissions are Phase 2 and out of scope here.
- FR-P0-08 Sub-brands: `core.yaml` may carry `extends: <brand-id>`. Reading a sub-brand returns the parent's values
  overlaid with the child's: per-key for colours, type, voice and art; the child's value wins wherever set. The
  resolved view is computed at read time and never written into the child's file. Rules and patterns of the parent
  apply to the child; the child may add patterns. Unknown parents, cycles and chains deeper than 3 are errors.
- FR-P0-09 Proposals on a sub-brand change only the child's file. A locked item inherited from the parent stays locked
  in the child; overriding it needs the same evidence as changing it in the parent.
- FR-P0-10 `get_brand`, `get_tokens`, `check_design`, `review_design` and the CLI all use the resolved view, and their
  output names the parent and the brand version of each.

Command line
- FR-P0-11 `brandos init <id> [--name]` creates a company brand repo: brandos.toml, company.yaml (one founder entry
  with a placeholder name to fill in), brands/<id>/ (core.yaml from the template, patterns.yaml stub, empty
  projects/), rules/ (empty, README), .github/workflows/brand.yml running `brandos validate`, CODEOWNERS covering
  brands/** and company.yaml, README. Refuses a non-empty target.
- FR-P0-12 `brandos brand new <id> [--extends <parent>]` adds a brand (or a sub-brand with only `extends:` and name)
  to the current company repo, through store.py. Refuses an existing id.
- FR-P0-13 `brandos review <brand> [--pattern] [--colors] [--fonts] [--pairs] [--size] [--format md|json]` prints the
  same result as MCP review_design. Exit 1 on code-check errors.
- FR-P0-14 Every brand file and company.yaml carry `schema_version`; `brandos migrate [<brand>]` upgrades files in
  place via store.py, keeping a copy in history/; a no-op when current. Unknown future versions are refused.

Docs
- FR-P0-15 `docs/PLAN.md` holds the owner's plan (done in this wave's set-up). Docs pages "Use the whole thing",
  "Add to your stack", "Upgrade"; CHANGELOG.md; semver.

### Business rules
- BR-P0-01 Only a person approves. No new command or adapter can approve, reject or roll back; `brand new` and
  `init` create files, they do not approve anything.
- BR-P0-02 Every connector calls the same core function, so a check gives one result however it is reached.
- BR-P0-03 With no brandos.toml and no company.yaml, every existing test passes unchanged.
- BR-P0-04 store.py stays the only writer of brand files, company.yaml included.

### Acceptance (binary, examples)
- Given a venv without `mcp`, when `import brandos.store, brandos.checks, brandos.review` runs, then it succeeds.
- Given brandos.toml turning off rule X, when `brandos review` runs, then no finding cites X.
- Given acme (lead #1F5C4A) and acme-kids `extends: acme` with only `glow` changed, when `get_tokens acme-kids`, then
  lead is #1F5C4A and glow is the child's value; acme-kids/core.yaml on disk still has no lead.
- Given a extends b and b extends a, when `brandos validate a`, then it exits 1 naming the cycle.
- Given company.yaml with role `boss`, when `brandos validate`, then it exits 1 naming the allowed roles.
- Given an empty folder, when `brandos init acme` then `brandos validate acme` in it, then both exit 0.

### Scope
Out: HTTP API, Docker, AI reviewer providers, project.yaml, submissions, role enforcement, logins (later waves).

## Part 2 - Build readiness
- Architect first: lands the adapter boundary, the config/company models and the inheritance resolver in code,
  ownership map, ADR for the module layout.
- Known hazards:
  - `scripts/brandos-mcp` installs `-e "$ROOT"`; it must install `"$ROOT[mcp]"`.
  - Its rebuild stamp hashes only `brandos/*.py`; new subpackages must be included or the plugin never rebuilds.
  - `pyproject.toml` lists packages explicitly; every new subpackage must be added.
  - Library users import `brandos.store` / `brandos.checks`: keep those paths importable.
  - The studio reads brands through the store; it must see the resolved sub-brand view too.
- Frozen surfaces touched: brandos/server.py, brandos/models.py (extends, schema_version, Company/Person models),
  .claude-plugin/**, brand record format -> one CR per lane.
- New gate: import the core in a venv without `mcp` (FR-P0-01/02).
- Lanes (provisional, architect confirms): A adapters + packaging + launcher; B brandos.toml + company rules +
  company.yaml; C store layout, repo-root discovery, extends resolver, projects folder; D CLI init / brand new /
  review / migrate; E docs. D depends on B and C models; E last.

### Open questions
- OQ-P0-01 Physically move core modules into brandos/core/? Fallback: no. Keep module paths, move only the server into
  brandos/adapters/mcp.py with brandos/server.py as a thin re-export. // OQ-P0-01 assumption
- OQ-P0-02 Where is the company root found? Fallback: as FR-P0-06. // OQ-P0-02 assumption
- OQ-P0-03 Role names. Fallback: founder, creative-director, brand-manager, designer, agency, ai-agent; recorded only.
  // OQ-P0-03 assumption
- OQ-P0-04 Does a sub-brand inherit the parent's rivals and strategy? Fallback: rivals yes, strategy only where the
  child leaves a field empty. // OQ-P0-04 assumption
