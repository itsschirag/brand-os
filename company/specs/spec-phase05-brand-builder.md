# SPEC: Phase 0.5 - Brand Builder, and rival reference sets
_Type: program. Author: CEO, with the owner. Date: 2026-12-19._
_Status: DRAFT (architect pass before SPEC-READY)_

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
- Architect first: lands the change-set proposal model and store path (the waist: every lane proposes through it),
  the builder data schema, Rival and Logo models, the MCP/CLI surface names, ownership map and lanes.
- Frozen surfaces touched: brandos/models.py (ChangeSet/Proposal, Rival, Logo, builder data models),
  brandos/adapters/mcp.py tool surface (new tools), .claude-plugin (version), brand record formats (rivals/, logo/,
  proposals with change sets) -> CRs. store.py (kernel) changes for change sets: one lane owns it.
- Known hazards: decisions.yaml and history must round-trip change sets; `edited_by_hand` and rollback must work
  across a change-set approval; sub-brand change sets write only the child's own keys (ADR-004).
- Data integrity: fonts.yaml licence facts must be verified at the cited source; naming rules are house rules
  (`kind: house_rule`), no invented evidence quotes (CLAUDE.md).
- Lanes (provisional, architect confirms): A change sets (store, models, propose/approve/reject/rollback, MCP
  propose_changes); B dialogues + strategy/name/voice checks; C palettes + fonts; D logo + rivals (models, store
  readers/writers via lane A's patterns, CLI person commands); E book + starter patterns + adapters + skill/docs.
- Verification: gates; golden test for the builder path (init -> each step proposal -> approvals simulated in a temp
  repo -> book); auditor per lane.

### Open questions
- OQ-BB-01 Where do voice examples live: one item holding a list, or `voice.example-1..n`? Fallback: one item
  `voice.examples` whose value is lines joined by " | ". // OQ-BB-01 assumption
- OQ-BB-02 Palette size. Fallback: lead, one support, two neutrals, one functional alert (as the sample). // OQ-BB-02
  assumption
- OQ-BB-03 May an agent add rival examples it found on the web? Fallback: no; it lists them for a person to add with
  `brandos rival example`. // OQ-BB-03 assumption
- OQ-BB-04 Change sets on locked items: evidence once for the set, or per locked change? Fallback: per locked change.
  // OQ-BB-04 assumption
