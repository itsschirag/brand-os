# Brand OS

One versioned record of a brand, served over MCP to any agent. Brand OS stores decisions, rules and approved values.
Your agent (Claude Code, Codex or another) connects it to Figma, Canva and other tools.

## Commands

Run from this folder:

    .venv/bin/brandos validate sample          # check files and palette
    .venv/bin/brandos proposals sample         # changes waiting for you
    .venv/bin/brandos approve sample p0001     # review and approve one
    .venv/bin/brandos reject sample p0001
    .venv/bin/python -m pytest                 # tests

## Install as a Claude Code plugin

    /plugin marketplace add itsschirag/brand-os
    /plugin install brand-os@brand-os

You need [uv](https://docs.astral.sh/uv/), or Python 3.11+ with `venv` (on Debian/Ubuntu: `sudo apt install python3-venv`).
The first start builds a private Python environment, which takes a minute.

- Brands are stored in your project, in `.brand-os/brands/<id>/`. Commit that folder with your project if you want to keep its history.
- Start a brand from your project folder with `~/.claude/plugins/data/<brand-os folder>/brandos new <id> "<Name>"`, then replace every value in its `core.yaml`.
- The same `brandos` command approves changes. Claude shows its full path whenever it proposes a change.
- The plugin works in Claude Code and in Cowork in the desktop app. claude.ai needs a hosted connector, which this repo doesn't include yet.

## Connect an agent (from a clone of this repo)

- **Claude Code:** copy `.mcp.example.json` to `.mcp.json`, replace `/path/to/brand-os` with this folder's full path, then start Claude Code here and accept the `brand-os` server.
- **Codex:** `codex mcp add brand-os -- /path/to/brand-os/.venv/bin/brandos-mcp`
- **Other MCP clients:** add a stdio server that runs `/path/to/brand-os/.venv/bin/brandos-mcp`.

Agents that don't read `AGENTS.md` still get a short version of it from the server.

## Add a brand

Copy `brands/sample/core.yaml` to `brands/<id>/core.yaml`, set `id` to the folder name, edit it, then run `validate`.

## Knowledge

`knowledge/` sorts what the curated books teach into eight boxes. Start with `knowledge/README.md`.

## Rules

- `rules/design.yaml` and `rules/psychology.yaml`: all rules (book-based rules cite notes; a few house rules and WCAG checks do not).
- Each rule from a book lists its `sources`: notes in `rules/evidence/` with a page number and a short exact quote.
- `rules/audit/` holds the independent auditor's verdict on each rule. Rules it found to say the same thing were later merged, so a few old ids there no longer exist.
- `rules/conflicts/conflicts.yaml` lists rules that pull in different directions, rates the evidence for each side and says where each applies. The same scope is in each rule's `applies_when`.

## Art

- `art/forms.yaml`: 84 art mediums (photography, illustration, 3D, motion and more) and 88 styles (art movements from Classical to Art Deco and Bauhaus, and regional traditions). This catalog is general art knowledge, not the books.
- `art/dialogue.yaml`: the questions to ask before choosing. `suggest_art` (MCP) and `brandos art` (terminal) rank options from the answers.
- `rules/art.yaml`: rules for choosing and making art. Book-based ones cite notes; rights, consent, AI and accessibility rules are labeled house rules or standards.
- The chosen medium and style live in the brand core under `art`, changed only through an approved proposal.

## Limits

- The server has no approve tool, and the command needs a terminal and a typed confirmation. This prevents accidents;
  it is not a security barrier. An agent with full shell access could still edit the files.
- Color-blindness and competitor thresholds are house heuristics to tune.
- `brands/sample`, its competitors and its choices are invented.
- Approving a change rewrites `core.yaml`, so comments in that file are lost.
