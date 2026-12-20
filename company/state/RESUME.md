# RESUME - maintained by the company. Where we are and what happens next.

## Where we are (2026-12-19)
- Owner's complete plan saved as `docs/PLAN.md`. Order: Wave 0 (patterns) -> Wave 1 (Phase 0) -> Wave 2 (Brand
  Builder, Phase 0.5) -> Wave 3 (test set) -> Wave 4 (projects, submissions).
- **Wave 0 shipped** (ad53d61, self-built, auditor SHIP; 2 low findings fixed, 2 noted): patterns, check_pattern,
  review_design, get_patterns. 24 MCP tools, 169 rules, 127 tests, version 0.2.0 in pyproject and plugin.json.
- Gates (all blocking): `models`, `tests` (`.venv/bin/python -m pytest -q`), `agents-sync`. Ladder GREEN.
- **Wave 1 waist shipped** (3d022bd..18a8842): models, seams, ADR-001..006 (accepted), CR-2 + Amendment 1, gates
  no-mcp / single-writer / seams wired. Audit SHIP-WITH-FIXES; all 10 findings fixed and re-verified. 208 pass, 11 xfail.
- **Phase 0 shipped (2026-12-19).** Waist + lanes A (MCP optional extra, wheel data, launcher), B (brandos.toml,
  company rules, company.yaml, WCAG floor), C (discovery, sub-brands at read time, projects, migrate), D (CLI init,
  brand new, review, validate, migrate; exit codes 0/1/2), E (3 docs pages, CHANGELOG, docs test). Every merge
  audited; all findings fixed or logged in WORRIES. 460 tests; gates: models, tests, agents-sync, no-mcp,
  single-writer, seams, trace-p0, golden-p0. Version 0.3.0 (unreleased). Spec in company/specs/shipped/.
- **Phase 0.5 Brand Builder, in progress (2026-12-20).** Spec `company/specs/spec-phase05-brand-builder.md`, ADR-007..011.
  Waist merged (800bba4; audit fixes under CR-7 Amendment 1). Wave 1 merged after audits: lane D (logo, book; fails
  closed), A (change-set kernel, resume by hash, asset writers, CR-9 reason on sets), C (palettes, 20 verified fonts),
  B (dialogues, name/voice/strategy checks; two audits). CR-10 aligned the golden tests; store.py and fonts.yaml
  frozen. Lane E (MCP tools 24->36, `brandos builder`, person commands, book, skill, docs, 0.4.0; CR-8, CR-11
  approved) is on task/bb-lane-e, in audit. After it merges: remove the 2 lane E golden markers, wire gates trace-bb
  and golden-bb, ship the spec. Next phase after that: Phase 1 test set (docs/PLAN.md).
- CEO decisions in Phase 0.5 (owner may veto): the name typed at init counts as approved; a sub-brand cannot clear an
  inherited list; staleness reads only the brand's own decisions; check_logo fails closed; a kept lead gets no change.
- Owner question open: may a brand with no approvals yet be fully editable? Default no (agent cites the person's answers
  as evidence for locked items, OQ-BB-09).
- Hook log: copy a worktree's adherence.log additions into main's log before removing the worktree.
- **Owner decisions open:** publish `brandos` to PyPI and push main to GitHub (both outward; ask first). Owner to run
  the plugin once in a real Claude Code session.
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
