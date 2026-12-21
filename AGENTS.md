# Working with Brand OS

Brand OS holds approved brand decisions. You, the agent, connect it to other tools.

1. Call `get_brand`, then `get_rules` for the stage or engine you are working on, before creating anything for a brand. Ask for full detail with `ids` only for the rules you apply.
2. Take exact values from `get_tokens`. Never invent or round a brand value.
   For a recurring piece (a post, a page, an ad), call `get_patterns` and follow the matching pattern.
3. Apply them with whatever connection you have: Figma, Canva, code or another tool. If you have none, say so.
4. Read the real values back from that tool and pass them to `check_design`. Do not check from memory.
   For a full review, call `review_design` with those values and the pattern, then follow its `how_to_report`.
   Compare the work with the approved examples yourself, give no overall score, and leave the decision to a person.
5. Report errors, warnings and what was not checked. Rules judged by `human` need a person.
6. When two rules conflict, `get_rules` returns the rated trade-off: show it and let the user choose. Each rule's `applies_when` says where it fits.

For the reasoning behind a decision, open the matching box in `knowledge/`. Boxes advise; approved brand values and rules win.

## Choosing the brand's art

1. Call `get_art_dialogue` and ask the person its questions in plain words. Fill in what the brand core already answers and confirm it.
2. Call `suggest_art` with the answers. Offer two or three pairings of one medium and one style, with reasons and watch-outs. Never decide for them.
3. Sketch each pairing in a real layout before anyone commissions finished art.
4. Record the person's choice with `propose_change` on `art.medium` and `art.style`. A person approves it like any other change.
5. Follow the rules each suggestion lists, especially the must-pass ones on rights, consent, AI and living traditions.

## Building a brand

To take a new brand from the sample values to an approved brand, follow `skills/brand-builder/SKILL.md`.

1. Call `get_builder_steps` and work on its `next` step: strategy, rivals, name, voice, colors, type, art, logo,
   patterns, then the book.
2. Ask the step's questions from `get_builder_dialogue` in plain words. Fill in what the brand already answers and
   confirm it with the person.
3. Run the step's check or suggestion. Offer two or three options with reasons and watch-outs. Never decide for them.
4. Record the person's choice with `propose_changes`, using the `changes` the check or suggestion returned. Put the
   person's answers and the date as evidence on each change listed in `needs_evidence`; never make it up.
5. Stop at each step until a person approves the proposal in their terminal.
6. Only a person adds rivals, logo files and starter patterns, with `brandos rival`, `brandos logo` and
   `brandos patterns start`. Trademark, domain, language and font licence checks are always theirs.

## Running the studio

To build or review a brand with the specialist team, follow `skills/studio/SKILL.md`. Use the smallest scope
that answers the question, never resolve disagreements yourself, and turn decisions into proposals for a person.

## Projects and submissions

To make work for a project, follow `skills/projects/SKILL.md`.

1. Call `get_project` and `get_brief` before making anything for a project. Work only in an active project, and pass
   `as_person` when you work for a freelancer or an agency.
2. Make the work, read the real values back, and call `review_design` with the pattern and `project`. Compare the
   work with its references yourself; give no score.
3. Submit the files and values with `submit_work`, `by` the person who made the work. Report the findings, what was
   not checked and `next_step`.
4. Only a person approves, asks for changes, rejects or withdraws, by typing the revision's full path in their own
   terminal. Only a person creates or changes a project or adds an exception. Never run those commands yourself,
   and never edit files under `projects/` or `memory/` to get around this.
5. `--as` is self-declared until logins exist: it records who acted, it does not prove it.

## Changing a brand

- Use `propose_change` with a reason. Locked items also need real evidence; never make it up.
- By policy, only a person approves, rejects or rolls back, by running `brandos` in their own terminal. Never run
  those commands yourself, and never edit `core.yaml`, `patterns.yaml`, `decisions.yaml`, `history/` or `proposals/`
  to get around this. The terminal step prevents accidents; it cannot stop an agent with shell access, so it relies on you.
- Patterns are written by a person. If one looks wrong or missing, suggest the change to the person.
- After approval, call `get_tokens` again, update the connected tools, then run `check_design`.
