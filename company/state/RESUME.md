# RESUME - maintained by the company. Where we are and what happens next.

## Where we are (2026-12-19)
- Owner's complete plan saved as `docs/PLAN.md`. Order: Wave 0 (patterns) -> Wave 1 (Phase 0) -> Wave 2 (Brand
  Builder, Phase 0.5) -> Wave 3 (test set) -> Wave 4 (projects, submissions).
- **Wave 0 shipped** (ad53d61, self-built, auditor SHIP; 2 low findings fixed, 2 noted): patterns, check_pattern,
  review_design, get_patterns. 24 MCP tools, 169 rules, 127 tests, version 0.2.0 in pyproject and plugin.json.
- Gates (all blocking): `models`, `tests` (`.venv/bin/python -m pytest -q`), `agents-sync`. Ladder GREEN.
- **Next: Wave 1** (`company/specs/spec-wave1-phase0.md`, DRAFT, program). Architect pass first: adapter boundary,
  brandos.toml/company.yaml models, extends resolver, ownership map, lanes. Then SPEC-READY and lanes.
- Owner decisions taken as defaults (veto any time): sub-brand inheritance resolved at read time; projects folder
  reserved now, project commands in Phase 2; roles recorded not enforced; nothing new approves.

## Audit notes left open (wave0, low)
- review_design fails loudly when patterns.yaml is invalid even if no pattern is named (intentional).
- not_checked wording changed from the branch ("so they were not checked").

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
