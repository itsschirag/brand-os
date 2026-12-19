---
name: brand-os
description: How to work with Brand OS, the brand's approved decisions, rules and art direction. Use before creating, checking or reviewing any design, copy, UI, ad or artwork for a brand, when choosing a brand's art, or when changing a brand value.
---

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

## Where brands live

Brands are stored in the project, in `.brand-os/brands/<id>/core.yaml`. If `list_brands` returns nothing,
ask the person to start one in their terminal, from the project folder (any subfolder works too):

    ~/.claude/plugins/data/<plugin-folder>/brandos new <id> "<Brand Name>"

The exact command path appears in the `next_step` of any `propose_change` result; if you don't have it yet,
tell the person to look in `~/.claude/plugins/data/` for the folder whose name starts with `brand-os`.
The new file holds the sample's invented values. Help the person decide real values in conversation,
but the person writes them into `core.yaml` and runs `brandos validate <id>`.

## Choosing the brand's art

1. Call `get_art_dialogue` and ask the person its questions in plain words. Fill in what the brand core already answers and confirm it.
2. Call `suggest_art` with the answers. Offer two or three pairings of one medium and one style, with reasons and watch-outs. Never decide for them.
3. Sketch each pairing in a real layout before anyone commissions finished art.
4. Record the person's choice with `propose_change` on `art.medium` and `art.style`. A person approves it like any other change.
5. Follow the rules each suggestion lists, especially the must-pass ones on rights, consent, AI and living traditions.

## Changing a brand

- Use `propose_change` with a reason. Locked items also need real evidence; never make it up.
- Only a person approves, by running the `approve` command from `next_step` in their own terminal.
  By policy, never run `approve`, `reject` or `rollback` yourself, and never edit `core.yaml`, `patterns.yaml`,
  `decisions.yaml`, `history/` or `proposals/` to get around this. The terminal step prevents accidents; it relies on
  you to respect it.
- Patterns are written by a person. If one looks wrong or missing, suggest the change to the person.
- After approval, call `get_tokens` again, update the connected tools, then run `check_design`.
