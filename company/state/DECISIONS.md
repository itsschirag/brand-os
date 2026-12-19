# DECISIONS - maintained by the company. Durable choices and their rationale.

## 2026-12-19 - Adoption (/company-init)
- Tests gate runs on `.venv/bin/python`: the detected `python3 -m pytest` would fail on a missing `mcp` import,
  measuring the environment, not the code.
- Added `agents-sync` gate (read-only render-and-compare) because `agents/*.md` are generated and hand edits drift.
- Did not install ruff/mypy/pip-audit into the venv: that changes the project's dependencies; left as owner-visible debt.
- Froze brand records, rules evidence/audit, MCP tool surface, schemas, generated agents and plugin manifest.
  `store.py`, `cli.py`, `checks.py`, `art.py`, studio engine and rule YAMLs stay unfrozen (active development).
