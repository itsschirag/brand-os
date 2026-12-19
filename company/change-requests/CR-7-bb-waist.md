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
