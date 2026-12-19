# CR-7: bb-waist

_Requesting agent/task: architect / bb-waist. Date: 2026-12-19._
_Status: APPROVED_

## Frozen surface affected
- `brandos/models.py` (registry entry `brandos/models.py`)
- `company/frozen-surfaces.json` (registry delta below; the CEO applies it, the architect does not edit it)

## Why (cite the requirement)
FR-BB-01, FR-BB-06 (builder dialogue and font catalogue shapes), FR-BB-07 (Logo, LogoVersion), FR-BB-09 (change
sets), FR-BB-11 to FR-BB-13 (Rival, RivalExample), BR-BB-05 (existing records unchanged), BR-BB-06; spec Part 2
"Frozen surfaces touched"; ADR-002, ADR-007, ADR-009, ADR-010.

## Exact proposed change
1. `brandos/models.py`, additive only (diff on `task/bb-waist`):
   - `Decision.changes: list[Change] | None = None`. Decisions are dumped with `exclude_none=True`, so a decision
     without it dumps byte for byte as before (pinned by `tests/test_bb_waist.py` against fixtures written by main
     at 4c48ac5).
   - change sets: `ITEM_SECTIONS`, `NAME_PATH`, `CHANGE_SET_PATH = "+"`, `MAX_CHANGES = 60`, `ItemPath`,
     `SetPath`, `SetValue`, `AddItem`, `RemoveItem`, `ReplacePairs`, `ReplaceCompetitors`, `Change` (a
     discriminated union on `op`, and `path` for `replace`), `ChangeSet` (with read-only `path`, `old_value`,
     `new_value` properties), `AnyProposal`, `change_summary()`.
   - shared field types: `Url` (http/https with a host), `Day` (a real YYYY-MM-DD), `FileName` factory.
   - rivals and logo: `RIVAL_FILE_TYPES`, `LOGO_FILE_TYPES`, `MAX_ASSET_BYTES`, `ExampleKind`, `RivalExample`,
     `Rival`, `LogoKind`, `REQUIRED_LOGO_KINDS`, `LogoVersion`, `Logo`.
   - builder data: `Step`, `STEP_ORDER`, `DIALOGUE_STEPS`, `QuestionKind`, `BuilderQuestion`, `BuilderDialogue`,
     `FontCategory`, `FontLicense`, `Font`, `FontCatalog`.
   `Proposal`, `Core`, `SubBrand` and every other existing class, field and validator are unchanged.
2. `company/frozen-surfaces.json`: append to `surfaces[]`:
```json
    {
      "pattern": "brandos/builder/contracts.py",
      "why": "Phase 0.5 contract: builder result and answer shapes every lane returns and every adapter reads (ADR-011). Integrator-owned."
    },
    {
      "pattern": "tests/test_bb_waist.py",
      "why": "Phase 0.5 narrow-waist contract: schema, byte-identical old records, seam signatures, negative space. Integrator-owned."
    },
    {
      "pattern": "tests/test_golden_bb.py",
      "why": "Integrator-owned golden path for the Brand Builder; only the CEO merges changes (GATES.md composition rule)."
    },
    {
      "pattern": "tests/fixtures/bb/**",
      "why": "Proposals, decisions and history written by main at 4c48ac5; BR-BB-05 byte-identity is checked against them (sha256 pinned)."
    },
    {
      "pattern": "brands/*/rivals/**",
      "why": "Rival reference sets: person-only brand records written by store.py through brandos rival (ADR-009, BR-BB-01)."
    },
    {
      "pattern": "brands/*/logo/**",
      "why": "Logo files and logo.yaml: person-only brand records written by store.py through brandos logo (ADR-009, BR-BB-01)."
    }
```
   Proposed for after Wave 1 (a second delta the CEO applies at Wave 1 exit, not now): `builder/fonts.yaml`
   ("Licence facts each verified at their source; a new entry is a CR whose auditor re-reads the licence",
   ADR-010) and `brandos/store.py` ("the kernel and single writer; lane A's in Wave 1, read-only after", ADR-006,
   ADR-008).
3. Seam edits on unfrozen files, recorded here for the audit: `brandos/store.py` gains stub methods only
   (`propose_changes`, `rivals`, `add_rival`, `add_rival_example`, `logo`, `add_logo_version`, `set_logo_size`,
   `start_patterns`), each raising NotImplementedError until lane A; no existing line changes. New: the
   `brandos/builder/` package (contracts plus stub modules), `builder/README.md`, `builder/fonts.yaml` (no
   entries), `tests/test_bb_waist.py`, `tests/test_golden_bb.py`, `tests/fixtures/bb/`. Outside the brief's
   owned paths, two edits forced by the existing suite: `pyproject.toml` lists the new `brandos.builder` package
   (`tests/test_adapters.py::test_every_package_and_script_is_shipped` fails otherwise; packaging the `builder/`
   data is left to lane E, because the wheel test copies a fixed folder list), and `tests/fixtures/bb/` (evidence
   for BR-BB-05, written by main's code before models.py changed).

## Blast radius
Every Phase 0.5 lane reads models.py and the contracts; none may edit them after merge. Existing proposals,
decisions, history and core files load and dump unchanged (pinned). The 460 existing tests pass unchanged. An older
Brand OS refuses a change-set file or a decision with `changes` by key name (extra="forbid"); it never misreads
one. Gates re-run: tests, models, single-writer, no-mcp, seams.

## Owner sign-off needed?
No: additive schema, no existing format changes, no approval policy change. Two policy fallbacks are recorded as
OQs (OQ-BB-05 a rename is a major version; OQ-BB-06 check errors block approval, not the proposal).

## Workaround if rejected
Lane A defines change sets inside store.py and lanes B to D define their result shapes locally; the CEO merges them
into models.py and a contracts module at Wave 1 exit. Expect drift between the dialogue answer ids and the
suggesters' inputs, and a later CR to reconcile.

---
_CEO decision and remarks:_
Approved 2026-12-19 by the CEO after verification (573 pass, old tests untouched, planted write caught); registry delta applied.

---

## CR-7 Amendment 1 (audit SHIP-WITH-FIXES, 2026-12-19)

_Requesting agent/task: architect / bb-waist, at the CEO's direction after the task/bb-waist audit. ADR-007 to ADR-011
stay `Status: proposed` until the CEO re-verifies._

### Frozen files changed (registry entries named)
- `brandos/models.py` - `Decision` consistency validator; `RemoveItem.old` section check; `ChangeSet.id` is `p<n>`;
  stricter `Url`.
- `brandos/builder/contracts.py` - `VoiceGuide` bounds (`VOICE_WORD`, `VOICE_EXAMPLE`, `VOICE_MAX_WORDS`,
  `VOICE_MAX_TEXT`).
- `tests/test_bb_waist.py` - new guards and tests below; fixture section rewritten for the new fixture layout.
- `tests/test_golden_bb.py` - new seams, name-step rule, A->B->A staleness test, art `add` ids.
- `tests/fixtures/bb/**` - regenerated: `start/` (the sample's core.yaml from 4c48ac5 and the sub-brand's start),
  `scenario.py` (the scenario, importing nothing from brandos), `records/` (written by main's code at 4c48ac5 from a
  `git archive`, run with `PYTHONPATH` set to the archive). The old flat `sample/` and `kids/` records are removed.
- `tests/test_waist.py` - Phase 0 guard fix authorised by the CEO: `DECIDING` gains `_approve` (one line plus a
  comment). This closes the same hole on main.

### Other files changed (not frozen)
`brandos/store.py` (`builder_dialogue` and `fonts` readers implemented; `logo_files` stub for lane A),
`brandos/cli.py` (interim change-set approve screen), `tests/test_cli.py` (one new test),
`brandos/builder/{steps,fonts,logo,book}.py` (no file access: `load_dialogue` and `load_fonts` removed,
`check_logo` and `book_html` take bytes), `company/adr/ADR-007`, `ADR-008`, `ADR-010`, `ADR-011` (text only, still
proposed), `company/specs/spec-phase05-brand-builder.md`. Files of this CR not named before:
`company/specs/options-phase05-change-sets.md`, `company/adr/README.md` (both unchanged by this amendment).

### Findings, fixes and tests
1. HIGH, a private Store method reachable (`store._approve`). Fix: `tests/test_bb_waist.py` reads every `_`-method
   of `class Store` from store.py and flags any use outside the store in `brandos/builder/`, `brandos/adapters/`,
   `server.py`, `service.py` and `brandos/studio/`, by attribute (so an alias such as `f = Store._approve` counts),
   getattr/setattr/delattr, or a getattr with a computed name (two reviewed engine sites are an allow-table).
   `DECIDING` in both waist files includes `_approve`. Tests: `test_no_module_outside_the_store_uses_its_private_methods`,
   `test_planted_private_store_use_is_caught` (7 planted sources), `test_a_modules_own_private_methods_are_not_flagged`;
   `test_waist.py::test_only_the_terminal_names_deciding_operations` and `test_no_mcp_tool_reaches_a_deciding_operation`.
   Red on the auditor's plants (`store._approve(...)` in builder/rivals.py and in a new MCP tool): 6 tests failed
   across `test_waist.py` and `test_bb_waist.py`; restored.
2. HIGH, replay missed mutants. Fix: the scenario now adds a non-colour set (`voice.tone`), an added art key
   (`art.medium`), an approval interrupted by a failing core.yaml write and finished by its resume, and a key the
   sub-brand already owns (`kids` `voice.tone` twice). Records regenerated with main's code; the replay starts from
   `fixtures/bb/start`, never the live `brands/sample`. Test: `test_replaying_mains_scenario_writes_the_same_bytes`.
   Mutants re-run with the auditor's `mut.py`: M8 killed, M9 killed. M1 survives because it is equivalent: the
   reordered dict is validated into `Item` before any dump, so with M1 applied every written file is byte-identical
   to main's (checked file by file). No test can tell M1 from the original.
3. Name step. `steps.builder_steps` docstring: `name` is approved only by a decision on `name`. Golden:
   `test_a_new_brand_starts_at_strategy` notes init's name differs from the template's and the step is
   not_started; `test_name_step` checks not_started before and approved after the decision.
4. VoiceGuide bounds: examples 3-10 of at most 300 characters, tone/use/avoid at most 20 entries of at most 60
   characters, each joined list at most 4000 characters (validated). Test:
   `test_voice_guide_always_fits_a_set_value` (the auditor's 10 x 500-character examples and four more), plus the
   largest valid guide stored as four `SetValue`s.
5. Decision and change-set consistency: `path == "+"` if and only if `changes` is a non-empty list; `RemoveItem.old`
   is a Color under colors and an Item elsewhere; `ChangeSet.id` matches `p\d+` (`rollback` refused). Tests:
   `test_decision_path_plus_goes_with_changes_and_only_with_them`, `test_removed_item_matches_its_section`,
   `test_change_set_id_is_a_proposal_id`.
6. Url: backslashes, user info, Unicode format and control characters, ports outside 1-65535, `localhost`,
   127.0.0.0/8, `::1` and `0.0.0.0` refused. Test: 16 new cases in `test_rival_example_rejects`, and
   `test_rival_links_that_stay_allowed` (port 8443, a public IPv4, an IPv6 literal, a percent-encoded path).
7. Builder purity: import allow-table `BUILDER_IMPORTS` (pure standard library, pydantic, `brandos.models`,
   `brandos.color`, `brandos.checks`, `brandos.errors`, `brandos.builder`), and the builtins `open`,
   `__import__`, `exec`, `eval`, `compile`, `breakpoint`, `input` refused by name. Builder modules no longer import
   pathlib: the store reads dialogues, fonts and logo files. Tests: `test_builder_imports_only_the_allow_table`,
   `test_planted_builder_import_is_caught` (23 planted sources: io, os, pathlib, shutil, tempfile, zipfile, logging,
   sqlite3, subprocess, importlib, xml.etree, the store, the CLI, the adapters, mcp, open, `__import__`, exec),
   `test_program_data_is_read_by_the_store`. Red on a real plant (`import os`, `from pathlib import Path` in
   builder/voice.py); restored.
8. Golden staleness, ADR-008 rule 8: `test_a_value_changed_away_and_back_still_makes_older_proposals_stale` (glow
   A -> B -> A; an older single path and an older change set are both refused). Passed on the Wave 0 scratch kernel.
9. Covered by 2.
10. ADR-008 rules 1 and 2: art ids must be catalogue ids for `add` as well as `set`. Golden `test_art_step` refuses
    a `set` and two `add`s with bad ids on a brand with no art yet. Interim CLI: `brandos approve` on a change set
    prints every change (op, path, old, new, evidence) before the typed id. Test:
    `tests/test_cli.py::test_approve_shows_every_change_of_a_change_set_before_the_typed_id`. Spec hazards gain the
    upgrade note for lane E: a repo or plugin on 0.3.0 cannot read change-set records.
11. ADRs left at proposed; options memo and adr/README added to this CR's file list.

### Verification
`.venv/bin/python -m pytest -q`: 652 passed, 20 xfailed. The 460 earlier tests are unchanged except the authorised
`tests/test_waist.py` line, and `tests/test_cli.py` gained one test. `bash company/run-gates.sh`: all green.


### Fixture paths changed (each named, as the commit guard requires)
- `tests/fixtures/bb/kids/core.yaml` (removed)
- `tests/fixtures/bb/kids/decisions.yaml` (removed)
- `tests/fixtures/bb/kids/history/core-0.1.yaml` (removed)
- `tests/fixtures/bb/kids/proposals/p0001.yaml` (removed)
- `tests/fixtures/bb/records/kids/core.yaml` (added)
- `tests/fixtures/bb/records/kids/decisions.yaml` (added)
- `tests/fixtures/bb/records/kids/history/core-0.1.yaml` (added)
- `tests/fixtures/bb/records/kids/history/core-0.2.yaml` (added)
- `tests/fixtures/bb/records/kids/history/core-0.3.yaml` (added)
- `tests/fixtures/bb/records/kids/proposals/p0001.yaml` (added)
- `tests/fixtures/bb/records/kids/proposals/p0002.yaml` (added)
- `tests/fixtures/bb/records/kids/proposals/p0003.yaml` (added)
- `tests/fixtures/bb/records/sample/core.yaml` (added)
- `tests/fixtures/bb/records/sample/decisions.yaml` (added)
- `tests/fixtures/bb/records/sample/history/core-1.0.yaml` (added)
- `tests/fixtures/bb/records/sample/history/core-1.1.yaml` (added)
- `tests/fixtures/bb/records/sample/history/core-2.0.yaml` (added)
- `tests/fixtures/bb/records/sample/history/core-2.1.yaml` (added)
- `tests/fixtures/bb/records/sample/history/core-2.2.yaml` (added)
- `tests/fixtures/bb/records/sample/proposals/p0001.yaml` (added)
- `tests/fixtures/bb/records/sample/proposals/p0002.yaml` (added)
- `tests/fixtures/bb/records/sample/proposals/p0003.yaml` (added)
- `tests/fixtures/bb/records/sample/proposals/p0004.yaml` (added)
- `tests/fixtures/bb/records/sample/proposals/p0005.yaml` (added)
- `tests/fixtures/bb/records/sample/proposals/p0006.yaml` (added)
- `tests/fixtures/bb/sample/core.yaml` (removed)
- `tests/fixtures/bb/sample/decisions.yaml` (removed)
- `tests/fixtures/bb/sample/history/core-1.0.yaml` (removed)
- `tests/fixtures/bb/sample/history/core-1.1.yaml` (removed)
- `tests/fixtures/bb/sample/proposals/p0001.yaml` (removed)
- `tests/fixtures/bb/sample/proposals/p0002.yaml` (removed)
- `tests/fixtures/bb/sample/proposals/p0003.yaml` (removed)
- `tests/fixtures/bb/scenario.py` (added)
- `tests/fixtures/bb/start/kids/core.yaml` (added)
- `tests/fixtures/bb/start/sample/core.yaml` (added)

Amendment 1 approved 2026-12-19 by the CEO after re-verification (planted _approve caught; mutants M8, M9 killed).

## Post-Wave-1 registry delta (applied 2026-12-19)
Wave 1 exit criteria met on main (lanes A-D merged after audits; golden 19 passed, 2 pending for lane E; ladder green).
Added to `company/frozen-surfaces.json`: `builder/fonts.yaml`, `brandos/store.py`.
