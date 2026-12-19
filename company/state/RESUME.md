# RESUME - maintained by the company. Where we are and what happens next.

## Where we are (2026-12-19, adopted by /company-init)
- Brand OS: Python MCP server + CLI + studio engine, ~4k LOC, 8 commits on `main`, no CI.
- Gates (all blocking): `models`, `tests` (`.venv/bin/python -m pytest -q`, 109 pass), `agents-sync`
  (`company/checks/agents_in_sync.py`). Ladder is GREEN.
- 11 frozen surfaces registered (brand records, rules evidence/audit, MCP tool surface, schemas, generated agents,
  plugin manifest). Changes need a CR in `company/change-requests/`.
- No open specs or briefs. Next: `/company` with the owner's next request.

## Spawn facts
- Run Python via `.venv/bin/python`; system python3 lacks `mcp`.
- After editing `studio/agents.yaml`, run `.venv/bin/python scripts/gen_agents.py`.
- Never run `brandos approve/reject/rollback`; never hand-edit brand record files (AGENTS.md policy).
- Agents verifying brand behaviour use a temp `BRANDOS_BRANDS` dir, never the bundled `brands/sample`.

## Debt (red or unchecked today; not a silent pass)
- **lint/typecheck not gated:** ruff and mypy are configured in `pyproject.toml` but not installed in `.venv`, and
  not in the `dev` extra. Add them to `dev`, install, then add gates (expect a first-run cleanup).
- **Evidence not re-verifiable:** `rules/verify_evidence.py` needs book texts that are not in the repo.
- **No CI:** gates run locally only.
- **pip-audit:** not installed; dependency audit unchecked.
