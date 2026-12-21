---
name: brand-builder
description: Build a new brand step by step with Brand OS, from the sample values `brandos init` writes to an approved strategy, name, voice, colours, type, art, logo, patterns and a brand book. Use when a person wants to set up, fill in or finish a brand, asks "where do we start" with a new brand, or asks to work on one builder step such as the palette or the name.
---

# Building a brand with Brand OS

A new brand starts with invented sample values. You walk the person through each step, in order. Brand OS asks the
questions, checks the answers and suggests where code can. The person chooses. You record the choice as a
proposal, and only the person approves it, in their own terminal.

## The rules for every step

1. Ask the step's questions in plain words, a few at a time. Fill in what the brand already answers (call
   `get_brand`) and confirm it with the person. Never invent an answer.
2. Run the step's check or suggestion. Show every finding, the rules left to judge and the work only a person can do.
3. Offer two or three options, each with its reasons and watch-outs. Never decide for the person.
4. When the person picks one, record it with `propose_changes`, with a reason. Use the `changes` the check or
   suggestion returned; do not write your own.
5. A change listed in `needs_evidence` touches a locked value. Put evidence on that change itself: the person's
   answers in this dialogue and today's date. Never make evidence up.
6. Give the person the `next_step` command. Stop. Do not start the next step until they have approved or rejected
   the proposal. Call `get_builder_steps` to see where things stand.
7. Never run `approve`, `reject`, `rollback`, `rival`, `logo` or `patterns start` yourself, and never edit files in
   the brand folder. Those are the person's. The terminal step prevents accidents; it relies on you to respect it.

## The steps, in order

Call `get_builder_steps(brand)`. It lists every step with its status (`not_started`, `proposed`, `approved`), how
to do it, and the `next` step. Work on `next`.

1. **Strategy.** `get_builder_dialogue("strategy")`, then `check_strategy(audience, positioning, promise, proof,
   brand)`. Positioning must be one sentence naming who and why. A person judges whether the promise is kept.
   Offer two or three wordings of the positioning. Propose the returned `changes`.
2. **Rivals.** Ask who the person competes with, as part of strategy. A person adds each rival in their terminal:
   `brandos rival add <brand> <rival-id> --name NAME --lead-color HEX`, and examples of the rival's real work with
   `brandos rival example`. You may suggest examples you found; never add them. Then propose a `replace` of
   `competitors` with each rival's name and lead colour: that list feeds the colour check. `get_rivals` shows what
   is on file. Rival work is evidence to compare with, never a template: never copy a rival's name, colours or words.
3. **Name.** `get_builder_dialogue("name")`. If the person keeps their name, run `check_names` on it, show what a
   person must still check, and propose nothing. Otherwise draft eight to twelve names, run `check_names(brand,
   names)`, drop every one that fails and offer three to five. Trademark, domain and language checks always need a
   person: never call a name clear to use. Propose `{"op": "set", "path": "name", "value": "<the name>"}`.
4. **Voice.** `get_builder_dialogue("voice")`, then `check_voice(tone, use, avoid, examples, brand)`. Fix every error
   with the person. On a sub-brand an empty list keeps what the parent has. Propose the returned `changes`.
5. **Colours.** `get_builder_dialogue("colors")`, then `suggest_palettes(brand, ...)` with the answers. Every palette
   returned already passed contrast, colour-blindness and rival checks: show the numbers and why each colour was
   placed. If none can be built, show the `blocked` line and ask which answer to relax. Offer two or three. Propose
   the chosen palette's `changes`.
6. **Type.** `get_builder_dialogue("type")`, then `suggest_type(brand, ...)`. Offer two or three pairs with their
   licence notes. A person must confirm each licence at its source before use: never call a font clear to use.
   Propose the chosen pair's `changes`.
7. **Art.** `get_art_dialogue`, then `suggest_art`. Offer two or three pairings of one medium and one style and
   sketch each in a real layout. Propose `set` on `art.medium` and `art.style`, each with a `reason`.
8. **Logo.** `get_builder_dialogue("logo")` and `get_logo_brief(brand)`. Give the brief to a designer or an AI tool
   and ask for several directions. A person adds the finished files (full colour, one colour, reversed) with
   `brandos logo add` and sets the sizes with `brandos logo size`. Then run `check_logo(brand)` and report every
   finding. It fails closed: a file it cannot read is an error, so ask for a plain SVG.
9. **Patterns.** `get_starter_patterns(brand)`. Show the draft (social post, website hero, business card). A person
   writes it with `brandos patterns start <brand>`, then edits it to fit real work.
10. **Book.** When every step before it is approved, the person runs `brandos book <brand> --out brand-book.html`.
    It shows approved values only; anything still waiting for a person is listed apart.

## Changes, in short

`propose_changes(brand, changes, reason, proposed_by, evidence)` saves one proposal that a person approves or rejects
as a whole. Each change is one of:

- `{"op": "set", "path": "colors.glow", "value": "#E9A43E", "reason": "..."}`: a new value, optionally a new reason.
- `{"op": "add", "path": "colors.sky", "item": {"value": "#DCE9F2", "role": "support", "status": "flexible", "reason": "..."}}`
- `{"op": "remove", "path": "colors.glow"}`
- `{"op": "replace", "path": "pairs", "value": [...]}` or `{"op": "replace", "path": "competitors", "value": [...]}`
- `{"op": "set", "path": "name", "value": "..."}`

Nothing is saved when the set is invalid; the error says why. Fix it with the person and propose again.

## After each approval

Call `get_builder_steps` again and move to `next`. After the colours and type are approved, call `get_tokens` and
update any connected tool (Figma, Canva, code), then run `check_design` on the real values.
