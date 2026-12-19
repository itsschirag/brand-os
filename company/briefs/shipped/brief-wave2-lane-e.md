# BRIEF: wave2-lane-e

_Type: program-workstream. Date: 2026-12-19._

**Spec: `company/specs/spec-wave1-phase0.md`** - read it in full, especially FR-P0-15 and lane E's exit criteria in
Part 2. Also read `docs/PLAN.md` (sections 2-5, 9), README.md, AGENTS.md, CLAUDE.md, company/METHOD.md, the ADRs, and
`brandos/adapters/MODULE.md`. Read `brandos/cli.py` and `brandos/scaffold.py` for the real commands and flags.

Lane E - docs for Phase 0. Plain, short wording (CLAUDE.md style rule). Three pages:
- `docs/use-the-whole-thing.md`: `brandos init`, the company repo layout, brandos.toml (rules off, thresholds and the
  WCAG floor, company rule folders), company.yaml people and roles (recorded, not enforced yet), sub-brands with
  `brand new --extends`, validate, review, CI and CODEOWNERS, and approval staying with a person in their terminal.
- `docs/add-to-your-stack.md`: Python library (Store, review, checks, service), CLI in a pipeline (review --format
  json, exit codes), MCP as the optional `brandos[mcp]` extra, the plugin. Importing the MCP adapter without the extra
  exits the process: never import it optionally.
- `docs/upgrade.md`: semver, `brandos migrate`, schema_version, how a newer schema is refused.
`CHANGELOG.md` (new, keep-a-changelog style): 0.3.0 (Phase 0: everything in this spec) and 0.2.0 (patterns,
review_design, studio). Under 0.3.0 "Changed": the plugin no longer pins brands to `.brand-os/brands`; the lookup
order from the project folder now applies, and a `.brand-os/brands` in a parent folder is now found.
README.md: short pointers to the three pages and CHANGELOG; correct any stale claim (tool count 24, install with
`pip install brandos` / `brandos[mcp]`). Do not rewrite the README beyond that.
`tests/test_docs.py`: every `brandos <command>` shown in README.md, CHANGELOG.md and docs/*.md (except docs/PLAN.md)
is a real subcommand with real flags (parse the CLI's argparse, do not hand-list). The test must name FR-P0-15 in a
docstring or comment so the trace gate finds it.

## You own
- `docs/use-the-whole-thing.md`, `docs/add-to-your-stack.md`, `docs/upgrade.md` (new)
- `CHANGELOG.md` (new)
- `README.md`
- `tests/test_docs.py` (new)

Never edit docs/PLAN.md, docs/studio/**, code, or brand records. Do not merge.

## Done means
Lane E exit criteria; `python3 .claude/hooks/trace_check.py --spec company/specs/spec-wave1-phase0.md` ok;
`bash company/run-gates.sh` green. Commit on your branch; report.
