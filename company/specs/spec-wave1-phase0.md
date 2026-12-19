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
  `BRANDOS_BRANDS` still wins when set. With no git root above cwd only cwd itself is checked, and the walk never
  looks above `$HOME`. Company settings come from the same place as the brands: when the brands folder is named
  (`Store(brands=...)` or `BRANDOS_BRANDS`), the company root is BRANDOS_CONFIG's folder if set, else the brands
  folder's parent when it holds brandos.toml, else none; nothing is discovered from cwd then. (CEO decision 6a/6b,
  2026-12-19.) // OQ-P0-02 assumption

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
_Architect pass: 2026-12-19, branch `task/wave1-waist`. Options memo: `company/specs/options-wave1-phase0.md`
(recommended: resolve in the store at read time). Decisions: `company/adr/ADR-001` to `ADR-006` (proposed)._

### Known hazards
- `scripts/brandos-mcp` installs `-e "$ROOT"`; it must install `"$ROOT[mcp]"`.
- Its rebuild stamp hashes only `brandos/*.py`; it must hash `brandos/**/*.py` or the plugin never rebuilds.
- `pyproject.toml` lists packages explicitly; `brandos.adapters` must be added.
- Library users import `brandos.store` / `brandos.checks`: those paths stay (ADR-001).
- The studio reads brands through the store, so it sees the resolved sub-brand view with no studio change (ADR-004).
- `tests/test_fixes.py` patches `brandos.server.store`: `brandos/server.py` must alias the adapter module in
  `sys.modules`, not star-import it (ADR-001).
- Every store write path (`propose`, `preview`, `approve`, `reject`, `rollback`) starts from `store.core()` today. Once
  `core()` resolves, a write from it would copy the parent into the child: writes must start from `Store.own()`
  (ADR-004). `Core.extends` is excluded from dumps so this can never also add `extends: null` to a main brand.
- `.claude-plugin/plugin.json` sets `BRANDOS_BRANDS`, which outranks company-root discovery: lane A removes it and
  the launcher starts in the project folder (ADR-003).
- A non-editable `pip install brandos` has no `rules/`, `art/`, `studio/*.yaml` or `brands/sample` today: `ROOT` is
  the package's parent. FR-P0-02 is false until lane A packages the data (OQ-P0-09).
- The program repo must never hold `brandos.toml` at its root (it would become a company root for its own tests).
- Existing tests' hermetic fixtures do not clear `BRANDOS_CONFIG`; `tests/conftest.py` (integrator-owned, frozen)
  clears `BRANDOS_CONFIG` and `BRANDOS_HOME` for every test, so the old files stay untouched (BR-P0-03).
- `Core` refuses an `extends` key on input; the resolver sets it with `model_copy`. Until lane C lands, `store.core()`
  refuses a sub-brand file with "sub-brands need a newer Brand OS" instead of reading it as a full brand.

### The narrow waist (landed on `task/wave1-waist`)
Modules interact through these three surfaces and nothing else.
1. **Schema** - `brandos/models.py` (ADR-002): `Core` (+ `extends`, never dumped), `SubBrand`, `BrandRef`, `Config`,
   `ContrastLimits`, `Thresholds`, `RuleSettings`, `Reviewer`, `Company`, `Person`, `Role`, `PersonType`; data
   constants `SCHEMA_VERSION`, `STATUS_ORDER`, `MAX_EXTENDS_DEPTH`. Shared error: `brandos/errors.py` (`BrandError`,
   re-exported by `brandos.store`).
2. **Contracts** - the seam signatures pinned by `tests/test_waist.py::test_seam_signatures`:
   `layout.find_company_root(start)`, `layout.company_root_beside(brands)`; `inherit.parent_chain(brand, extends_of)`, `inherit.overlay(parent, child)`;
   `config.load_config(root)`, `company_rule_files(root, config)`, `check_rule_ids(config, known)`,
   `active_rules(rules, config)`, `active_findings(findings, config)`, `load_company(root, brand_ids)`;
   `Store(root, brands, company)`, `.company_root`, `.config`, `.company()`, `.core(brand)` (resolved),
   `.own(brand)` (as stored), `.lineage(brand)`, `.projects(brand)`, `.new(brand, name, extends)`,
   `.new_company(root, company)`, `.migrate(brand)`; `check_core/check_design/check_pattern(..., config)`;
   `home.program_home()`. Plus the two contracts below.
3. **Kernel** - `brandos/store.py`: the only writer of brand files and company.yaml (ADR-006), owner of every
   transition (propose, approve, reject, rollback, migrate), of sub-brand resolution (ADR-004) and of the company
   level (ADR-003, ADR-005). Extension points, so adding a lane never edits the kernel: company rule folders
   (`config.company_rule_files`), switched-off rules (`config.active_rules`), settings (`Store.config`), resolution
   (`inherit.overlay`), discovery (`layout.find_company_root`), data location (`home.program_home`). Already wired;
   lanes fill the bodies.

**Output contract (FR-P0-10).** Every connector result about one brand carries `"brand"`, `"version"` and
`"lineage": [{"id", "version"}, ...]`, child first; a main brand has one entry. `review()` adds `lineage`
(lane C); `service.py` functions add it for get_brand, get_tokens, check_palette, check_design (lane A); the CLI
prints it (lane D).

**CLI contract (cross-slice fallback; the golden test pins it).**
- `brandos init <id> [--name NAME]` - in the current folder; refuses a non-empty folder.
- `brandos brand new <id> [--extends PARENT] [--name NAME]` - in the current company repo.
- `brandos review <brand> [--pattern ID] [--colors HEX ...] [--fonts NAME ...] [--pairs FG:BG[:use] ...] [--size WxH]
  [--format md|json]` - json prints exactly the `review()` dict; exit 1 on a code-check error.
- `brandos validate [<brand>]` - with no brand: brandos.toml, company.yaml and every brand.
- `brandos migrate [<brand>]` - with no brand: every brand and company.yaml.
- Existing commands (`new`, `approve`, `reject`, `rollback`, `history`, `proposals`, `art`, `studio`) unchanged.

### Ownership map
Directory-disjoint by construction: every path has one owner for the wave. Anything unlisted is read-only to
every lane. Each lane also owns `MODULE.md` beside its files where the brief asks for one.

| Lane | Owns (writes) | Reads only (shared) | FRs |
|---|---|---|---|
| A adapters + packaging | `brandos/adapters/**` (new), `brandos/server.py` (CR-3), `brandos/service.py` (new), `brandos/home.py`, `pyproject.toml`, `scripts/brandos-mcp`, `.claude-plugin/**` (CR-3), `tests/test_adapters.py` (new) | waist; `brandos/store.py`, `review.py`, `checks.py` | FR-P0-01, 02, 10 (MCP side); BR-P0-01, 02 |
| B company settings | `brandos/config.py`, `brandos/checks.py`, `brandos/studio/engine.py` (the whole file, for the wave: `_palette_flags` at lines 347-373 holds threshold and rule-citing logic that must read `store.config` and drop off rules), `tests/test_config.py` (new) | waist; `store.py` (calls into config.py are already wired) | FR-P0-03, 04, 05; BR-P0-02 |
| C layout + inheritance (kernel) | `brandos/store.py`, `brandos/layout.py`, `brandos/inherit.py`, `brandos/review.py`, `tests/test_layout.py`, `tests/test_inherit.py` (new) | waist; `config.py` | FR-P0-06, 07, 08, 09, 10 (store and review), 14 (store side); BR-P0-03, 04 |
| D command line | `brandos/cli.py`, `brandos/scaffold.py` (new), `tests/test_cli.py` (new) | waist; everything above | FR-P0-11, 12, 13, 14 (CLI); CLI side of 05 and 10; BR-P0-01 |
| E docs | `docs/**` except `docs/PLAN.md`, `README.md`, `CHANGELOG.md` (new), `tests/test_docs.py` (new) | everything | FR-P0-15 |
| CEO / integrator | `brandos/models.py`, `brandos/errors.py`, `tests/test_waist.py`, `tests/test_golden_phase0.py`, `tests/test_gates.py`, `tests/conftest.py`, `company/**`, `docs/PLAN.md`, `AGENTS.md`, `CLAUDE.md`, `agents/**`, `studio/agents.yaml` | - | - |
| Nobody (read-only) | `brandos/color.py`, `brandos/art.py`, `brandos/__init__.py`, `brandos/studio/{models,agent_cli,dashboard,__init__}.py`, `rules/**`, `art/**`, `studio/*.yaml`, `tests/test_brandos.py`, `tests/test_fixes.py`, `tests/test_studio.py`, `tests/core.yaml`, `brands/**` (owner only) | - | BR-P0-03 |

Seams each lane guarantees upstream:
- A guarantees: `brandos.server` and `brandos-mcp` behave as today plus `lineage`; tool names and parameters are
  unchanged (24 tools); no adapter holds brand logic that `service.py` or `review.py` does not.
- B guarantees: with no brandos.toml every check result is byte-identical to today; `Store.config` never raises
  for a missing file; every BrandError names the file and the key.
- C guarantees: `store.core()` returns a valid `Core` for every brand; `own()` is the only write-path input;
  `lineage()` is child first; a main brand behaves exactly as today.
- D guarantees: no new command approves, rejects or rolls back; `init` and `brand new` write brand files and
  company.yaml only through the store.

Dependencies: A, B and C depend only on the waist and run in parallel. D needs B and C merged (real company loading,
`Store.new(extends=)`, `new_company`, `migrate`). E needs D's command surface; it may draft in parallel with D and
exits after D.

### Wave plan and hard exit criteria
Every criterion is green on `main` (CEO's ladder on integrated main) before the next wave's leads spawn.

**Wave 0 - the waist (architect; this branch).**
- W0-1 `tests/test_waist.py` green: schema round-trips and rejections, a core dump byte-identical to main's
  (sha256 pinned), `Core` refusing `extends` on input, seam signatures, negative space (no MCP tool reaches a
  deciding operation through any module it imports; only `cli.py`, `store.py`, `studio/engine.py` name one, by
  attribute, alias or getattr), every check call outside `checks.py` passing `config` (server.py and cli.py xfail
  until lanes A and D).
- W0-1b `tests/test_gates.py` green: each gate goes red on every planted idiom (12 write idioms, 3 narrow
  allowances, 11 static import idioms, 1 hidden runtime import).
- W0-2 the 127 existing tests pass unchanged.
- W0-3 `tests/test_golden_phase0.py` collected; all 9 tests xfail at a stubbed seam (no fixture error), checked with
  `pytest --runxfail tests/test_golden_phase0.py` failing only on stub results.
- W0-4 `company/checks/no_mcp_import.py` and `company/checks/single_writer.py` green; each goes red on a planted
  violation (done by the architect; the CEO repeats one before wiring).
- W0-5 ADR-001 to ADR-006 accepted by the CEO; CR-2 applied (frozen-surfaces.json delta below).
- **Wave 0 acceptance (kernel sufficiency):** every golden-path step is written against waist surfaces only, and a
  scratch run that replaced only stub bodies (discovery, config load, company rule files, off filtering) passed the
  settings path end to end through the already-wired store and review calls. Lanes start only when W0-1 to W0-5 hold.

**Wave 1 - lanes A, B, C in parallel.**
- A exits when: `python -m brandos.server` and `brandos-mcp` serve 24 tools (existing stdio test green);
  `tests/test_adapters.py` proves importing `brandos.adapters.mcp` with `mcp` blocked exits with one line containing
  `pip install 'brandos[mcp]'`; `mcp` is only in `[project.optional-dependencies] mcp`; the launcher installs
  `"$ROOT[mcp]"`, hashes `brandos/**/*.py` and plugin.json no longer sets `BRANDOS_BRANDS`; a wheel built from the
  repo and installed without `-e` into a temp folder (deps from `.venv`) runs `brandos validate sample` from an
  empty folder with no `BRANDOS_HOME`; get_brand, get_tokens, check_palette, check_design results carry `lineage`;
  every check call passes `store.config` (the server.py case of `test_every_check_call_passes_config` passes and
  the CEO removes its xfail); no-mcp gate green.
- B exits when: `tests/test_config.py` proves each FR-P0-03/04/05 rule, including: bad TOML and unknown keys name
  the file and key; an unknown id in `rules.off` is a BrandError naming it; a company rule loads and a clash with a
  built-in id names both files; a rule folder outside the root is refused; a raised contrast threshold turns a
  passing pair into an error in `check_core` and `check_design`; company.yaml with role `boss` names the allowed
  roles, an unknown brand id is named; negative space: for every rule id cited by a Finding in `checks.py`
  (collected from the source, not hand-listed), switching it off yields zero findings citing it from every check
  function and from the studio's palette flags; `Store.config` reads brandos.toml at most once per `review()` call
  (a test counts `load_config` calls), cached inside `config.py` by file mtime.
- C exits when: `tests/test_layout.py` proves BRANDOS_CONFIG wins, the walk stops at the git root, BRANDOS_BRANDS
  still wins, and no root gives today's order; `tests/test_inherit.py` proves per-key overlay, list replacement,
  strictest status, unknown parent, a two-brand cycle named in full, 3 ancestors accepted and 4 refused; negative
  space: every field of `Core.model_fields` appears in the overlay table the test holds, so a new Core field fails
  until someone decides how it inherits; approve, reject and rollback on a sub-brand leave `extends` and no parent
  key in its file; every store path that starts from `core()` today gets a sub-brand test that it starts from
  `own()` for writes or reads the resolved view on purpose: `propose` (line 512), `preview` (559), the interrupted-
  approval resume branch of `approve` (595), `approve`'s `old` passed to `_snapshot` (605, history must keep the
  child's own record), `reject` (622, version only), `rollback_preview` (637, and its validation of the history
  copy as a `Core`, which must accept a `SubBrand` copy), `retired_colors` (479, whole chain), `patterns` (452,
  parent patterns plus child's); discovery: no git root above cwd checks cwd only, the walk never passes `$HOME`,
  with `brands=` or BRANDOS_BRANDS the root is BRANDOS_CONFIG's folder, else the brands folder's parent holding
  brandos.toml, else none and cwd is never searched; one discovery walk per `review()` call (a test counts
  `find_company_root` calls); `test_store_refuses_a_sub_brand_until_resolution_lands` is replaced by CR with its
  resolved counterpart; the store's writers stay module functions (`_write`, `_write_new`) so the golden write
  test can record them; `migrate()` is a no-op on current files and refuses `schema_version: 2`; golden tests
  `test_company_root_is_found_from_below`, `test_sub_brand_reads_resolved_and_file_stays_partial`,
  `test_sub_brand_changes_touch_only_the_child` pass and the CEO removes their markers.
- Wave 1 integrated: with A, B and C on main, golden tests `test_company_settings_and_people_load` and
  `test_review_uses_resolved_view_and_company_settings` pass and lose their markers; full ladder green.

**Wave 2 - lane D, then lane E.**
- D exits when: `tests/test_cli.py` proves init's file list, its refusal of a non-empty folder, a CI workflow that
  runs `brandos validate`, CODEOWNERS covering `brands/**` and `company.yaml`; `brand new` refuses an existing id;
  `review` prints md and json and exits 1 on a code error; `validate` with no brand reads company.yaml; `migrate`
  runs; every check call passes `store.config` (the cli.py case of `test_every_check_call_passes_config` passes);
  the four remaining golden tests pass and lose their markers, including
  `test_init_writes_brand_files_only_through_the_store`, which lists every file `init` and `brand new` write and
  proves brand files and company.yaml come only from store.py's writers; single-writer gate green with
  `scaffold.py` limited to `write_text` and `mkdir`.
- E exits when: the three docs pages and CHANGELOG exist; `tests/test_docs.py` proves every `brandos <command>` shown
  in docs is a real subcommand.
- Wave 2 integrated (program done): no `@pending` marker left in `tests/test_golden_phase0.py`; trace gate green for
  this spec; full ladder green.

### Gate ladder (proposed `company/gates.config` entries)
Wire `no-mcp`, `single-writer` and `seams` at Wave 0 merge (green today); wire `trace-p0` and `golden-p0` at
Wave 2 exit (red until then by design).
```json
{"name": "no-mcp", "command": ".venv/bin/python company/checks/no_mcp_import.py", "blocking": true},
{"name": "single-writer", "command": ".venv/bin/python company/checks/single_writer.py", "blocking": true},
{"name": "seams", "command": "python3 .claude/hooks/seam_check.py", "blocking": true},
{"name": "trace-p0", "command": "python3 .claude/hooks/trace_check.py --spec company/specs/spec-wave1-phase0.md", "blocking": true},
{"name": "golden-p0", "command": "! grep -q '^@pending' tests/test_golden_phase0.py", "blocking": true}
```
Negative-space tests (generated complements of allow-tables): no MCP tool name contains a deciding verb and only
three modules make deciding calls (`tests/test_waist.py`); only allow-listed modules write files
(`single_writer.py`); only adapters import `mcp` (`no_mcp_import.py`); every finding rule id can be switched off
(lane B); every Core field has an inheritance rule (lane C). The golden path (`tests/test_golden_phase0.py`) is
integrator-owned: lanes extend it through their report, the CEO merges.

### Frozen-surface registry (delta; CEO applies via CR-2)
Add to `surfaces[]` in `company/frozen-surfaces.json`:
- `brandos/errors.py` - shared exception every module raises; a rename breaks callers in every lane. Guard: commit
  guard + `test_brand_error_is_shared`.
- `tests/test_waist.py` - the waist's contract; lanes may not weaken it. Guard: commit guard + guard_tests.
- `tests/test_golden_phase0.py` - integrator-owned composition proof. Guard: commit guard + `golden-p0`.
- `tests/test_brandos.py`, `tests/test_fixes.py`, `tests/test_studio.py` - BR-P0-03 says they pass unchanged.
  Guard: commit guard + guard_tests.
- `company/checks/no_mcp_import.py`, `company/checks/single_writer.py` - gate scripts; editing one moves a wall.
  Guard: commit guard.
- `tests/test_gates.py`, `tests/conftest.py` - planted-violation proof for the gates; shared test setup. Guard:
  commit guard + guard_tests (CR-2 Amendment 1).
Existing entries stay; `brandos/models.py` keeps its entry (now also the company schema). Proposed for after Wave 2:
freeze `brandos/store.py` (single writer and kernel) once lane C's work is integrated.

### CRs
- CR-2 (`company/change-requests/CR-2-wave1-waist.md`): models.py additions, store/checks/review seams, registry delta.
- CR-3 (lane A files it before its first commit on those paths): `brandos/server.py` becomes an alias of
  `brandos/adapters/mcp.py`; `.claude-plugin/plugin.json` drops `BRANDOS_BRANDS`, version bump.
- Lanes B to E touch no frozen surface. A lane that needs a waist change files a CR and waits.

### Open questions
- OQ-P0-01 Physically move core modules into brandos/core/? Fallback: no. Keep module paths, move only the server into
  brandos/adapters/mcp.py with brandos/server.py as a thin re-export. // OQ-P0-01 assumption
- OQ-P0-02 Where is the company root found? Decided by the CEO 2026-12-19: as FR-P0-06, including the no-git-root,
  `$HOME` and named-brands-folder rules. // OQ-P0-02 assumption
- OQ-P0-03 Role names. Fallback: founder, creative-director, brand-manager, designer, agency, ai-agent; recorded only.
  // OQ-P0-03 assumption
- OQ-P0-04 Does a sub-brand inherit the parent's rivals and strategy? Fallback: rivals yes, strategy only where the
  child leaves a field empty. // OQ-P0-04 assumption
- OQ-P0-05 Which files carry `schema_version`? Fallback: core.yaml, patterns.yaml and company.yaml (required),
  brandos.toml (optional, default 1). Proposals, decisions and history copies take the version of their brand's
  core.yaml; `decisions.yaml` stays a plain list. Adding `extends` does not bump the version: an older program
  refuses a sub-brand file loudly (unknown key), it never misreads one. // OQ-P0-05 assumption
- OQ-P0-06 What is "a chain deeper than 3"? Fallback: a brand may have at most 3 ancestors
  (`MAX_EXTENDS_DEPTH = 3`); a 4th is an error. // OQ-P0-06 assumption
- OQ-P0-07 A child overrides a key the parent locked: what status does the resolved item have? Fallback: the
  strictest status in the chain (`STATUS_ORDER`), so it stays locked and changing it needs evidence. // OQ-P0-07 assumption
- OQ-P0-08 How do list sections inherit, and can a child remove a parent key? Fallback: `pairs` and `competitors`
  replace the parent's list when the child sets them, else inherit; no removal of parent keys in this wave.
  // OQ-P0-08 assumption
- OQ-P0-09 Where does a non-editable install find rules, art, studio data and the sample template? Fallback: lane A
  ships them in the wheel and extends `home.program_home()` to find them; `BRANDOS_HOME` and the source checkout
  keep priority. // OQ-P0-09 assumption
