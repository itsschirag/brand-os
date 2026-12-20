# SPEC: Phase 0.5 - Brand Builder, and rival reference sets
_Type: program. Author: CEO, with the owner. Date: 2026-12-19._
_Status: SHIPPED (2026-12-20; waist, lanes A-E merged after audits)_

## Part 1 - Product requirements
### Problem
See owner's plan, `docs/PLAN.md` section 8 (Brand Builder), section 8b (competitors) and section 11 items 10-12 and
10a. A new company starts from `brandos init` with sample values. It needs a guided, step-by-step way to replace them
with its own strategy, name, voice, colours, fonts, art and logo, each choice checked and approved by a person, and a
place to keep its rivals' real work so later reviews can compare against it.

### Goal
An agent (or a person at the CLI) walks a new brand from sample values to a complete, approved, checked brand plus a
brand book, using the same dialogue pattern as the art dialogue: Brand OS asks the questions, checks the answers and
the drafts, suggests where code can suggest well (palettes, font pairs), and records every choice as a proposal for a
person to approve.

### Functional requirements
Builder dialogues (pattern of `get_art_dialogue` / `suggest_art`)
- FR-BB-01 Program data `builder/` (shipped in the wheel like `art/`): one dialogue file per step - strategy, name,
  voice, colors, type, logo - each with questions (id, ask in plain words, why, kind, options where closed) and the
  rule ids the step applies. Steps run in order: strategy, rivals, name, voice, colors, type, art (existing
  dialogue), logo, patterns, book. `builder_steps(brand)` returns every step with its status (not started, proposed,
  approved) derived from core values, proposals and decisions, and the next step.
- FR-BB-02 Strategy: questions on customer, problem, rivals, promise and proof. `check_strategy(draft)` checks a draft
  audience, positioning and promise: positioning is one sentence naming who and why (rule `one-sentence-position`),
  promise names something provable (`keep-the-promise`, judged by a person), and returns the ai/human rules to judge.
- FR-BB-03 Name: the agent proposes options; `check_names(brand, names)` checks each against house naming rules
  (length 2-14 letters, pronounceable letters only, no digits or symbols, not within edit distance 2 or a shared
  4-letter stem of a rival name, not an existing brand id in the repo) and returns, for every name, "trademark,
  domain and language checks need a person". New proposal path `name` (see FR-BB-09).
- FR-BB-04 Voice: `check_voice(guide)` checks a voice guide (tone words, words to use, words to avoid, 3-10 example
  lines): example lines must not contain an avoid word, every line is under 25 words, `plain-words` and
  `steady-voice` returned to judge. The guide is stored as voice items (`voice.tone`, `voice.use`, `voice.avoid`,
  `voice.examples`).
- FR-BB-05 Colours: `suggest_palettes(brand, answers, count=3)` returns palettes (lead, support, two neutrals,
  functional alert) generated in OKLab, each of which passes: every declared pair meets the contrast floor from
  brandos.toml, signal colours pass the CVD distance under all three CVD types, the lead clears every rival's lead by
  the rival distance. Deterministic for the same inputs (seeded). Each palette carries its pairs, the checks it
  passed with numbers, and why each colour was placed. No palette that fails a check is ever returned; when none can
  be built, say which constraint blocked it.
- FR-BB-06 Fonts: program data `builder/fonts.yaml`, a catalogue of open-licence font families. Each entry: family,
  category, voice tags, scripts covered, licence (SPDX id) and a source URL for that licence. Only entries whose
  licence the developer verified at the source URL are included (no unverified licence claims). `suggest_type(brand,
  answers)` returns 2-4 display/body pairs with reasons and a licence note per family; every suggestion says the
  licence must be confirmed by a person before use.
- FR-BB-07 Logo: `logo_brief(brand)` writes a brief from the approved core (name, positioning, voice, colours, art,
  rivals to stand apart from, required versions: full colour, one colour, reversed; minimum size; clear space) as
  Markdown for a designer or AI tool. Logo files live in `brands/<id>/logo/` with `logo.yaml` (versions, each a file,
  colours used, minimum size in px, clear space as a fraction of height). `check_logo(brand)` checks: every listed
  file exists and is SVG or PNG; SVG fill/stroke colours are brand colours; the three required versions exist; min
  size and clear space are set. Logo files and logo.yaml change only through a person (store writer + CLI with typed
  confirmation), never an MCP tool.
- FR-BB-08 Starter patterns: `starter_patterns(brand)` returns a draft patterns.yaml for social post, website hero
  and business card built from the approved core. It is shown, never written by an agent. A person writes it with
  `brandos patterns start <brand>` (terminal, typed confirmation), allowed only when the brand has no patterns.
- FR-BB-09 Change sets: a proposal may hold several changes approved together: `propose_changes(brand, changes,
  reason, proposed_by, evidence)` where a change sets a value, adds a key or removes a key in strategy, voice,
  colors, type, art; replaces `pairs` or `competitors`; or sets `name`. The changed core is validated as a whole
  (one lead colour, pairs name known colours, strategy complete) and checked with `check_core` before the proposal is
  saved. Locked items in the set need evidence. Approve, reject and rollback treat a change set as one decision. A
  single-path `propose_change` stays as it is.
- FR-BB-10 Brand book: `brandos book <brand> [--out FILE]` writes one self-contained HTML file (no network, no
  external fonts or scripts): name, strategy, voice with examples, colours with approved pairs and contrast numbers,
  type, art direction, logo versions with clear space and minimum size, patterns, and the rules a designer must know
  (must-pass and the pattern's key rules). Every value comes from the approved core; nothing pending is shown as
  approved (pending proposals listed separately). Brand text is HTML-escaped.

Rivals (plan section 8b, item 10a)
- FR-BB-11 `brands/<id>/rivals/<rival-id>/rival.yaml`: name, lead colour, site, positioning in their words, notes,
  and examples: file (inside the rival folder) or link (http/https only), kind (ad, page, post, packaging, other),
  source link, date seen, added_by. `core.competitors` stays the source for the colour check; `brandos validate`
  warns when a rival folder has no matching competitor name or a competitor has no rival folder.
- FR-BB-12 `get_rivals(brand)` (MCP, read-only) and `Store.rivals(brand)` return the rivals and their examples; a
  sub-brand inherits its parent's rivals unless it has its own `rivals/` folder (replace, like competitors).
- FR-BB-13 `brandos rival add <brand> <rival-id> --name --lead-color [--site]` and `brandos rival example <brand>
  <rival-id> (--file F | --link URL) --kind --source URL --seen DATE` - person commands that write through the store.
  Agents never write rival folders; they may suggest examples to the person.

Adapters
- FR-BB-14 MCP tools (read-only unless stated): `get_builder_steps`, `get_builder_dialogue(step)`, `check_strategy`,
  `check_names`, `check_voice`, `suggest_palettes`, `suggest_type`, `get_logo_brief`, `check_logo`,
  `get_starter_patterns`, `get_rivals`, and `propose_changes` (writes a proposal, like `propose_change`). CLI
  equivalents under `brandos builder <step>` for the checks and suggestions. Every adapter calls the same core
  function (BR-P0-02).
- FR-BB-15 `skills/brand-builder/SKILL.md` and AGENTS.md section "Building a brand": ask the step's questions in plain
  words, fill in what the brand already answers and confirm it, offer 2-3 options with reasons and watch-outs, never
  decide for the person, record the choice with `propose_changes`, and stop at each step until a person approves.

### Business rules
- BR-BB-01 Only a person approves. No builder tool approves, writes core.yaml, patterns.yaml, logo/ or rivals/.
- BR-BB-02 Every value in a suggestion is checked before it is returned; a suggestion never contains a value that fails
  a must-pass check.
- BR-BB-03 Trademark, domain, language and font licence checks are always returned as work for a person; Brand OS
  never says a name or font is clear to use.
- BR-BB-04 Rival work is evidence, never a template: no builder output copies a rival's name, colour or wording.
- BR-BB-05 Existing proposals, decisions and single-path `propose_change` behave exactly as today.
- BR-BB-06 store.py stays the only writer of brand files, including logo/, rivals/ and the patterns.yaml stub.

### Acceptance (binary, examples)
- Given rivals with leads #1D3F8F and #D9482B, when `suggest_palettes` runs, then every palette's lead is at least the
  rival distance from both, every pair meets its contrast floor, and the same inputs give the same palettes.
- Given brandos.toml raising text contrast to 7.0, when `suggest_palettes` runs, then every text pair is >= 7.0.
- Given names ["Moorlamp", "Rivala", "X9"], when `check_names` runs against rival "Rival A", then Rivala is flagged as
  too close, X9 fails the letters rule, and every name carries the person-check note.
- Given a change set replacing the palette (new keys, removed keys, new pairs), when it is approved, then core.yaml has
  exactly the new palette, one decision is recorded, and a rollback restores the old palette.
- Given a change set with a pair naming an unknown colour, when proposed, then it is refused and nothing is saved.
- Given a logo SVG filling #123456 (not a brand colour), when `check_logo` runs, then it reports that colour.
- Given an approved brand, when `brandos book` runs, then the HTML has every approved colour value and no network URL.
- Given a rival example link `file:///etc/passwd`, when added, then it is refused.

### Scope
Out: generating names or copy in code (the agent drafts; Brand OS checks); logo generation; PDF export (print the HTML);
the AI reviewer and side-by-side rival comparison (Phase 3, items 25a); rival search (Phase 4); trademark or domain
lookups; web scraping of rival sites.

## Part 2 - Build readiness
_Architect pass: 2026-12-19, branch `task/bb-waist`. Options memo: `company/specs/options-phase05-change-sets.md`
(recommended: a change-set record beside the single-path one). Decisions: `company/adr/ADR-007` to `ADR-011`
(proposed). CR: `company/change-requests/CR-7-bb-waist.md`._

### Known hazards
- Proposals are dumped with `Proposal.model_dump()` (nulls included) and `decisions.yaml` is rewritten whole on every
  append with `exclude_none=True`: any new field with a non-None default on either model changes the bytes of every
  old record. `Proposal` is untouched; `Decision.changes` defaults to None (ADR-007). Pinned by
  `tests/test_bb_waist.py` (fixtures written by main at 4c48ac5, sha256 pinned, plus a replay of the same scenario
  with the clock pinned that must write the same bytes).
- A palette swap passes through states no `Core` accepts, and `_with_value` validates after every call. Applying a
  change set one change at a time fails the spec's own palette example. The applier works on a plain dict and
  validates once (ADR-008 rule 0; found by the Wave 0 scratch run).
- Readers that only know `Proposal`: `brandos proposals` and the approve and reject screens (`cli.py`),
  `studio/dashboard.py` (read-only to every lane), MCP `list_proposals`. `ChangeSet` has read-only `path` ("+"),
  `old_value` (base version) and `new_value` (summary) properties so the list views keep working; the approve
  screen must show every change (lane E).
- Readers of decisions that match on `path`: the staleness check in `_plan` and `retired_colors`. Both must read
  `Decision.changes` (ADR-008 rules 8 and 11, lane A).
- `brandos init` copies the sample, whose strategy and lead colour are `locked`. The first strategy and palette sets
  touch locked items and need evidence on each (OQ-BB-04, OQ-BB-09).
- `brandos init` already writes an empty `patterns.yaml`; `start_patterns` must accept a brand whose patterns file
  holds no patterns (FR-BB-08 "has no patterns").
- `tests/test_adapters.py::_copy_tracked` copies a fixed folder list into the wheel build; `builder/` data cannot be
  packaged until lane E adds it there and to `pyproject.toml` (`brandos.builder` the package is already listed).
- The worktree `.venv` is the main checkout's venv with an editable install pointing at the main checkout: scripts
  run from a worktree must set `PYTHONPATH` to the worktree (pytest via `python -m` already does).
- Upgrade (lane E writes it into the CHANGELOG and the Upgrade page): a repo or plugin pinned to 0.3.0 cannot read
  a change-set file or a decision with `changes`; it refuses them by key name. Every reader of a company repo
  (CI's `brandos validate`, each person's CLI, the plugin) must be on 0.4.0 before anyone calls `propose_changes`.
- Until lane E's approve screen lands, `brandos approve` shows a change set through an interim screen in `cli.py`
  (every change: op, path, old, new, evidence) before the typed id (CR-7 Amendment 1; lane E replaces it).
- Mutant M1 of the audit (key order of an added art item in `_with_value`) is equivalent: the dict is validated into
  `Item` before any dump, so the model's field order wins; with M1 applied the replay writes the same bytes.
- `brandos/studio/dashboard.py` reads `p.path` and `p.new_value` of every proposal: covered by the properties, and
  lane A adds a test that it renders a change set.
- Every brand record writer is a `Store` method under the brand lock; rival and logo files come from a person's disk,
  so the store refuses overwrites, files above `MAX_ASSET_BYTES` and any name that is not a `FileName`.

### The narrow waist (landed on `task/bb-waist`)
Modules interact through these three surfaces and nothing else.
1. **Schema** - `brandos/models.py` (ADR-002, CR-7): `ChangeSet` and `Change` (`SetValue`, `AddItem`,
   `RemoveItem`, `ReplacePairs`, `ReplaceCompetitors`, discriminated on `op` and, for replace, `path`),
   `Decision.changes`, `AnyProposal`, `change_summary`, `CHANGE_SET_PATH`, `ITEM_SECTIONS`, `NAME_PATH`,
   `MAX_CHANGES`; `Rival`, `RivalExample`, `Logo`, `LogoVersion`, `LogoKind`, `REQUIRED_LOGO_KINDS`,
   `RIVAL_FILE_TYPES`, `LOGO_FILE_TYPES`, `MAX_ASSET_BYTES`; `Url`, `Day`, `FileName`; `Step`, `STEP_ORDER`,
   `DIALOGUE_STEPS`, `BuilderDialogue`, `BuilderQuestion`, `Font`, `FontCatalog`, `FontLicense`.
2. **Contracts** - `brandos/builder/contracts.py` (ADR-011): `Steps`, `StepState`, `Check`, `StrategyDraft`,
   `NameReport`, `NameCheck`, `VoiceGuide`, `PaletteAnswers`, `Palette`, `PaletteColor`, `PaletteCheck`,
   `Palettes`, `TypeAnswers`, `TypePair`, `FontNote`, `TypeSuggestions`, and data: `STEP_PATHS`, `VOICE_KEYS`,
   `VOICE_SEPARATOR`, `PERSON_NAME_CHECK`, `PERSON_FONT_CHECK`. Seam signatures pinned by
   `tests/test_bb_waist.py::test_builder_seam_signatures` (16 builder functions, 11 new Store methods, and the 5
   unchanged entry points a change set also uses). Builder functions touch no file: `Store.builder_dialogue(step)`
   and `Store.fonts()` (implemented in the waist) read program data, `Store.logo_files(brand)` (lane A) reads logo
   bytes, and `check_logo` and `book_html` take those bytes (CR-7 Amendment 1). Plus the connector contract below.
3. **Kernel** - `brandos/store.py` (ADR-006, ADR-008, ADR-009): the only writer of brand files; owner of every
   transition (propose, propose_changes, approve, reject, rollback, resume) and of the person-only writers
   (`add_rival`, `add_rival_example`, `add_logo_version`, `set_logo_size`, `start_patterns`). Extension points, so a
   new builder step never edits the kernel: a step records its choice as a change list (`*_changes` helpers return
   `list[Change]`), a new step is a `STEP_PATHS` entry plus a dialogue file, a new font is a `fonts.yaml` entry,
   a new house rule is a rule file entry, a new connector calls `service.py`.

**Connector contract (FR-BB-14; cross-slice fallback, the golden test pins it).**
MCP tools (read-only unless marked): `get_builder_steps(brand)`, `get_builder_dialogue(step)`,
`check_strategy(audience, positioning, promise, proof?)`, `check_names(brand, names)`,
`check_voice(tone, use, avoid, examples)`, `suggest_palettes(brand, feel?, hues?, avoid_hues?, keep_lead?, seed?,
count=3)`, `suggest_type(brand, feel?, scripts?, avoid?)`, `get_logo_brief(brand)`, `check_logo(brand)`,
`get_starter_patterns(brand)`, `get_rivals(brand)`, and `propose_changes(brand, changes, reason, proposed_by,
evidence?)` (WRITE: writes a proposal only; returns the set and the `brandos approve <brand> <id>` next step).
Every result about one brand carries `brand`, `version` and `lineage` (FR-P0-10); results come from `service.py`.
CLI (read-only, `--format md|json`): `brandos builder steps <brand>`, `brandos builder dialogue <step>`,
`brandos builder strategy --draft FILE`, `brandos builder names <brand> NAME...`, `brandos builder voice --guide
FILE`, `brandos builder colors <brand> [--answers FILE] [--count N]`, `brandos builder type <brand> [--answers
FILE]`, `brandos builder logo-brief <brand>`, `brandos builder logo-check <brand>`, `brandos builder starter
<brand>`. Person commands (a terminal and a typed confirmation of the brand id, like approve):
`brandos rival add <brand> <rival-id> --name NAME --lead-color HEX [--site URL]`, `brandos rival example <brand>
<rival-id> (--file F | --link URL) --kind KIND --source URL --seen YYYY-MM-DD`, `brandos logo add <brand>
<version-id> --kind KIND --file F [--colors KEY ...] [--background KEY]`, `brandos logo size <brand> --min-px N
--clear-space F`, `brandos patterns start <brand>`. `brandos book <brand> [--out FILE]` prints the HTML or writes
it to FILE. Existing commands unchanged, except that `approve`, `reject` and `proposals` show change sets and
`validate` adds rival warnings and the logo check.

### Ownership map
Directory-disjoint by construction (file-disjoint inside `builder/` and `brandos/builder/`, assigned per file).
Anything unlisted is read-only to every lane. Each lane writes `MODULE.md` beside its files where its brief asks.

| Lane | Wave | Owns (writes) | Reads only (shared) | FRs |
|---|---|---|---|---|
| A kernel | 1 | `brandos/store.py`, `tests/test_changesets.py` (new), `tests/test_brand_assets.py` (new) | waist; `checks.py`, `inherit.py`, `config.py` | FR-BB-07 (store), 08 (store), 09, 11, 12, 13 (store); BR-BB-01, 05, 06 |
| B dialogues + text checks | 1 | `brandos/builder/steps.py`, `strategy.py`, `names.py`, `voice.py`; `builder/strategy.yaml`, `name.yaml`, `voice.yaml`, `colors.yaml`, `type.yaml`, `logo.yaml`; `rules/naming.yaml` (new, house rules only); `tests/test_builder_text.py` (new) | waist; `rules/*.yaml` (ids) | FR-BB-01, 02, 03, 04; BR-BB-03 |
| C palettes + fonts | 1 | `brandos/builder/palettes.py`, `fonts.py`; `builder/fonts.yaml`; `tests/test_builder_palettes.py`, `tests/test_builder_fonts.py` (new) | waist; `color.py`, `checks.py` | FR-BB-05, 06; BR-BB-02, 03, 04 |
| D logo, rivals, starter, book | 1 | `brandos/builder/logo.py`, `rivals.py`, `starter.py`, `book.py`; `tests/test_builder_logo.py`, `tests/test_builder_book.py` (new) | waist; `checks.py`, `color.py` | FR-BB-07 (brief, check), 08 (draft), 10, 11 (warnings); BR-BB-04 |
| E surface | 2 | `brandos/adapters/mcp.py`, `brandos/service.py`, `brandos/cli.py`, `pyproject.toml`, `scripts/brandos-mcp`, `.claude-plugin/**` (CR-8), `tests/test_adapters.py`, `tests/test_cli.py`, `tests/test_cli_builder.py` (new), `skills/brand-builder/**` (new), `docs/**` except `docs/PLAN.md`, `CHANGELOG.md`, `README.md`, the "Building a brand" section of `AGENTS.md` | everything above | FR-BB-14, 15; CLI and MCP sides of 01 to 13; BR-BB-01 |
| CEO / integrator | - | `brandos/models.py`, `brandos/builder/__init__.py`, `brandos/builder/contracts.py`, `builder/README.md`, `tests/test_bb_waist.py`, `tests/test_golden_bb.py`, `tests/fixtures/bb/**`, `tests/conftest.py`, `company/**`, `docs/PLAN.md`, `CLAUDE.md`, the rest of `AGENTS.md`, `agents/**`, `studio/agents.yaml` | - | - |
| Nobody (read-only) | - | `brands/**` (owner only), `rules/**` except `rules/naming.yaml`, `rules/evidence/**`, `art/**`, `studio/*.yaml`, `brandos/{checks,color,art,config,inherit,layout,home,review,errors,scaffold,server,__init__}.py`, `brandos/studio/**`, every other existing test | - | BR-BB-05 |

Seams each lane guarantees upstream (and may assume downstream only from the waist):
- A guarantees: every ADR-008 rule, on a main brand and on a sub-brand; single-path propose, approve, reject,
  preview and rollback write byte-identical files (the replay test); `proposals()`, `_get()`, `_open()` return a
  `ChangeSet` for a file with `kind`; a change set's stored `changes` carry `old` for every set, remove and replace;
  no store method raises NotImplementedError; every write is `_write`/`_write_new` under `_locked`; the five
  person-only methods are the only writers of `rivals/`, `logo/` and the starter `patterns.yaml`.
- B guarantees: each dialogue file validates as `BuilderDialogue` and cites only loaded rule ids; the question ids
  of colors.yaml and type.yaml equal `PaletteAnswers` (minus seed) and `TypeAnswers`; every `check_*` returns a
  `Check` or `NameReport` whose finding rule ids exist; every name carries `PERSON_NAME_CHECK`; `*_changes` return
  changes that `ChangeSet` accepts and that only touch the step's `STEP_PATHS`.
- C guarantees: a returned palette, applied through `palette_changes`, gives a core on which `checks.check_core`
  with the same `Config` finds no error; same inputs and seed give equal `Palettes`; no palette colour equals a
  rival lead; every type suggestion's families are in the catalogue with their licence notes and
  `PERSON_FONT_CHECK`; every `fonts.yaml` entry's licence was read at its `license_source`.
- D guarantees: `check_logo` works on the bytes it is given, finds every non-brand fill and stroke colour, and bounds work
  on hostile SVG (entity expansion, huge files); `starter_patterns` returns `Patterns` valid against the core it was
  given; `book_html` is self-contained (no URL with `://` except the SVG namespace), escapes every brand string and
  lists pending proposals apart from approved values.
- E guarantees: every adapter calls `service.py` only; no tool reaches a deciding or person-only operation; tool
  names and parameters as in the connector contract; person commands need a terminal and a typed confirmation.

Dependencies: A, B, C and D depend only on the waist and run in parallel. E needs A to D merged. The golden test
says which lanes each step needs.

### Wave plan and hard exit criteria
Every criterion is green on `main` (CEO's ladder on integrated main) before the next wave's leads spawn.

**Wave 0 - the waist (architect; this branch).**
- W0-1 `tests/test_bb_waist.py` green (190 tests): fixture hashes; old proposals, decisions, history and cores load
  and dump byte-identically; the replay of main's scenario (written by main at 4c48ac5 from `tests/fixtures/bb/start`,
  covering a non-colour item, an added art key, an interrupted approval and its resume, and a key a sub-brand
  already owns) writes the same bytes and kills the audit's mutants M8 and M9; `Proposal` fields unchanged and
  `Decision` only gains `changes`; change-set, rival, logo, dialogue and font schemas round-trip and refuse (incl.
  `file:///etc/passwd`); seam signatures; every builder module has a lane; negative space: no MCP tool reaches a
  deciding or person-only operation, only `store.py` and `cli.py` name a person-only operation, no builder module
  writes a file or names a store mutator or a connector, builder modules import only the allow-table, no module
  outside the store names a private Store method, `models.py` does no I/O. Each negative-space test went red
  on a planted violation (done by the architect; the CEO repeats one before merging).
- W0-2 the 460 existing tests pass unchanged except the authorised `_approve` guard in `tests/test_waist.py` and one
  new test in `tests/test_cli.py` (652 passed, 20 xfailed on this branch).
- W0-3 `tests/test_golden_bb.py` collected: 20 tests `@pending`, 1 passing (the fresh-repo fixture);
  `pytest --runxfail tests/test_golden_bb.py` fails only with `NotImplementedError` from a stub or a missing lane-E
  surface (no fixture or import error).
- W0-4 gates green on this branch: tests, models, agents-sync, no-mcp, single-writer, seams.
- W0-5 ADR-007 to ADR-011 accepted by the CEO; CR-7 approved and its registry delta applied.
- **Wave 0 acceptance (kernel sufficiency):** a throwaway kernel written only against the waist (models plus the
  existing store helpers, `propose_changes` and the change-set branch of `approve` monkeypatched in, not committed)
  passed the five lane-A golden tests (`unknown_pair`, `sub_brand`, `single_path`, `art_step`, `away_and_back`) and the spec's
  palette example (new, removed and kept keys, new pairs, one decision, earlier decision bytes unchanged, rollback
  restoring the old palette). Its first version validated after each change and failed; ADR-008 rule 0 fixes the
  design before lane A starts.

**Wave 1 - lanes A, B, C, D in parallel.**
- A exits when: `tests/test_changesets.py` has a test per ADR-008 rule (0 to 11), each on a main brand and a
  sub-brand, including: the palette swap applies with no intermediate validation; set on a missing key refused
  except `art.medium/style/system`; art values outside the catalogue refused; add of an existing key refused;
  remove of a parent-only key refused naming OQ-P0-08; a locked set or remove without its own evidence refused,
  also when the set carries evidence; a schema or Core failure leaves `proposals/` byte-identical; version major on
  locked or name, minor otherwise; staleness in all four directions (single after set, set after single, set after
  set, `old` drift); rejection records one decision with `changes`; resume after a crash between the decision
  append and the core write (patch `_write` to raise on core.yaml once) completes and the core hashes to the
  decision's `core_sha256`, and refuses when core.yaml was edited in between; rollback across a set restores every
  changed key; `retired_colors` returns the old values of set and removed colours from a set; `edited_by_hand`
  is silent after a set approval. `tests/test_brand_assets.py` proves: rival and logo writers refuse overwrite,
  files above `MAX_ASSET_BYTES`, a folder whose name differs from the record id, and logo colours that are not core
  keys; a sub-brand reads its parent's rivals and logo until it has its own folder; `start_patterns` writes over an
  empty patterns.yaml and refuses one with patterns; `brandos/studio/dashboard.py` and the CLI `proposals` list
  render a change set; `logo_files` returns the listed files' bytes and skips none silently. The replay test and
  every existing test pass unchanged; single-writer gate green; golden tests `unknown_pair`, `sub_brand`,
  `single_path`, `art_step`, `away_and_back`, `rivals_are_person_records` pass and lose their markers.
- B exits when: `tests/test_builder_text.py` proves the six dialogue files validate and cite loaded rule ids;
  `check_names` on the acceptance example (Moorlamp passes, Rivala too close to Rival A, X9 fails the letters rule),
  the edit-distance boundary (2 flagged, 3 not), a shared 4-letter stem, 1 and 15 letters refused, an existing brand
  id refused, case-insensitive matching, and `PERSON_NAME_CHECK` on every name; `rules/naming.yaml` holds one
  `evidence: house_rule` rule per naming check with no sources, and every rule id a builder finding cites (collected
  from the source) exists; `check_strategy` flags a two-sentence positioning and returns `keep-the-promise` to judge;
  `check_voice` flags an avoid word as a whole word in any case, accepts 24 words and refuses 25, returns
  `plain-words` and `steady-voice`; `voice_guide(apply(voice_changes(core, g))) == g`; `strategy_changes` touches
  only differing strategy keys; `builder_steps` gives the statuses of a scripted scenario (fresh, one open set,
  approved). Golden `dialogues_load`, `dialogue_answers_match_contracts` pass; with A merged, `new_brand_starts`,
  `strategy_step`, `name_step`, `voice_step` pass.
- C exits when: `tests/test_builder_palettes.py` proves the acceptance examples: with rival leads #1D3F8F and
  #D9482B every lead is at least `rival_distance` from both; every pair meets its floor; brandos.toml text 7.0 makes
  every text pair >= 7.0; equal inputs give equal results; `rival_distance` 100 returns no palette and a `blocked`
  line naming the rival distance; no palette colour equals a rival lead; for every palette over a grid of 20 seeds
  and 3 answer sets, `check_core` on the core changed by `palette_changes` has no error (computed with
  `checks.check_core`, not the lane's own maths). `tests/test_builder_fonts.py`: every `fonts.yaml` entry validates,
  has an https `license_source` and a `checked` date not in the future; `suggest_type` gives 2 to 4 pairs on the
  golden catalogue, covers the asked scripts, carries `PERSON_FONT_CHECK` and a note per family, and none from an
  empty catalogue. The auditor opens every `license_source` and confirms the SPDX id; any entry it cannot confirm is
  removed before merge. With A merged, golden `palette_change_set`, `type_step` pass.
- D exits when: `tests/test_builder_logo.py` proves `check_logo` reports a missing file, a JPG, each fill and stroke
  colour outside the brand (attributes and `style=`), each missing required kind, unset sizes, and returns within
  1 s on an SVG with an entity-expansion payload and a 25 MB file; `logo_brief` names the brand, positioning,
  colours, rivals and the three kinds; `rival_warnings` names unmatched rivals and competitors.
  `tests/test_builder_book.py`: `book_html` holds every approved colour and pair with its contrast number, no `://`
  except the SVG namespace, no `<script`, `<link` or `@import`, escaped brand text, logo files inlined, pending
  proposals in their own section; `starter_patterns` returns the three ids and validates against the core. Golden
  `book_escapes`, `validate_warnings` pass; with A merged, `logo_step`, `starter_patterns_then_the_book` pass.
- Wave 1 integrated: with A to D on main, the 18 golden tests for lanes A to D pass and lose their markers; full
  ladder green; the CEO applies the post-Wave-1 registry delta (`builder/fonts.yaml`, `brandos/store.py`, CR-7).

**Wave 2 - lane E.**
- E exits when: the MCP server serves 36 tools (24 + the 12 of FR-BB-14) with names and parameters as in the
  connector contract, only `propose_change`, `propose_changes` and the studio writers marked WRITE;
  `tests/test_waist.py` and `tests/test_bb_waist.py` negative space still green with the new tools (tool count
  assertions hold); every new tool result about one brand carries `brand`, `version`, `lineage`;
  `propose_changes` returns `next_step` naming `brandos approve`; `tests/test_cli_builder.py` proves every command
  in the connector contract, that person commands exit 2 without a terminal and change nothing without the typed
  brand id, that `approve` shows each change of a set and `proposals` lists a set as one line, that `validate`
  prints rival warnings and the logo check, and that `brandos book --out F` writes one file; the wheel ships
  `builder/` (`_copy_tracked` and `pyproject.toml`), and the installed wheel runs `brandos builder dialogue
  strategy`; versions agree at 0.4.0 (CR-8 for `.claude-plugin/plugin.json`); `skills/brand-builder/SKILL.md`
  and the AGENTS.md "Building a brand" section exist; `tests/test_docs.py` passes for the new docs page; golden
  `mcp_builder_tools`, `cli_builder_commands` pass.
- Wave 2 integrated (program done): no `@pending` marker left in `tests/test_golden_bb.py`; trace gate green for
  this spec; full ladder green.

### Gate ladder (proposed `company/gates.config` entries)
Wave 0 merge adds no gate: `tests` already runs `test_bb_waist.py` and `test_golden_bb.py`, and `single-writer`,
`no-mcp`, `seams` already cover the new package. Wire both of these at Wave 2 exit (red until then by design;
`trace-bb` today names BR-BB-02, 03, 04, FR-BB-13, 15 as orphans):
```json
{"name": "trace-bb", "command": "python3 .claude/hooks/trace_check.py --spec company/specs/spec-phase05-brand-builder.md", "blocking": true},
{"name": "golden-bb", "command": "! grep -q '^@pending' tests/test_golden_bb.py", "blocking": true}
```
Negative-space tests (generated complements of allow-tables), all in `tests/test_bb_waist.py`: person-only and
deciding operations are named only by `store.py` and `cli.py` and reached by no MCP tool; no builder module writes
a file (the single-writer gate's own detector) or names a store mutator or connector; every builder module has a
lane; every change op is known (a sixth op fails until ADR-008 has a rule for it). The golden path
(`tests/test_golden_bb.py`) is integrator-owned: lanes extend it through their report, the CEO merges.

### Frozen-surface registry (delta; CEO applies via CR-7)
Add now: `brandos/builder/contracts.py`, `tests/test_bb_waist.py`, `tests/test_golden_bb.py`,
`tests/fixtures/bb/**`, `brands/*/rivals/**`, `brands/*/logo/**` (exact JSON in CR-7). Add at Wave 1 exit:
`builder/fonts.yaml` (verified licence facts) and `brandos/store.py` (kernel and single writer). Existing entries
stay; `brandos/models.py` keeps its entry.

### CRs
- CR-7 (`company/change-requests/CR-7-bb-waist.md`): models.py additions, store stubs, registry delta.
- CR-8 (lane E files it before its first commit there): `.claude-plugin/plugin.json` version bump to 0.4.0.
- Lanes A to D touch no frozen surface. A lane that needs a waist change files a CR and waits.

### Open questions
- OQ-BB-01 Where do voice examples live: one item holding a list, or `voice.example-1..n`? Fallback: one item
  `voice.examples` whose value is lines joined by " | ". // OQ-BB-01 assumption
- OQ-BB-02 Palette size. Fallback: lead, one support, two neutrals, one functional alert (as the sample). // OQ-BB-02
  assumption
- OQ-BB-03 May an agent add rival examples it found on the web? Fallback: no; it lists them for a person to add with
  `brandos rival example`. // OQ-BB-03 assumption
- OQ-BB-04 Change sets on locked items: evidence once for the set, or per locked change? Fallback: per locked change;
  the set's own evidence does not count. // OQ-BB-04 assumption
- OQ-BB-05 Does a rename bump the major version, and need evidence? Fallback: major version, no evidence (the name
  has no status; a person approves it). // OQ-BB-05 assumption
- OQ-BB-06 Is a change set whose `check_core` finds an error refused, or saved? Fallback: saved with its findings,
  and the error blocks approval, as for a single path. Schema and Core failures are refused. // OQ-BB-06 assumption
- OQ-BB-07 Several logo versions of one kind (horizontal, stacked)? Fallback: yes; versions have ids, and each
  required kind needs at least one. // OQ-BB-07 assumption
- OQ-BB-08 Does a sub-brand inherit its parent's logo? Fallback: yes, the whole `logo/` folder, until it has its
  own (as rivals, FR-BB-12). // OQ-BB-08 assumption
- OQ-BB-09 A new brand from `brandos init` carries the sample's locked values; what evidence replaces them?
  Fallback: the agent cites the person's dialogue answers and date on each locked change; the approve screen shows
  it. The sample template is not changed. // OQ-BB-09 assumption
- OQ-BB-10 Can a change set put a sub-brand's `pairs` or `competitors` back to inheriting? Fallback: no, not in
  this phase; the child keeps its own list until a later phase adds a restore op. // OQ-BB-10 assumption

### Decisions recorded at ship (CEO, 2026-12-20)
- Connector contract: `check_strategy` and `check_voice` take an optional trailing `brand`; with it they also return
  `changes` from `strategy_changes` / `voice_changes`. Results that carry `changes` also carry `needs_evidence`, the
  changes touching locked items (ADR-008 rule 5).
- `validate`: own-logo colour, unreadable or uncheckable findings are errors; missing versions and unset sizes are
  warnings; a logo a sub-brand inherits only warns, labelled as inherited.
- `book --out` refuses targets in a brands folder, links, folders, and existing files without `--force`; plain write
  (CR-12 rejected: the single-writer allow-table for cli.py stays `open:w`).
- `check_names` input is bounded in service.py (50 names, 200 characters each).
- CRs in this program: CR-7 (+ Amendment 1, post-Wave-1 delta), CR-8, CR-9, CR-10, CR-11 approved; CR-12 rejected.
