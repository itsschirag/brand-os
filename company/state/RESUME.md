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
- **Phase 0.5 Brand Builder SHIPPED (2026-12-20).** Spec in company/specs/shipped/, ADR-007..011. Waist + lanes A
  (change-set kernel, resume by hash, asset writers), B (dialogues, name/voice/strategy checks), C (palettes, 20
  verified fonts), D (logo fails closed, book), E (36 MCP tools, `brandos builder`, person commands, `book`, skill,
  docs). Every lane audited; CR-7..CR-11 approved, CR-12 rejected. Gates added: trace-bb, golden-bb. Version 0.4.0
  (unreleased). store.py and fonts.yaml frozen.
- **Phase 1 test set SHIPPED (2026-12-21).** `testset/` builds the made-up company Larkspur (2 fictional rivals)
  through Store only; 20 samples with expectations written before the runner; `scripts/run_testset.py` (exit 0 match,
  1 mismatch or Brand OS refusal, 2 bad input, 3 crash). Routing has teeth (not_routed, pattern_rules,
  for_people_first); contrast boundaries per use; values-vs-SVG pair check. `tests/test_testset_mutants.py` plants 26
  bugs, each must fail the set. Audit SHIP-WITH-FIXES, all fixed; CEO's 3 contrast plants caught. Gate `testset` added.
- **Phase 2 waist SHIPPED to main (2026-12-21, 52ecf79).** Audits: 7f70178 HALT (13 findings), 48dc51b
  SHIP-WITH-FIXES (6), fixes in 64f9445 verified by CEO (audit plant scripts all caught; mutants 31/33, m07 and m08
  left to lane A). CR-13 approved, registry delta and item 4 applied; ADR-012..024 accepted.
- **Phase 2 Wave 1 merged (2026-12-21):** lanes B (ed535da), C (c81ae62), A (de25f15), each audited
  SHIP-WITH-FIXES and fixes verified by the CEO (own plants plus the auditors' attack scripts). CR-14
  (check_submission takes project), CR-15 (locked pattern wins on a shared id). 44 golden tests unmarked: 63 pass,
  13 pending need lane E.
- **Phase 2 projects and submissions SHIPPED (2026-12-22).** p2-integ merged (b3f771e). Lane E (CLI project /
  submit / submission / exception commands, 6 MCP tools to 42, service.py, docs, skills/projects, AGENTS section,
  0.5.0; CR-16, CR-17) audited SHIP-WITH-FIXES: HIGH leak of hidden projects through stored reviews, validate
  skipping submissions of a project with one bad file, submit_work copying files from brands/, migrate stopping on
  one bad file, unknown --as listing everyone, --out through a hard link. All fixed with tests; CEO reran the
  auditor's attack scripts (no leak, copy refused). F7 deferred to CR-18 (WORRIES 12). 13 golden tests unmarked;
  BR-P2-06 test added (tests/test_p2_stays_local.py); gates trace-p2 and golden-p2 wired. Spec and briefs in
  shipped/. Defaults kept: decider differs from any revision's submitter (OQ-P2-01); no exceptions on must-pass rules
  or locked patterns; decider_role recorded, a changed role only warns (OQ-P2-15).
- **Next:** Phase 3 per docs/PLAN.md. Open: CR-18; WORRIES 9 (rival colours in designs), 10 (book contrast uses
  fixed WCAG). Main pushed to origin by the owner (4cfe7d3, 2026-12-22).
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
