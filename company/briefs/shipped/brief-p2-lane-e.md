# BRIEF: p2-lane-e

_Type: program-workstream. Date: 2026-12-21. Wave 2 of Phase 2._

**Spec: `company/specs/spec-phase2-projects.md`** - read it in full, both parts. Your lane is **E, the surface**.
Your exit criteria are the "E exits when" paragraph; your guarantees the "E guarantees" line; the command and tool
names, parameters and results are in the connector contract in Part 2. Also read ADR-012..024 (accepted), CR-13,
CR-14, CR-15, CR-16 (approved for you), `brandos/projects/MODULE.md`, CLAUDE.md, AGENTS.md, company/METHOD.md, and
the shipped Phase 0.5 lane E brief (`company/briefs/shipped/brief-bb-lane-e.md`) for how the last surface was built.

Lanes A, B and C are merged: build on their real code. The 13 golden tests still `@pending` in
`tests/test_golden_p2.py` are yours to make pass; you may not edit that file (the CEO unmarks them at merge).
Notes from earlier lanes you need:
- brief_md / brief_html take no person: the caller (you) must refuse a project the person may not see
  (policy.visible_projects) before building a brief.
- checks.check_project needs the raw `Store.project`; check_submission takes `project` (CR-14); validate must
  print every Phase 2 finding and exit 1 on an error.
- `brandos init` writes `.gitignore` with `.brandos-tmp/` (only that line in scaffold.py).
- Decisions: the typed confirmation is the latest revision's full path `brand/project/s<n>/r<k>`.
- The negative space in tests/test_p2_waist.py (no dynamic dispatch, import allow-list, writer closure, tool names)
  must stay green with your new code.

## You own
- `brandos/service.py`, `brandos/cli.py`, `brandos/adapters/mcp.py`, `brandos/adapters/MODULE.md`,
  `brandos/__init__.py` (`__version__ = "0.5.0"`), `brandos/scaffold.py` (the `.gitignore` line only),
  `pyproject.toml` (version), `scripts/brandos-mcp`
- `.claude-plugin/plugin.json` (version only, CR-16)
- `tests/test_fixes.py` (CR-16 change only), `tests/test_adapters.py`, `tests/test_cli.py`, `tests/test_cli_projects.py` (new)
- `skills/projects/**` (new), `docs/**` except `docs/PLAN.md`, `CHANGELOG.md`, `README.md`
- a new "Projects and submissions" section of `AGENTS.md` (only that section)
- `brandos/server.py` only if the tool list lives there (CR-16)

Executed by one developer. Never write under brands/. Never run brandos approve/reject/rollback or a submission
decision yourself outside temp test companies. Keep company/state/adherence.log (commit it). Report each exit
criterion with its test, the golden results, gate results, and anything that blocked you.
