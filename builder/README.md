# builder/ - Brand Builder program data

Program data for the Brand Builder (spec `company/specs/spec-phase05-brand-builder.md`, ADR-010). Shipped in the
wheel as `brandos/_data/builder` and found through `brandos.home.program_home()`, like `art/`.

| File | Shape (`brandos/models.py`) | Owner |
|---|---|---|
| `strategy.yaml`, `name.yaml`, `voice.yaml`, `colors.yaml`, `type.yaml`, `logo.yaml` | `BuilderDialogue` | lane B |
| `fonts.yaml` | `FontCatalog` | lane C |

A dialogue file: `schema_version: 1`, `step` (one of `models.DIALOGUE_STEPS`), `rules` (the rule ids the step
applies), `questions` (each: `id`, `ask` in plain words, `why`, `kind` of text, one, many, color or list,
`options` exactly when the kind is one or many, optional `multi` for many, optional `fills` naming the core path
the answer fills so the agent can prefill it and confirm), and `after` (what the agent does with the answers).
The question ids of `colors.yaml` and `type.yaml` equal the fields of `PaletteAnswers` (except `seed`) and
`TypeAnswers` in `brandos/builder/contracts.py`.

The art step keeps `art/dialogue.yaml`. Rivals are asked in the strategy step (plan item 10a).

`fonts.yaml` holds only families whose licence someone read at `license_source` on `checked`. No licence fact
enters this folder unverified.
