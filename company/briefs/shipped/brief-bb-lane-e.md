# BRIEF: bb-lane-e

_Type: program-workstream. Date: 2026-12-19._

**Spec: `company/specs/spec-phase05-brand-builder.md`.** Read it in full, especially Part 2:
- the connector contract (12 MCP tools, the CLI commands, and the person commands);
- the ownership map and the seams lane E guarantees;
- the Wave 2 exit criteria;
- the hazard "a repo pinned to 0.3.0 cannot read change-set records".

Also read:
- ADR-001..011 (accepted) and CR-7..CR-10;
- CLAUDE.md, AGENTS.md and company/METHOD.md;
- `brandos/builder/contracts.py`, `builder/README.md`, and the merged builder modules in `brandos/builder/`.

Lane E is the surface: it wires the merged Brand Builder (lanes A-D, on main) to the MCP server, the CLI, the skill and the docs.

## Decisions taken during Wave 1, which lane E must reflect
- **Name step (D3, CR-10).** It is approved unless an open proposal touches `name`. In the name dialogue, "keep" proposes nothing.
- **Sub-brands.** An empty use or avoid list changes nothing, and `palette_changes` never removes on a sub-brand.
- **Reasons (CR-9).** A set may carry `reason`, and a set that changes only the reason is valid.
- **Logos.** `check_logo` fails closed: anything it cannot check is an error that asks for a plain SVG.
- **The book.** `book_html` labels contrast floors as WCAG AA minimums. Pass the company Config only if you file a CR to the pinned signature; otherwise keep the label.
- **Interrupted approvals.** The store refuses approvals while one approval is interrupted, and the CLI approve finishes the interrupted one.
- **Change-set approval.** The interim approve screen in cli.py (CR-7 Amendment 1) is yours to replace with the final screen: every change with op, path, old, new, reason and evidence, then the typed id.

## You own
- `brandos/adapters/mcp.py`, `brandos/service.py`, `brandos/cli.py`
- `pyproject.toml`, `scripts/brandos-mcp`
- `.claude-plugin/**` (file CR-8 first, for the 0.4.0 bump)
- `tests/test_adapters.py`, `tests/test_cli.py`, `tests/test_cli_builder.py` (new)
- `skills/brand-builder/**` (new)
- `docs/**` except `docs/PLAN.md`
- `CHANGELOG.md`, `README.md`
- the "Building a brand" section of `AGENTS.md`

Everything else is read-only. That includes the frozen `brandos/store.py`, `builder/fonts.yaml`, models.py and the waist files. They change only through a CR in company/change-requests/: file the CR and stop on that point. Existing tests pass unchanged, except your own test_adapters.py and test_cli.py.

## Done means
- Lane E's Wave 2 exit criteria are met, each proven by a named test.
- The golden tests `mcp_builder_tools` and `cli_builder_commands` pass. Tell the CEO to remove their markers; do not edit test_golden_bb.py.
- Versions agree at 0.4.0.
- `bash company/run-gates.sh` is green.
- Commit on your branch and do not merge. Report: commits, criteria mapped to tests, deviations, worries.
