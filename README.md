<p align="center">
  <img src="assets/banner.svg" alt="Brand OS: brand decisions, design theory, branding and psychology rules, and art direction, served to any AI agent over MCP" width="100%">
</p>

<p align="center">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-1F5C4A"></a>
  <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-1F5C4A">
  <img alt="MCP server" src="https://img.shields.io/badge/MCP-42%20tools-E8A33D">
  <img alt="Claude Code plugin" src="https://img.shields.io/badge/Claude%20Code-plugin-E8A33D">
</p>

<p align="center">
  <b>One versioned record of a brand, and the rulebook your AI agents follow when they design for it.</b>
</p>

---

AI agents can make logos, pages, ads and decks in seconds, but every run invents a slightly different brand: a near-miss green, an unapproved font, a headline that breaks the voice.

**Brand OS** gives them one source of truth. It holds the brand's approved decisions, 169 rules drawn from design theory, branding and psychology, and a guided way to choose the brand's art. Your agent reads it over [MCP](https://modelcontextprotocol.io), does the work in Figma, Canva or code, then checks the result against it. Agents can **propose** changes; only a **person** can approve them.

## Contents

- [How it works](#how-it-works)
- [What's inside](#whats-inside)
- [Quick start](#quick-start)
- [Use it in a company](#use-it-in-a-company)
- [MCP tools](#mcp-tools)
- [Commands](#commands)
- [The rules, and how they're backed](#the-rules-and-how-theyre-backed)
- [Choosing the brand's art](#choosing-the-brands-art)
- [The studio: a team of specialist agents](#the-studio-a-team-of-specialist-agents)
- [Project layout](#project-layout)
- [Limits](#limits)
- [Roadmap](#roadmap)
- [License](#license)

## How it works

```mermaid
flowchart LR
    P([Person]) -- "brandos approve" --> CORE
    subgraph BOS[Brand OS]
        CORE[(Brand core<br/>core.yaml)]
        RULES[(169 rules<br/>design · branding · psychology)]
        ART[(Art catalogue<br/>+ dialogue)]
        PAT[(Patterns<br/>+ approved work)]
    end
    AGENT[AI agent<br/>Claude Code, Codex...] -- "get_brand · get_rules · get_tokens · get_patterns" --> BOS
    AGENT -- "design with exact values" --> TOOLS[Figma · Canva · code]
    TOOLS -- "values read back" --> AGENT
    AGENT -- "check_design · review_design" --> BOS
    AGENT -- "propose_change" --> PROP[/Proposal/]
    PROP --> P
```

1. **Read.** The agent fetches the brand, the rules that apply to the job, exact design tokens, and the pattern for the piece it is making.
2. **Make.** It works in whatever tool it's connected to, using only approved values.
3. **Check.** It reads the real colours, pairs and fonts back out of that tool and runs `check_design`, or `review_design` for a full review against the pattern and approved work. A person decides.
4. **Propose.** If the brand should change, it files a proposal with a reason, and evidence for locked items.
5. **Approve.** A person reviews it in a terminal. The version goes up and the old one is kept in `history/`.

## What's inside

| | |
|---|---|
| 🧭 **Brand core** | Strategy, voice, colours, type, allowed colour pairs, rivals and art, in one `core.yaml`. Every item has a reason and is **locked** or **flexible**. |
| 📚 **169 rules** | 103 design, 54 psychology and 12 art rules. Each says what to do, how to check it, why it works and where it applies. |
| 🔎 **Evidence levels** | Every rule is labelled by how strong its support is: research, expert practice, standard or house policy. |
| ⚖️ **8 rated conflicts** | Where principles pull in different directions, both sides are kept, rated for strength of evidence, and scoped to when each applies. |
| 🎨 **Art direction** | 84 mediums and 88 styles, from photography and 3D to Art Deco, Bauhaus and regional traditions, plus 9 questions that rank the best fits. |
| 🧩 **Patterns** | How the brand looks for each recurring job (a social post, a product page): what is fixed, what is free, what to avoid, and approved and discouraged examples. |
| ✅ **Checks** | WCAG contrast, colour-blind confusion, distance from rivals' colours, and unapproved or retired values in real work. |
| 🏗️ **Brand Builder** | A guided path from the sample values to an approved brand: strategy, rivals, name, voice, colours, type, art, logo, patterns, then the brand book. Each step checks or suggests; a person chooses. |
| 📁 **Projects** | Projects with a brief, a team and their own patterns. Designers submit work with its review; a person approves it, asks for changes or rejects it, and approved work becomes a reference for later work. Freelancers see only their projects. |
| 🔐 **Approval flow** | No MCP tool can approve or decide. People approve a proposal by typing its id, and decide on a submission by typing its full path, in a terminal; each decision is recorded with who, when and why. |
| 👥 **Studio** | Ten specialist agents build or review a brand from a brief, work independently, criticise each other's work, revise it, and get an independent score. Disagreements are tracked, not voted away. |
| 🧠 **Knowledge** | Eight topic files that explain the reasoning behind the rules, from brand strategy to production. |

## Quick start

### Option 1: Claude Code plugin

```text
/plugin marketplace add itsschirag/brand-os
/plugin install brand-os@brand-os
```

You need [uv](https://docs.astral.sh/uv/), or Python 3.11+ with `venv` (on Debian/Ubuntu: `sudo apt install python3-venv`). The first start builds a private Python environment, which takes about a minute.

- Brands are stored in your project, in `.brand-os/brands/<id>/`. Commit that folder if you want to keep its history.
- Start a brand from your project folder with `~/.claude/plugins/data/<brand-os folder>/brandos new <id> "<Name>"`, then replace every value in its `core.yaml`.
- The same `brandos` command approves changes. Claude shows its full path whenever it proposes one.
- The plugin works in Claude Code and in Cowork in the desktop app. claude.ai needs a hosted connector, which isn't built yet.

### Option 2: from source, with any MCP client

```bash
git clone https://github.com/itsschirag/brand-os.git
cd brand-os
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
# or, with uv:  uv venv && uv pip install -e ".[dev]"

.venv/bin/brandos validate sample      # check the invented sample brand
.venv/bin/python -m pytest             # run the tests
```

Then connect your agent:

- **Claude Code:** copy `.mcp.example.json` to `.mcp.json`, replace `/path/to/brand-os` with this folder's full path, start Claude Code here and accept the `brand-os` server.
- **Codex:** `codex mcp add brand-os -- /path/to/brand-os/.venv/bin/brandos-mcp`
- **Any other MCP client:** add a stdio server that runs `/path/to/brand-os/.venv/bin/brandos-mcp`.

Agents that don't read `AGENTS.md` still get a short version of it from the server.

### Option 3: as a Python package

```bash
pip install brandos            # the library and the brandos command
pip install 'brandos[mcp]'     # also the MCP server
```

Brand OS is not on PyPI yet. Until it is, run these from a copy of this repository with `pip install .` or
`pip install '.[mcp]'`.

### Where brands are stored

Brand OS looks for brands in this order:

1. The folder named by `BRANDOS_BRANDS`, if set.
2. `brands/` of a company repo: the nearest folder holding `brandos.toml`, up to the git root (or the one `BRANDOS_CONFIG` names).
3. The nearest `.brand-os/brands` folder, from the current folder upward, so commands work from any subfolder of a project.
4. With the plugin: `.brand-os/brands` in the current project, never the bundled sample.
5. Otherwise, the bundled `brands/` folder that holds the invented sample.

`brandos validate` prints the folder it used.

## Use it in a company

- [Use the whole thing](docs/use-the-whole-thing.md): `brandos init`, a company brand repo with settings, people,
  sub-brands, CI and CODEOWNERS.
- [Build a brand](docs/build-a-brand.md): the Brand Builder's steps, from strategy to the brand book.
- [Add to your stack](docs/add-to-your-stack.md): the Python library, the command line in a pipeline, MCP and the
  plugin.
- [Projects and submissions](docs/projects.md): projects, designers' submissions, a person's decisions, approved
  work as references, and exceptions.
- [Upgrade](docs/upgrade.md): versions, file formats and `brandos migrate`.
- [CHANGELOG](CHANGELOG.md): what changed in each version.

## MCP tools

| Tool | What it does |
|---|---|
| `list_brands` | Lists the available brand ids. |
| `get_brand` | Returns the approved brand, or one section: strategy, voice, colours, type, pairs, competitors, art or decisions. |
| `get_rules` | Returns a compact list of rules for a stage (discover → mature) and/or engine (brand, ui, advertising, product), with the rated trade-offs between them. Pass `ids` for full detail. |
| `get_tokens` | Returns approved colours and fonts as design tokens, ready for Figma or code. |
| `check_palette` | Checks the brand's own palette for contrast, colour-blind confusion and closeness to rivals. |
| `check_design` | Compares the colours, pairs and fonts found in real work with the approved brand. Anything outside the brand fails. |
| `propose_change` | Suggests a change with a reason. Locked items need evidence. Nothing changes until a person approves. |
| `list_proposals` | Lists changes waiting for a decision. |
| `get_patterns` | Returns the brand's patterns, filtered by task, channel or engine. |
| `review_design` | Reviews finished work: code findings (including pattern fit), the rules the agent must judge by looking, the ones a person must check, approved and discouraged examples to compare with, and how to report. With `project`, also the project's patterns and exceptions and earlier approved and rejected work. No score, and it approves nothing. |
| `get_art_dialogue` | Returns the 9 questions to ask before choosing art. |
| `get_art_catalog` | Returns the art mediums or styles, optionally by group. |
| `suggest_art` | Ranks medium and style pairings from the answers, with reasons, watch-outs and the rules that apply. |

The Brand Builder adds 12 tools that walk a new brand from the sample values to an approved brand (see
[Build a brand](docs/build-a-brand.md)):

| Tool | What it does |
|---|---|
| `get_builder_steps` | Lists the steps (strategy, rivals, name, voice, colours, type, art, logo, patterns, book) with their status, how to do each, and the next one. |
| `get_builder_dialogue` | Returns the questions for one step, in plain words, with why each is asked. |
| `check_strategy` | Checks a draft audience, positioning and promise; returns the rules left to judge. |
| `check_names` | Checks name options against the house naming rules and the brand's rivals. Trademark, domain and language checks always need a person. |
| `check_voice` | Checks a voice guide: tone, words to use and avoid, example lines. |
| `suggest_palettes` | Suggests palettes that already pass contrast, colour-blind and rival checks, with the numbers. |
| `suggest_type` | Suggests display and body pairs from open-licence fonts, each with its licence note. |
| `get_logo_brief` | Writes a logo brief for a designer or AI tool from the approved brand. |
| `check_logo` | Checks the logo files: SVG or PNG, brand colours only, the three versions, sizes set. |
| `get_starter_patterns` | Drafts patterns for a social post, a website hero and a business card. A person writes them. |
| `get_rivals` | Returns the rivals and examples of their work, as evidence, never a template. |
| `propose_changes` | Suggests several changes approved or rejected together, such as a whole palette. |

Projects add 6 tools (see [Projects and submissions](docs/projects.md)). Five only read; `submit_work` stores
work and its review, and decides nothing. With `as_person` (or `BRANDOS_AS`), reads show only the projects that
person may see.

| Tool | What it does |
|---|---|
| `list_projects` | Lists the brand's projects. |
| `get_project` | Returns one project: its record and history, the patterns it sees, its exceptions and submissions. |
| `get_brief` | Returns the designer brief for a project, in Markdown. |
| `list_submissions` | Lists submissions of one project or all, by state or by who made them. |
| `get_submission` | Returns one submission: every revision, its files and stored review, and every decision with its reason. |
| `submit_work` | Reviews work against its pattern and stores the files and review as a submission or a new revision. A person decides on it in their terminal. |

The [studio](#the-studio-a-team-of-specialist-agents) adds 11 more tools: `studio_start`, `studio_next`,
`studio_claim`, `studio_context`, `studio_submit`, `studio_review`, `studio_respond`, `studio_status`,
`studio_resolve`, `studio_report` and `studio_propose`. Each checks that the calling agent's role allows it.

## Commands

For people, in a terminal. Approving and rejecting only happen here.

| Command | What it does |
|---|---|
| `brandos new <id> "<Name>"` | Starts a brand for a single project in `./.brand-os/brands/` from the sample's layout. Replace every value. In a company repo it refuses: use `brandos brand new`. |
| `brandos init <id> [--name NAME]` | Starts a company brand repo in an empty folder. See [Use the whole thing](docs/use-the-whole-thing.md). |
| `brandos brand new <id> [--extends PARENT]` | Adds a brand, or a sub-brand, to the company repo. |
| `brandos validate [<id>]` | Checks every file of the brand (core, decisions, proposals, patterns, projects, submissions, memory), the rules and art data, and the palette. Warns if `core.yaml` was edited outside an approval. With no id: `brandos.toml`, `company.yaml` and every brand. |
| `brandos review <id> [--colors HEX ...] [--format md\|json]` | Checks values read from a design and lists the rules to judge, like `review_design`. Every flag is in [Use the whole thing](docs/use-the-whole-thing.md#review-a-design). |
| `brandos migrate [<id>]` | Upgrades older files to the current format. See [Upgrade](docs/upgrade.md). |
| `brandos proposals <id>` | Lists open proposals. |
| `brandos approve <id> <proposal>` | Shows the change (every change of a change set) and its checks, then asks you to type the id to approve. |
| `brandos reject <id> <proposal>` | Rejects a proposal; the rejection is recorded. |
| `brandos history <id>` | Lists saved versions. |
| `brandos rollback <id> <version>` | Restores a saved version as a new, higher version, after you type the version to confirm. |
| `brandos art` | Asks the art questions and prints ranked suggestions. |
| `brandos builder steps <id>` | Shows the Brand Builder's steps and the next one. `brandos builder dialogue`, `strategy`, `names`, `voice`, `colors`, `type`, `logo-brief`, `logo-check` and `starter` give the MCP tools' checks and suggestions. See [Build a brand](docs/build-a-brand.md). |
| `brandos rival add <id> <rival-id> --name NAME --lead-color HEX` | Adds a rival; `brandos rival example` adds an example of its work. You type the brand id to confirm. |
| `brandos logo add <id> <version-id> --kind KIND --file F` | Adds a logo version; `brandos logo size <id> --min-px 24 --clear-space 0.25` sets its sizes. You type the brand id to confirm. |
| `brandos patterns start <id>` | Writes the starter patterns while the brand has none. You type the brand id to confirm. |
| `brandos book <id> [--out FILE] [--force]` | Makes the brand book: one self-contained HTML page of the approved brand. |
| `brandos project new <id> <project-id> --name NAME --lead P --as P` | Creates a project; `--assign`, `--goal`, `--channel`, `--start` and `--due` fill it in. You type `<id>/<project-id>` to confirm. |
| `brandos project list <id>` | Lists the brand's projects. `brandos project show <id>/<project-id>` shows one. |
| `brandos project brief <id>/<project-id> [--out FILE] [--force]` | The designer brief: Markdown, or one HTML page with `--out`. |
| `brandos project change <id>/<project-id> --as P --reason R --status paused` | Changes a project's name, goal, channels, lead, team, dates or status. You type the project path to confirm. |
| `brandos submit <id>/<project-id> FILE... --pattern ID --by P [--values F]` | Reviews work and stores it with its review as `s<n>`; `--revise s<n>` adds a revision. No terminal needed. |
| `brandos submissions <id>[/<project-id>] [--state S] [--by P]` | Lists submissions. `brandos submission show <id>/<project-id>/s<n>` shows one, with every revision and decision. |
| `brandos submission approve <id>/<project-id>/s<n> --as P --reason R` | Decides on the latest revision: also `request-changes` (with `--feedback F`), `reject` and `withdraw`. You type the revision's full path to confirm. |
| `brandos exception add <id>/<project-id> --rule ID --owner P --as P --reason R --until DATE` | Excepts a warning-level rule in a project until a date; `brandos exception list` and `brandos exception end` exist. |
| `brandos studio list` | Lists studio runs. |
| `brandos studio status <run>` | Shows a run's tasks, open disagreements, items waiting for you, and token use. |
| `brandos studio report <run> [--html FILE]` | Prints the four separate results and can write the HTML dashboard. |
| `brandos studio decide <run> <item>` | Settles a disagreement the agents passed to a person. |

## The rules, and how they're backed

| File | Rules | Covers |
|---|---:|---|
| `rules/design.yaml` | 103 | Logos, colour, type, layout, UI/UX, naming, packaging, production |
| `rules/psychology.yaml` | 54 | Persuasion, memory, attention, decisions, trust, honest marketing |
| `rules/art.yaml` | 12 | Choosing and making art, rights, AI images, consent, accessibility |

Rules that pull against each other carry an `applies_when` scope saying where each one fits. Each rule has a **level** (31 must pass, 123 scored, 15 advisory), a **judge** (code, AI or a person), the **stages** and **engines** it applies to, and an honest **evidence label**:

| Evidence label | Rules | Meaning |
|---|---:|---|
| `research` | 47 | Backed by studies or measured results in design and psychology research. |
| `expert_opinion` | 108 | Established design and branding practice, without a formal study. |
| `standard` | 4 | An accessibility standard (WCAG). |
| `house_rule` | 10 | Brand OS policy: approved values, patterns, image rights, consent and AI art. |

**Grounded and checkable:**

- Each rule links to its supporting notes in `rules/evidence/`, so you can see why it exists.
- `rules/audit/` records an independent review of every rule, marking it supported, needing a fix, or rejected. Rules found to say the same thing were merged.
- `rules/conflicts/conflicts.yaml` rates both sides wherever two principles disagree and says where each applies. The same scope is in each rule's `applies_when`.

**What the rules cover:**

| Area | Examples |
|---|---|
| Design theory | Readable contrast, shared grids, one focal point and quiet space, typography, colour that survives every medium, consistency, visible controls and instant feedback |
| Branding | Positioning in one sentence, standing apart from rivals, recognisable brand cues, naming, plain taglines, brand extensions, managing change over time |
| Psychology | Attention, memory, familiarity, fewer choices at once, real social proof, no false scarcity, honest comparisons and prices, trust, and persuasion without manipulation |

## Patterns and design review

Colours and fonts can all be approved and the work still not look like the brand. Patterns cover the next level:
how the brand looks for one recurring job. A person writes them in `brands/<id>/patterns.yaml`. Each pattern lists:

- the **tasks**, **channels** and **sizes** it is for, and which **engine** (brand, ui, advertising, product);
- the brand **colours** and **fonts** it uses, a subset of the core;
- what it **must** do, where makers are **free** to choose, and what to **avoid**;
- **approved** and **discouraged** examples, as files in the brand folder or links;
- the **rules** that matter most for it.

`review_design` puts a review together. Code checks the values read back from the design against the brand and the pattern
(a brand colour the pattern leaves out is a warning). Brand OS does not see the work itself, so the review hands the agent
the AI-judged rules, the examples to compare with side by side, and how to report: findings by severity, each with the rule
or example it rests on, a suggested fix and a confidence level. There is **no overall score**, and work that takes a new
direction without breaking a must is flagged for a person as a possible new pattern, not as an error.

## Choosing the brand's art

Instead of "make it look nice", Brand OS asks nine questions: the art's job, its feel, where it will appear, how much is needed, budget, who makes it, the cultures involved, what rivals use, and what to avoid. It then ranks pairings of a **medium** (what the art is made with) and a **style** (the movement or period the look comes from).

> **Example:** for the sample lamp brand, answering *explain* and *show the product*, a *technical, warm, heritage* feel, and *print* and *packaging* ranks **technical and cutaway illustration** first, with **Arts and Crafts** tied for the top style.

Every suggestion comes with reasons, watch-outs and the rules that apply. Living cultural traditions rank low unless the brand names that culture, and when they do, the rules require working with, paying and crediting artists from that tradition. The chosen medium and style are stored in the brand core and only change through an approved proposal.

The art catalogue covers art history and practice, and has been spot-checked for errors.

## The studio: a team of specialist agents

Ask Claude Code to *"run the Brand OS studio on this brief"*. The main session becomes the orchestrator and hands
work to specialist subagents:

| Team | Agents |
|---|---|
| Strategy | Market Research · Consumer Psychology · Brand Strategist |
| Business | Commercial Strategy |
| Creative | Creative Director · Brand Voice · Visual Identity |
| Quality | Consistency Auditor · Devil's Advocate · Independent Evaluator |

```mermaid
flowchart LR
    B[Brief] --> C[Independent drafts]
    C --> R[Peer review]
    R --> P[Replies and revisions]
    P -->|points still open| R
    P --> A[Audit and challenge]
    A --> E[Independent evaluation]
    E --> H{{Person decides}}
```

- **Independent first.** Agents in the same phase can't see each other's work until they've submitted their own.
- **Real criticism.** Every point names its target, severity, kind and evidence. Authors must answer each one; revisions become new versions and the originals are kept.
- **Disagreements are tracked.** Contradictions, unsupported claims, big score gaps, locked-value clashes, accessibility and cultural risks are flagged automatically, then sent for research or to a person. Nothing is settled by vote.
- **Four separate results.** Brand quality (a weighted 10-part rubric), rule compliance, process quality, and market performance, which only real customers can show.
- **People stay in charge.** The studio never changes a brand. Its decisions become normal proposals that a person approves.
- **Pay for what you need.** Scopes run 1, 3, 6 or 10 agents, with bounded review rounds and a token budget.

Agents without MCP can use the same engine through `brandos-studio <operation> '<json>'`. Details are in
[`docs/studio/`](docs/studio/).

## Project layout

```text
brand-os/
├── brandos/              # the program: models, store, checks, colour maths, art, service, MCP server, CLI
│   ├── builder/          # the Brand Builder: dialogues, checks, palettes, fonts, logo and book
│   ├── projects/         # projects, submissions, decisions, exceptions, briefs and references
│   ├── adapters/         # the MCP adapter; every adapter calls service.py
│   └── studio/           # the multi-agent engine, dashboard and JSON command
├── studio/               # agents.yaml (the 11 agent specs) and rubric.yaml
├── agents/               # the specialist subagents, generated from studio/agents.yaml
├── brands/sample/        # an invented example brand (Moorlamp), with patterns.yaml and references/
├── rules/
│   ├── design.yaml  psychology.yaml  art.yaml
│   ├── evidence/         # supporting notes for each rule
│   ├── audit/            # the independent auditor's verdicts
│   └── conflicts/        # rated disagreements between principles
├── art/                  # forms.yaml (84 mediums, 88 styles) and dialogue.yaml
├── knowledge/            # eight topic files on design, branding and psychology
├── skills/               # brand-os, brand-builder, projects (submissions) and studio (how to run the team)
├── docs/                 # company use, your stack, building a brand, projects, upgrades
│   └── studio/           # architecture, registry, protocol, evaluation, governance, testing, cost
├── testset/              # a made-up company (Larkspur) and 20 samples that test Brand OS end to end
├── .claude-plugin/       # plugin and marketplace manifests
├── scripts/brandos-mcp   # plugin start-up script
├── tests/
└── AGENTS.md             # how agents should work with Brand OS
```

## Limits

- **Approval prevents accidents; it isn't a security barrier.** The server has no approve tool, the command needs a terminal and a typed confirmation, and proposal text is shown escaped so it can't disguise itself. But an agent with full shell access could still edit the files; `brandos validate` warns when `core.yaml` changed outside an approval. The recorded approver is the terminal's login name, not a verified identity.
- **Locking is POSIX-only.** On Windows, avoid two people approving the same brand at the same moment.
- **Code checks colours, fonts and contrast only.** `check_design` doesn't check colour-blind confusion; `check_palette` does, for the brand palette. Every other rule is judged by an AI or a person, and the tools list those so they still get checked.
- **Colour-blind and rival-distance thresholds** are house settings, meant to be tuned.
- **A design's colours are not compared with rivals' colours.** Only the brand's own palette is. A design in a rival's colour is flagged only because that colour isn't a brand colour, and the finding doesn't name the rival.
- **The brand book marks contrast at the fixed WCAG AA limits,** not the higher ones a company may set in `brandos.toml`; `brandos review` uses the company's.
- **Approving rewrites `core.yaml`,** so comments in that file are lost.
- **Patterns are edited by a person, by hand.** There is no proposal path for them yet; `brandos validate` checks the file.
- **`--as` is self-declared.** Who decided on a submission, and what a freelancer may see, are records before logins exist, not access control. A decider is refused only by what `company.yaml` says.
- **The studio checks structure, not truth.** It requires evidence fields and flags their absence, but it can't tell whether an agent really researched something. Its brand-quality score is the evaluator agent's judgment, not market proof.
- **The sample brand, its rivals, choices, patterns and example images are invented.**

## Roadmap

- [ ] Hosted connector, so Brand OS works on claude.ai and in Claude Desktop
- [ ] Separate UI, advertising and product engines (today they are tags on rules)
- [ ] More automatic checks beyond colour, type and contrast
- [ ] Deeper coverage of typography and logo design

## License

Released under the [MIT License](LICENSE).
