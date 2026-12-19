# ADR-010: Builder dialogues and the font catalogue are program data in builder/, with verified licence facts

Status: accepted (CEO, 2026-12-19, after audit and CR-7 Amendment 1)
Date: 2026-12-19

## Context

FR-BB-01 and FR-BB-06 add program data: one question file per builder step and a catalogue of open-licence font
families. The art dialogue set the pattern (`art/dialogue.yaml`, shipped in the wheel, models in `art.py`), but
ADR-002 puts every persisted shape in `models.py`. Two lanes write this data in parallel (dialogues: lane B; fonts:
lane C). A font catalogue entry is a licence claim: CLAUDE.md forbids facts nobody verified, and a wrong licence
exposes a company that trusted the suggestion (BR-BB-03 says Brand OS never says a font is clear to use).

## Decision

`builder/` at the repo root holds `<step>.yaml` for each step in `DIALOGUE_STEPS` (strategy, name, voice, colors,
type, logo) and `fonts.yaml`; it ships in the wheel as `brandos/_data/builder` (lane E adds the packaging) and is
found through `home.program_home()` like `art/`, and read only by `Store.builder_dialogue(step)` and
`Store.fonts()` (ADR-011). Shapes in `brandos/models.py`: `BuilderDialogue` and
`BuilderQuestion` (id, ask, why, `kind` one of text, one, many, color, list; `options` exactly when the kind is
closed; `fills`, the core path an answer fills so the agent can prefill and confirm), `Step`, `STEP_ORDER`,
`DIALOGUE_STEPS`; `FontCatalog` and `Font` (family, category, voice tags, scripts, `license` an SPDX id from
`FontLicense`, `license_source` an http(s) URL where the licence was read, `checked` the date it was read there,
`checked_by`). The art step keeps using `art/dialogue.yaml`.

A font enters `fonts.yaml` only when a developer read its licence at `license_source` on `checked`; the waist ships
the file empty. A `FontLicense` outside the list (today: OFL-1.1, OFL-1.1-RFN, OFL-1.1-no-RFN, Apache-2.0, MIT,
CC0-1.0) is a CR against `models.py`.

## Consequences

- Lane B owns the six dialogue files, lane C owns `fonts.yaml`: file-disjoint inside one folder.
- The question ids of `colors.yaml` and `type.yaml` equal the fields of `PaletteAnswers` and `TypeAnswers` in
  `brandos/builder/contracts.py` (a golden test pins it), so an agent's answers pass straight to the suggesters.
- Every suggestion carries `checked` and `license_source` per family plus the person note (BR-BB-03).
- After Wave 1, `builder/fonts.yaml` joins the frozen-surface registry: a new font is a CR whose auditor re-reads
  each licence at its source.
- Cost: no licence fact can be added offline; the catalogue grows only as fast as someone checks sources.

## Scope

- `builder/`
- `brandos/models.py` (`BuilderDialogue`, `BuilderQuestion`, `Step`, `Font`, `FontCatalog`, `FontLicense`)
- `pyproject.toml` (packaging of `builder/`)

## Supersedes

none
