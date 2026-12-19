# ADR-011: brandos/builder/ is pure functions over models, one module per lane, with a frozen contracts module

Status: accepted (CEO, 2026-12-19, after audit and CR-7 Amendment 1)
Date: 2026-12-19

## Context

Phase 0.5 adds about fifteen functions (checks, suggestions, briefs, the book) built by four lanes in parallel and
reached by two connectors (MCP, CLI). BR-P0-02: every connector calls the same core function. BR-BB-01 and
BR-BB-06: no builder function writes a file or approves. If builder functions took a `Store` and brand ids, each
would reach into the store its own way and any of them could call a writer; if each lane defined its own result
dicts, the adapters lane would integrate against moving shapes.

## Decision

`brandos/builder/` is a package of pure functions over the models: they take `Core`, `Config`, records and plain
inputs, and return models from `brandos/builder/contracts.py`, the frozen contract (result shapes, answer shapes,
`STEP_PATHS`, `VOICE_KEYS`, `VOICE_SEPARATOR`, person notes). They touch no file at all: the store reads program
data (`Store.builder_dialogue(step)`, `Store.fonts()`, like `Store.art()`) and logo files
(`Store.logo_files(brand)`, name to bytes), and builder functions take what was read. They import only an
allow-table of modules that cannot open a file (CR-7 Amendment 1), never name a store mutator or a private Store
method. One module per lane slice:

| Module | Lane | Functions |
|---|---|---|
| `contracts.py` | integrator (frozen) | shapes only |
| `steps.py` | B | `builder_steps` |
| `strategy.py` | B | `check_strategy`, `strategy_changes` |
| `names.py` | B | `check_names` |
| `voice.py` | B | `check_voice`, `voice_changes`, `voice_guide` |
| `palettes.py` | C | `suggest_palettes`, `palette_changes` |
| `fonts.py` | C | `suggest_type`, `type_changes` |
| `logo.py` | D | `logo_brief`, `check_logo` |
| `rivals.py` | D | `rival_warnings` |
| `starter.py` | D | `starter_patterns` |
| `book.py` | D | `book_html` |

`brandos/service.py` (lane E) turns a brand id into the inputs (`store.core`, `store.config`, `store.rivals`, ...)
and each result into a dict with `brand`, `version` and `lineage` (FR-P0-10); the MCP adapter and the CLI call
`service.py` only.

## Consequences

- Negative space in `tests/test_bb_waist.py`: no file-writing idiom in `brandos/builder/` (the single-writer gate's
  own detector); no builder module names a store mutator or a person-only method; no builder module imports
  `brandos.adapters`, `brandos.server` or `brandos.cli`.
- Import allow-table in `tests/test_bb_waist.py` (`BUILDER_IMPORTS`): pure standard-library modules, `pydantic`,
  `brandos.models`, `brandos.color`, `brandos.checks`, `brandos.errors` and `brandos.builder`; `open`,
  `__import__`, `exec`, `eval` are refused by name. `io`, `os`, `pathlib`, `shutil`, `tempfile`, `zipfile`,
  `logging`, `sqlite3`, `subprocess`, `importlib`, `xml.etree` and `brandos.store` are outside it. SVG parsing uses
  `xml.parsers.expat`, which cannot write. Changing the table is a change to this ADR.
- No module outside `store.py` (builder, adapters, `service.py`, studio) names a private Store method, by
  attribute, alias or getattr (`tests/test_bb_waist.py`; the audit approved a proposal through `store._approve`).
  `cli.py` keeps `store._open` for the person's reject screen.
- Seam signatures are pinned in `tests/test_bb_waist.py::test_builder_seam_signatures`; a lane that needs another
  argument files a CR.
- Cost: `service.py` grows a function per tool; a builder function cannot fetch what it was not given.

## Scope

- `brandos/builder/`
- `brandos/service.py`

## Supersedes

none
