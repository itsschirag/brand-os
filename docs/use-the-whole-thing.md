# Use the whole thing
<!-- Phase 0 docs page (FR-P0-15). -->

Keep your brand in its own git repository, next to its settings and the people who work on it. Brand OS is a tool
you install; your repo holds the data. You never edit Brand OS itself, and you upgrade it like any other dependency
(see [Upgrade](upgrade.md)).

The output below is real. Folder paths are shortened to `...`. Counts such as the number of rules change between
versions.

## Install

```bash
pip install brandos          # the library and the brandos command
pip install 'brandos[mcp]'   # also the MCP server for AI agents
```

Brand OS is not on PyPI yet. Until it is, install it from a copy of this repository: `pip install ./brand-os`, or
`pip install './brand-os[mcp]'` for the server too.

## Start a company repo

Run `brandos init` in an empty folder. A folder holding only `.git` counts as empty, so you can `git init` first.

```bash
mkdir acme-brand && cd acme-brand
git init
brandos init acme --name Acme
```

```text
Created a brand repo for Acme in .../acme-brand:
  company.yaml
  brands/acme/core.yaml
  brands/acme/patterns.yaml
  brands/acme/projects/.gitkeep
  rules/README.md
  .github/workflows/brand.yml
  CODEOWNERS
  README.md
  brandos.toml
Next: fill in company.yaml, replace the sample values in brands/acme/core.yaml, then run: brandos validate
```

Without `--name`, the name comes from the id (`acme-kids` becomes "Acme Kids"). An id is lower case letters, digits,
`-` and `_`, at most 80 characters; a name is one line of at most 500 characters.

`init` refuses, and writes nothing, when:

- the folder is not empty;
- any folder above it holds a `brandos.toml`, inside a git repo or not: add a brand there with `brandos brand new`
  instead;
- `BRANDOS_CONFIG` is set: unset it to start a new repo.

What each part holds:

| Path | What it is |
|---|---|
| `brandos.toml` | Company settings: rules switched off, stricter thresholds, extra rule folders. It also marks the repo root. |
| `company.yaml` | The company's name and its people, with their roles. |
| `rules/` | The company's own rules, beside the built-in ones. |
| `brands/<id>/core.yaml` | The brand: strategy, voice, colours, type, pairs, rivals and art. |
| `brands/<id>/patterns.yaml` | How the brand looks for each recurring job. A person writes it. |
| `brands/<id>/projects/` | One folder per project. Only counted for now; project files come in a later version. |
| `.github/workflows/brand.yml` | Runs `brandos validate` on every push and pull request. |
| `CODEOWNERS` | Who must review changes to `brands/**` and `company.yaml`. |

`core.yaml` starts as a copy of an invented sample. Replace every value and reason before anyone relies on it.
The repo's `README.md` names the brand; Markdown characters in the name are escaped there with a backslash.

Brand OS finds the repo from any folder inside it: it walks up from the current folder to the nearest
`brandos.toml`, stopping at the git root, and never above your home folder. Outside a git repo it only checks the
current folder. To point at a repo from elsewhere, set `BRANDOS_CONFIG` to its `brandos.toml`. `BRANDOS_BRANDS`, if
set, still names the brands folder and wins over everything else.

## Check everything

```bash
brandos validate
```

```text
Brands folder: .../acme-brand/brands
Company repo: .../acme-brand
  settings: 0 rules off, 1 company rule folders
  rules: 169 rules switched on and 8 conflicts loaded
  people: 1 in company.yaml
Acme v0.1: core.yaml is valid
  art: 84 mediums and 88 styles loaded
  decisions: 0 decisions recorded
  proposals: 0 proposals on file
  patterns: 0 patterns (v0.1)
  projects: 0 projects
Palette checks:
  WARNING not-color-alone: lead and alert look alike with protanopia (distance 6.4); add a label, icon or shape
```

With no brand, `validate` checks `brandos.toml`, `company.yaml` and every brand. `brandos validate acme` checks the
settings and one brand. It exits 1 when a brand file, a setting or the palette has an error, or the brand does not
exist, and 0 otherwise. Warnings do not fail it.

## Settings: brandos.toml

Every key is optional. A missing key keeps the default, which is how Brand OS behaves with no company repo at all.
Unknown keys and unknown rule ids are errors, so a typo cannot pass silently.

```toml
schema_version = 1

[rules]
off = ["not-color-alone"]   # rule ids to switch off
folders = ["rules"]         # the company's own rule folders, inside this repo

[thresholds]
cvd_distance = 8.0          # how far apart signal colours must look for colour-blind viewers (0-100)
rival_distance = 10.0       # how far the lead colour must be from each rival's (0-100)

[thresholds.contrast]       # minimum contrast per use
text = 7.0
large_text = 3.0
ui = 3.0

[reviewer]
ai = "none"                 # the only choice in this version
```

- **Rules off.** A rule switched off is gone from `get_rules`, `review`, every check and the studio. No finding
  cites it.
- **Contrast.** You may raise the minimums, never lower them below WCAG 2.2 AA (text 4.5, large text 3.0, UI 3.0).
  A lower value is an error that names the key and the minimum.
- **Colour-blind and rival distances** must be numbers greater than 0.
- **Rule folders** must be inside the repo.

With `not-color-alone` off and text contrast raised to 7.0, the sample palette loses its warning and gains an error:

```text
  settings: 1 rules off, 1 company rule folders
  rules: 168 rules switched on and 8 conflicts loaded
...
Palette checks:
  ERROR   readable-contrast: alert on paper: contrast 6.06:1, needs 7.0:1 for text
```

An unknown rule id in `off` stops the palette checks and names it:

```text
  ERROR   settings: .../acme-brand/brandos.toml: rules.off names unknown rule ids: no-such-rule
```

## The company's own rules

Put `*.yaml` files in `rules/`, or in any folder listed in `[rules] folders`. They use the same shape as the built-in
rules in Brand OS's `rules/design.yaml`:

```yaml
- id: acme-logo-on-paper
  level: must_pass
  judge: human
  stages: [express, launch]
  engines: [brand]
  rule: "Place the logo on the paper background only."
  check: "Every placement shows the logo on paper (#FAF6EE)."
  evidence: house_rule
  informed_by: "Acme brand team"
```

They load beside the built-in rules, and `review` and `get_rules` list them like any other. An id that a built-in
rule already uses is an error naming both files:

```text
  ERROR   settings: rule id 'one-concept' is used twice: in rules/design.yaml (built-in) and acme-brand/rules/clash.yaml
```

## People: company.yaml

```yaml
schema_version: 1
name: Acme
people:
- id: chirag
  name: Chirag
  role: founder
- id: priya
  name: Priya
  role: designer
  type: freelance          # in-house, freelance or agency
  brands: [acme-kids]
  projects: [back-to-school]
```

- `id` is a short unique slug; `name` is the person's name.
- `role` is one of `founder`, `creative-director`, `brand-manager`, `designer`, `agency`, `ai-agent`.
- `type`, `brands` and `projects` are optional. Every brand in `brands` must exist in this repo.

Edit `company.yaml` by hand; CODEOWNERS makes that change need a review. `brandos validate` (with no brand) checks it
and exits 1 on a problem. It shows the first problem in the file, so fix it and run again. With `role: boss`:

```text
  ERROR   people: .../acme-brand/company.yaml: people 2 (priya).role: Input should be 'founder', 'creative-director', 'brand-manager', 'designer', 'agency' or 'ai-agent'
```

With that fixed, and `brands: [acme-teens]`, a brand the repo does not have:

```text
  ERROR   people: .../acme-brand/company.yaml: people 'priya'.brands names unknown brands: acme-teens; brands here: acme, acme-kids
```

Roles are recorded, not enforced, in this version. Nothing yet stops a designer from doing what a founder can, except
that approving still needs a person at a terminal (see below).

## Sub-brands

A sub-brand holds only what differs from its parent.

```bash
brandos brand new acme-kids --extends acme
```

```text
Created .../acme-brand/brands/acme-kids/core.yaml
It uses every value of acme and holds only what differs. Then run: brandos validate acme-kids
```

The new file:

```yaml
# A sub-brand of acme. It uses every acme value and holds only what differs.
schema_version: 1
id: acme-kids
name: Acme Kids
version: '0.1'
extends: acme
```

`brandos brand new acme-uk` without `--extends` adds a full brand from the sample instead. (`brandos new` is a
different command: it adds a brand to a single project's `.brand-os/brands` folder. In a company repo it refuses and
points you to `brandos brand new`.) Both refuse an id that
already exists, and both need a company repo (run `brandos init` first). They also refuse when `BRANDOS_BRANDS`
points anywhere but the repo's own `brands/` folder.

How a sub-brand reads its parent:

- **Strategy, voice, colours, type and art** merge per key: per colour name, per font role, and so on. Set
  `colors.glow` in the child and every other colour still comes from the parent. Each key the child sets is a
  complete entry: for a colour, `value`, `role`, `status` and `reason`. A child entry with only a `value` is refused.
- **Pairs and rivals** are lists: the child's list replaces the parent's when set, otherwise the parent's applies.
- **Rules and patterns** of the parent apply to the child. The child may add its own patterns.
- **Locked stays locked.** A key the parent locked is locked in the child too, even where the child sets it.
  Changing it needs the same evidence as changing it in the parent.
- Changes to the parent flow down, except where the child set its own value.
- A brand may have at most 3 parent brands. An unknown parent or a cycle is an error:

```text
Error: brands extend each other in a cycle: kid-a -> kid-b -> kid-a
```

For example, acme-kids with a brighter glow. Its whole `core.yaml`:

```yaml
# A sub-brand of acme. It uses every acme value and holds only what differs.
schema_version: 1
id: acme-kids
name: Acme Kids
version: '0.1'
extends: acme
colors:
  glow:
    value: '#F2C14E'
    role: support
    status: flexible
    reason: Brighter for children
```

```bash
brandos validate acme-kids
brandos review acme-kids --colors '#1F5C4A' '#F2C14E'
brandos review acme-kids --colors '#E8A33D'
```

The first line of `validate` names the parent:

```text
Acme Kids v0.1, extends acme v0.1: core.yaml is valid
```

The parent's lead `#1F5C4A` and the child's glow `#F2C14E` pass. The parent's own glow `#E8A33D` does not, because the
child replaced it:

```text
# Review of acme-kids v0.1
Reads from: acme-kids v0.1, acme v0.1

## Code checks
Passed.
```

```text
## Code checks
Failed.
- ERROR use-approved-values: \#E8A33D is not in the brand; nearest is 'glow' \#F2C14E
```

With only `value: '#F2C14E'` under `glow`, the file is refused:

```text
Error: .../acme-brand/brands/acme-kids/core.yaml: colors.glow.status: Field required; colors.glow.reason: Field required; colors.glow.role: Field required
```

The merged view is computed when it is read. It is never written into the child's file, and a proposal on a sub-brand
changes only the child's file.

While a brand is new, fill in its `core.yaml` by hand, as `init` and `brand new` tell you. After that, change it
through proposals that a person approves.

## Review a design

`brandos review` checks values read from a finished design and lists the rules that a person or an agent must judge.
It gives the same result as the MCP tool `review_design`.

```bash
brandos review acme --colors '#1F5C4A' '#FF00FF' --fonts Inter --pairs '#1C1B19:#FAF6EE:text'
brandos review acme --size 1080x1080 --colors '#1F5C4A'
brandos review acme-kids --format json
```

| Flag | What to pass |
|---|---|
| `--pattern ID` | The pattern the work follows, from the brand's `patterns.yaml`. |
| `--colors HEX ...` | Colours read from the design. |
| `--fonts NAME ...` | Fonts read from the design. |
| `--pairs FG:BG[:use] ...` | Text and background colours; `use` is `text`, `large_text` or `ui` (default `text`). |
| `--size WxH` | The size in pixels. |
| `--engine ENGINE` | `brand`, `ui`, `advertising` or `product`, to choose the rules. Default: the pattern's engine. |
| `--stage STAGE` | `discover`, `define`, `express`, `launch`, `grow` or `mature`. Default: `express` and `launch`. |
| `--format md\|json` | `md` for people (the default), `json` for tools. |

The Markdown starts like this when a colour is outside the brand:

```text
# Review of acme v0.1

## Code checks
Failed.
- ERROR use-approved-values: \#FF00FF is not in the brand; nearest is 'alert' \#B3261E
```

Markdown characters from brand text, such as `#`, `*` and `[`, are escaped with a backslash, so brand text can never
turn into a heading, a link or HTML. The JSON format is not escaped.

`review` exits 0 when every code check passed, 1 when a code check found an error, and 2 when it could not review:
an unknown brand or pattern, a bad colour, pair or size, or bad settings. There is no score, and a review approves
nothing. `brandos --help` lists the exit codes.

## CI and CODEOWNERS

`init` writes a workflow that runs `brandos validate` on every push and pull request:

```yaml
      - run: pip install brandos   # pin the version your team uses, such as brandos==0.5.0
      - run: brandos validate
```

Pin the version you use. Until Brand OS is on PyPI, change the install line to install from your copy of Brand OS.

`CODEOWNERS` asks for a review of every change to `brands/**` and `company.yaml`:

```text
/brands/** @your-org/brand-owners
/company.yaml @your-org/brand-owners
```

Replace `@your-org/brand-owners` with real GitHub users or teams. GitHub only requires their review when branch
protection turns on "Require review from Code Owners".

## Approval stays with a person

Agents propose changes. Only a person approves, rejects or rolls back, in their own terminal:

```bash
brandos proposals acme
brandos approve acme <proposal>
brandos reject acme <proposal>
brandos rollback acme <version>
```

`approve`, `reject` and `rollback` show the change and its checks, then ask you to type the proposal id (or the
version) to confirm. Without a terminal they refuse and exit 2. `brandos init` and `brandos brand new` create files;
they never approve anything.

A pull request review and the typed confirmation are separate steps: CODEOWNERS decides who reviews a change to the
files, and the typed confirmation decides when a proposal becomes the brand. Neither is a security barrier against
someone with write access to the repo. Once a brand has at least one approved change, `brandos validate` warns when
its `core.yaml` was changed outside an approval. Before the first approval there is nothing to compare with, so a
hand edit gives no warning.
