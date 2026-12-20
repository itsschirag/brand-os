# Build a brand

`brandos init` starts a brand with invented sample values. The Brand Builder replaces them step by step: strategy,
rivals, name, voice, colours, type, art, logo, patterns, then a brand book. At each step Brand OS asks the
questions, checks the answers and suggests where code can suggest well. A person chooses. Every choice becomes a
proposal, and only a person approves it, in their terminal.

An AI agent usually walks you through it with the MCP tools (see `skills/brand-builder/SKILL.md`). Every step also
works from the command line. The output below is real. Folder paths are shortened to `...`, and long output is cut
where marked.

## Where you are

```bash
brandos builder steps acme
```

```text
# Builder steps for acme
Brand: acme v0.1

1. strategy: not started  <- next
   - how: Ask get_builder_dialogue('strategy'), check the draft with check_strategy, then propose_changes.
2. rivals: not started
   ...
3. name: approved
   ...
```

The name step starts approved: you typed the name at `brandos init`. Keep it, and nothing is proposed.

## The questions

```bash
brandos builder dialogue strategy
```

```text
# The strategy step

Rules: define-problem-first, you-are-not-the-audience, study-rivals-first, one-sentence-position, stand-apart, keep-the-promise

1. Who is the brand for? Describe the people, not a market size. (text, id audience)
   - why: Every later choice, from the name to the colours, is judged by whether it suits these people.
   - fills strategy.audience
...
```

The steps with questions are `strategy`, `name`, `voice`, `colors`, `type` and `logo`. Art uses `brandos art`.

## Check and suggest

Each command reads its answers from a YAML or JSON file (or `-` for standard input). Add `--format json` for the
same result the MCP tool gives.

```bash
brandos builder strategy --draft draft.yaml --brand acme
brandos builder names acme Moorlamp Rivala X9
brandos builder voice --guide voice.yaml --brand acme
brandos builder colors acme --answers colors.yaml --count 3
brandos builder type acme --answers type.yaml
brandos builder logo-brief acme
brandos builder logo-check acme
brandos builder starter acme
```

`strategy`, `names`, `voice` and `logo-check` exit 1 when a check fails. With `--brand`, `strategy` and `voice`
also list the changes that would record the draft on that brand.

```text
# Strategy check
Brand: acme v0.1
Passed.

## Still to judge
- one-sentence-position
- keep-the-promise

## For a person
- A person must confirm the promise is kept today and the proof is true before it is approved.

## Changes to propose
- set strategy.audience: Small cafes that roast their own beans
- set strategy.positioning: For small roasters, the only scale that logs every batch for them.
- set strategy.promise: Every batch is logged without typing
- add strategy.proof: The scale writes the log itself
- needs its own evidence (locked): strategy.audience, strategy.positioning, strategy.promise
```

The sample's strategy and lead colour are locked, so each of those changes needs evidence of its own: the person's
answers and the date. Name checks always end with the work only a person can do:

```text
## Moorlamp: passed
- for a person: Trademark, domain and language checks need a person.

## X9: failed
- ERROR name-length: 'X9' has 1 letter; a name needs 2 to 14.
```

Every palette `colors` returns has already passed contrast, colour-blindness and rival checks with your
`brandos.toml` settings:

```text
## palette-1
- lead #004E34 (lead): Drawn at OKLCh hue 163; 14.7 from the nearest rival lead (Rival C).
- glow #F19FD6 (support): Light accent apart from the lead; ink reads on it at contrast 8.7.
...
- passed readable-contrast: ink on paper (text) 16.17 (limit 4.5)
...
- passed open-color-space: lead and Rival A's lead \#1D3F8F 17.4 (limit 10)
```

## Approve a change set

A step's choice is one change set: several changes approved or rejected together. `brandos proposals` shows it as
one line; `brandos approve` shows every change before you type the id:

```text
Change set: 5 changes, approved or rejected together
  1. set     colors.lead (locked)
       from      "#1F5C4A"
       to        "#004E34"
       reason    "Drawn at OKLCh hue 163; 14.7 from the nearest rival lead (Rival C)."
       evidence  "The founder's answers in the builder dialogue, 2026-12-20"
  2. set     colors.glow
       from      "#E8A33D"
       to        "#F19FD6"
...
Version:  1.0
Checks:
  All code checks passed.
Type p0001 to approve it:
```

`brandos reject` shows the same list. A rollback restores every change of the set.

## What only a person writes

Rivals, logo files and starter patterns are records a person adds. Each command shows what it will write, then asks
you to type the brand id. Without a terminal it exits 2 and changes nothing.

```bash
brandos rival add acme northlight --name Northlight --lead-color "#1D3F8F"
brandos rival example acme northlight --file spring-ad.png --kind ad --source https://northlight.example/spring --seen 2026-12-01
brandos rival example acme northlight --link https://northlight.example/about --kind page --source https://northlight.example/about --seen 2026-12-01
brandos logo add acme main --kind full-color --file logo.svg --colors lead ink
brandos logo add acme mono --kind one-color --file logo-mono.svg --colors ink
brandos logo add acme reversed --kind reversed --file logo-reversed.svg --colors paper --background lead
brandos logo size acme --min-px 24 --clear-space 0.25
brandos patterns start acme
```

```text
Add rival northlight to acme:
  name        "Northlight"
  lead colour #1D3F8F
  site        (none)
Type acme to write it:
```

Rival work is evidence to compare with, never a template. `core.yaml`'s `competitors` stays the source for the colour
check, so after adding rivals (`--site URL` is optional), propose a change that replaces `competitors` with them. A link must be http or https.
`brandos patterns start` works only while the brand has no patterns.

## Validate

`brandos validate` now warns when rival folders and `competitors` disagree, and checks the logo once there is one.
A colour outside the brand, or a file it cannot read, fails it. A missing version or an unset size only warns, so a
logo you are still adding does not fail CI. A sub-brand that uses its parent's logo gets warnings only, each saying
"logo inherited from" the parent.

```text
  rivals: 1 rival folders
  WARNING rival folder 'northlight' (Northlight) matches no competitor in core.yaml; propose a competitors change or fix the rival's name
  ...
  logo: none yet - a person adds versions: see brandos logo add --help
```

## The brand book

```bash
brandos book acme --out acme-book.html
```

```text
Wrote the brand book to acme-book.html. Open it in a browser; print it to make a PDF.
```

One HTML file with no network links, fonts or scripts: name, strategy, voice, colours with their pairs and contrast,
type, art, logo, patterns and the rules a designer must know. It shows approved values only; proposals still waiting
for a person are listed apart. Without `--out` it prints the page. It never writes inside a brands folder, through a
link or over a folder, and it replaces an existing file only with `--force`.
