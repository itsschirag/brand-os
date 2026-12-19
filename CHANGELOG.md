# Changelog

Every notable change to Brand OS. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and
Brand OS uses [semantic versioning](https://semver.org/). How to upgrade: [docs/upgrade.md](docs/upgrade.md).

## [0.3.0] - unreleased

Phase 0: a company can install Brand OS as a dependency and keep its brands in its own repo.

### Added

- `brandos init <id> [--name NAME]` starts a company brand repo in an empty folder: `brandos.toml`, `company.yaml`,
  `brands/<id>/` with `core.yaml`, `patterns.yaml` and `projects/`, `rules/`, a CI workflow that runs
  `brandos validate`, `CODEOWNERS` and a README.
- `brandos.toml` at the repo root: rules switched off by id, stricter thresholds (contrast per use, colour-blind
  distance, rival distance), company rule folders, and `[reviewer] ai = "none"`. Unknown keys and unknown rule ids
  are errors. Contrast can be raised, never set below WCAG 2.2 AA.
- Company rules: `*.yaml` rule files in the repo load beside the built-in rules. An id clash is an error.
- `company.yaml`: the company's name and people, with `id`, `name`, `role` (founder, creative-director,
  brand-manager, designer, agency, ai-agent), optional `type`, `brands` and `projects`. Roles are recorded, not
  enforced.
- Sub-brands: `extends: <brand>` in `core.yaml`, and `brandos brand new <id> [--extends PARENT] [--name NAME]`. A
  sub-brand reads its parent's values with its own on top; a key the parent locked stays locked. Up to 3 parent
  brands.
- `brands/<id>/projects/<project>/` folders: the store lists them and `brandos validate` counts them.
- `brandos review <brand>` gives the same review as the MCP tool `review_design`, as Markdown or JSON
  (`--format json`), with `--pattern`, `--colors`, `--fonts`, `--pairs`, `--size`, `--engine` and `--stage`. Exit
  codes: 0 passed, 1 a code check failed, 2 could not review.
- `brandos migrate [<brand>]` upgrades files to the current `schema_version`, keeping the old file in `history/`.
  Files newer than the installed Brand OS are refused.
- `brandos validate` with no brand checks `brandos.toml`, `company.yaml` and every brand.
- Results about a brand (`get_brand`, `get_tokens`, `check_palette`, `check_design`, `review_design` and the command
  line) name the brand, its version and each parent read (`lineage`).
- `BRANDOS_CONFIG` names a company repo's `brandos.toml` from anywhere.
- Docs: [Use the whole thing](docs/use-the-whole-thing.md), [Add to your stack](docs/add-to-your-stack.md),
  [Upgrade](docs/upgrade.md), and the plan in [docs/PLAN.md](docs/PLAN.md).

### Changed

- The MCP server is an optional extra: `pip install brandos` gives the library and the command line,
  `pip install 'brandos[mcp]'` adds the server. Without the extra, importing the server exits with one line naming
  that command. `brandos-mcp` and `python -m brandos.server` still start it, with the same 24 tools.
- The plugin no longer pins brands to `.brand-os/brands` in the project folder. It starts in the project folder and
  uses the normal lookup order from there: `BRANDOS_BRANDS`, then a company repo's `brands/`, then the nearest
  `.brand-os/brands`. A `.brand-os/brands` in a parent folder is now found.
- An installed (non-editable) Brand OS ships its rules, art, studio data and sample brand, so it works outside a
  source checkout.

## [0.2.0] - 2026-12-19

### Added

- Patterns in `brands/<id>/patterns.yaml`: how the brand looks for each recurring job, with tasks, channels, sizes,
  colours and fonts, must / free / avoid, and approved and discouraged examples.
- MCP tools `get_patterns` and `review_design`: a design review with code findings, the rules to judge, references
  to compare with and how to report. No score, and it approves nothing. 24 tools in all.
- The rule `follow-the-pattern` (169 rules).
- The studio: ten specialist agents that create, review, challenge and evaluate brand work, with 11 MCP tools,
  `brandos studio list | status | report | decide` and `brandos-studio`.
