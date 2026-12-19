# RESUME - maintained by the company. Where we are and what happens next.

## Where we are (2026-12-19)
- Owner's complete plan saved as `docs/PLAN.md`. Order: Wave 0 (patterns) -> Wave 1 (Phase 0) -> Wave 2 (Brand
  Builder, Phase 0.5) -> Wave 3 (test set) -> Wave 4 (projects, submissions).
- **Wave 0 shipped** (ad53d61, self-built, auditor SHIP; 2 low findings fixed, 2 noted): patterns, check_pattern,
  review_design, get_patterns. 24 MCP tools, 169 rules, 127 tests, version 0.2.0 in pyproject and plugin.json.
- Gates (all blocking): `models`, `tests` (`.venv/bin/python -m pytest -q`), `agents-sync`. Ladder GREEN.
- **Wave 1 waist shipped** (3d022bd..18a8842): models, seams, ADR-001..006 (accepted), CR-2 + Amendment 1, gates
  no-mcp / single-writer / seams wired. Audit SHIP-WITH-FIXES; all 10 findings fixed and re-verified. 208 pass, 11 xfail.
- **Wave 1 shipped** (lanes A, B, C merged; each audited SHIP-WITH-FIXES, all fixes re-verified): MCP is an optional
  extra (brandos/adapters/mcp.py, service.py), wheel ships data, launcher builds from a clean copy; brandos.toml,
  company rules, company.yaml, WCAG contrast floor (CR-5); company-root discovery, sub-brands resolved at read time,
  projects folder, migrate. Version 0.3.0. 377 tests pass, 5 xfail (lane D golden + cli config call).
- **Next: Wave 2** - lane D (CLI init / brand new / review / migrate / validate, scaffold.py), then lane E (docs,
  CHANGELOG incl. plugin lookup change). Carry into D: `validate` must load rules so unknown off ids fail loudly;
  studio `_art_flags` should honour switched-off rules; drop the cli.py CONFIG_OFFENDERS xfail when D passes config.
- Not yet done: run the plugin launcher once inside a real Claude Code session.
- CEO discovery decisions: no git root -> cwd only; walk never passes $HOME; explicit brands folder -> settings from
  BRANDOS_CONFIG or the brands folder's parent, never cwd.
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
