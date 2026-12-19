# Brand OS: Complete Plan

_The owner's plan, saved 2026-12-19. Section 10 is kept up to date with what is on `main`._

## 1. What Brand OS is

An open-source brand governance system that a company installs and runs itself.
It holds the company's brand, helps build it from scratch, checks new design work against it
and against past approved work, and records every decision.
People, designers, agencies and AI agents can work on one brand without it drifting.

It does not replace design tools. Designers still work in Figma, Canva or code.
Brand OS tells them what the brand is, checks what they made, and remembers what was approved.

One sentence:
Brand OS is where a company's brand is defined, every new design is checked against it and
against past approved work, and every decision is recorded, while people stay in charge of
every approval.

---

## 2. Is MCP required?

No. The value is in the brand data, the rules, the checks and the review. MCP is only one way
for an AI agent to reach those.

Decision: make MCP optional rather than deleting it.
- Core works with no MCP: `pip install brandos`
- MCP is an add-on: `pip install brandos[mcp]`
- Deleting it would break the Claude Code plugin and the agent workflow in AGENTS.md.

---

## 3. The core idea: program and brand data are separate

- The program (`brand-os`) is installed like any tool: code, 169 built-in rules, checks, review.
- The brand lives in the company's own git repository: brands, patterns, approved work,
  projects, people, decisions and settings.

A company never edits the program. It edits its own brand repo and upgrades the program
like any other dependency.

```text
acme-brand/                          <- one repository per company
├── brandos.toml                     <- settings: rules on/off, thresholds, AI reviewer
├── company.yaml                     <- company name, people, roles
├── rules/                           <- company's own extra rules, shared by all brands
├── .github/workflows/brand.yml      <- checks run on every change
├── CODEOWNERS                       <- who must approve changes to brand files
│
└── brands/
    ├── acme/                        <- the main brand
    │   ├── core.yaml                <- strategy, name, voice, colours, type, logo, art
    │   ├── patterns.yaml            <- how the brand looks per recurring job
    │   ├── references/              <- approved and discouraged examples
    │   ├── rivals/                      <- competitors' real work, collected for comparison
    │   │   └── rival-x/                 <- rival.yaml (who, source, date) and their examples
    │   ├── logo/                    <- approved logo files and versions
    │   ├── decisions.yaml
    │   ├── history/
    │   ├── proposals/
    │   ├── memory/                  <- approved and rejected work, who decided and why
    │   └── projects/
    │       ├── website-redesign/
    │       │   ├── project.yaml     <- goal, channels, team, dates, status
    │       │   ├── patterns.yaml    <- extra patterns for this project (optional)
    │       │   └── submissions/     <- work sent for review in this project
    │       ├── spring-campaign-2027/
    │       └── mobile-app/
    │
    └── acme-kids/                   <- a sub-brand
        ├── core.yaml                <- extends: acme (inherits, changes a few things)
        └── projects/
            └── back-to-school/
```

---

## 4. Three ways a company can use it

1. Use the whole thing:
   `brandos init acme` creates the repo above with a starter brand, CI and docs.
2. Add it to what they already have, using only the parts they want:
   the Python library, the command line in their pipeline, the HTTP API, or MCP for AI agents.
3. Run it for a team: a Docker image they host themselves, with the API and later a dashboard.

---

## 5. Layers

| Layer | What it is | Required? |
|---|---|---|
| Core library | Models, store, checks, patterns, review. No network, no AI. | Yes |
| Command line | For people and CI: init, validate, submit, review, approve, reject, migrate | Yes |
| AI reviewer | Judges AI-marked rules. Choices: none, Claude API, other (set in brandos.toml) | Optional |
| HTTP API | The same functions over REST | Optional |
| MCP connector | The same functions for AI agents | Optional |
| Figma connector | Review frames, post comments, sync variables | Optional |
| Dashboard | Accounts, review queue, visual memory, brand health | Optional (hosted) |

Every connector calls the same core functions, so a check behaves the same everywhere.

---

## 6. Company, brands and projects

| Level | Holds | Who changes it |
|---|---|---|
| Company | Settings, extra rules, people and roles | Admin |
| Brand | Strategy, name, voice, colours, type, logo, art, patterns, approved work | Brand manager; locked items need the founder or creative director |
| Project | Goal, channels, assigned people, deadlines, submissions, optional extra patterns | Project lead |

Rules:
1. Projects inherit from their brand. They can add patterns but cannot override the brand.
2. Sub-brands inherit from the main brand (`extends: acme`) and change only what differs.
   Changes to the main brand flow down unless the sub-brand deliberately set something else.
3. Every submission records company, brand, project, pattern and brand version.
   "Similar approved work" searches the same project first, then the brand, then the company.
4. Agencies and freelancers can be limited to their assigned projects.
5. Reports work per project, per brand, or for the whole company.
6. Exceptions: a project may loosen a brand rule only with a person's approval,
   a recorded owner, reason, scope and expiry date.

Commands:
```text
brandos project new acme spring-campaign-2027 --assign priya
brandos project list acme
brandos brand new acme-kids --extends acme
brandos submit acme/spring-campaign-2027 poster.svg --pattern event-poster --by priya
```

---

## 7. People and designers

```yaml
# company.yaml
people:
  - id: chirag
    name: Chirag
    role: founder
  - id: priya
    name: Priya
    role: designer
    type: freelance          # in-house, freelance or agency
    brands: [acme]
    projects: [logo-and-identity]
```

| Role | Can do | Can't do |
|---|---|---|
| Founder / creative director | Approve brand changes and final designs | - |
| Brand manager | Edit patterns, review work, propose brand changes | Approve locked items alone |
| Designer (in-house) | See the whole brand, submit work, propose changes with reasons | Approve own work or change the brand |
| Freelancer / agency | See the brand and only assigned projects, submit work | See other projects, approve anything |
| AI agent | Read the brand, draft, review, propose | Approve anything |

Designer flow:
1. The designer is assigned a project.
2. Brand OS gives them a brief: strategy, voice, colours, fonts, art direction, patterns, examples.
3. They design in their own tool and submit.
4. Brand OS runs code checks and the AI review, and writes findings (no score).
5. A person approves, asks for changes or rejects, with feedback stored on the submission.
6. Approved work goes into visual memory and becomes a reference for later reviews.

Before logins exist: the designer works through the git repo, or the founder sends the brief
and submits the designer's files for them. With the hosted version: their own login,
invited by email, with per-project access, and submission straight from Figma.

---

## 8. Brand Builder: building a brand from nothing

For a new company. A guided step-by-step process, built like the existing art dialogue.
Every choice is recorded with propose_change and approved by a person.

1. Strategy: questions about customer, problem, rivals and promise.
   Drafts audience, positioning and promise.
2. Name: generates options and checks them against the naming rules.
   Flags that trademark and domain checks must be done by a person.
3. Voice: drafts a voice guide (tone, words to use and avoid, example lines) and checks it.
4. Colours: suggests palettes that pass contrast and colour-blind checks and stay clear of rivals.
5. Fonts: suggests readable pairs that fit the voice, with licence notes.
6. Art direction: the existing art dialogue (84 mediums, 88 styles).
7. Logo brief: written for a designer or AI tool. The chosen logo files are stored in the brand
   and checked for clear space, minimum size and colour versions.
8. First patterns: social post, website hero, business card.
9. Brand book: export everything as a web page or PDF for the team and freelancers.

Limits:
- Trademark, domain and font licence checks need people or a lawyer.
- A lasting logo usually needs a designer to refine it. Brand OS writes the brief and checks the result.

---

## 8b. Competitors: is the work on par, and is it distinct?

Brand OS today compares with rivals only by lead colour (`open-color-space`). Rules such as
`study-rivals-first` ask a person to put the work next to rivals, but nothing holds the rivals' work.

1. Rival reference sets: each competitor gets a folder in `rivals/` with `rival.yaml` (name, lead colour,
   site, positioning in their words) and collected examples: ads, home pages, posts, packaging. Each example
   records its source link, the date it was seen and who added it. A person adds them.
2. Side-by-side review: the AI reviewer puts new work next to the closest rival examples and reports findings
   with evidence, in two directions:
   - Distinct: could this be mistaken for a rival's work (layout, palette, type, wording, art)?
   - On par: does a rival do something basic better (offer in the headline, clear next step, readable type)?
   No score. A person decides.
3. Rival search: the similar-work search covers rival examples as well as approved work.
4. Recognition test for people: show the work unbranded next to rival work and record who people think it is.
5. Limits: rival examples are evidence, never templates. Nothing is copied from them, and they are kept for
   internal review only. "Better than the competition" still needs real people and the approving person.

---

## 9. What makes it maintainable

1. Settings, not code edits (brandos.toml): rules on/off, thresholds, AI reviewer.
2. Company's own rules in their own rules/ folder. Built-in rules stay untouched.
3. Company's own checks as plug-ins, without forking.
4. Versioned file formats, upgraded with `brandos migrate`. Semantic versioning and a changelog.
5. Git as the record: history, blame and rollback. Approval by typed confirmation,
   by a CODEOWNERS-approved pull request, or both.
6. CI included: every pull request runs validate and review.
7. Storage behind an interface: files by default, a database later.
8. MIT licence: companies can clone, change and run it internally.

---

## 10. Already built (on `main`)

Phase 0 is complete (0.3.0, unreleased): optional MCP, company repo, brandos.toml, company.yaml, company rules,
sub-brands, projects folder, `init`, `brand new`, `review`, `validate`, `migrate`, and the Phase 0 docs.


- Brand core with locked / flexible items, proposals, human-only approval, history
- 169 rules (103 design, 54 psychology, 12 art) with evidence levels and rated conflicts
- Checks: contrast, colour-blind confusion, distance from rivals, unapproved and retired values
- Art dialogue and catalogue
- Patterns: tasks, channels, sizes, colour and font subset, must / free / avoid,
  approved and discouraged examples, key rules
- get_patterns, check_pattern, review_design (findings, rules to judge, references,
  how to report; no score, approves nothing)
- The studio: specialist agents that create, review, challenge and evaluate brand work
- 24 MCP tools, 460 passing tests

---

## 11. Build plan, in order

### Phase 0: Foundation (do now)
1. Split code into core and connectors; MCP becomes an optional add-on.
2. Company level: brandos.toml and company.yaml (people and roles).
3. Layout for multiple brands, sub-brands (extends:) and projects.
4. Load the company's own rules alongside the built-in ones.
5. `brandos init <id>`: creates a full company brand repo with CI, CODEOWNERS and README.
6. `brandos review`: works without MCP, prints Markdown or JSON.
7. File format versions and `brandos migrate`.
8. Save this plan as docs/PLAN.md.
9. Docs: "Use the whole thing", "Add to your stack", "Upgrade".

### Phase 0.5: Brand Builder
10. Strategy, name, voice, colour and font dialogues with checks.
10a. Rivals in the strategy step: name each rival, its lead colour, site and positioning, and start its
     reference set in `rivals/` (section 8b). Colours and naming are checked against them.
11. Logo brief, logo storage and logo checks.
12. Starter patterns and brand book export.

### Phase 1: Test set
13. Sample designs: two different on-brand posts, unapproved font, approved colour misused,
    off-brand agency campaign, new but excellent direction, two approved designs that differ on purpose,
    a design that looks like a rival's, and one that is weaker than a rival on a basic (no offer, no next step).
14. Expected result for each.
15. A script that runs the review on each and compares the results.

### Phase 2: Projects, designers and submissions
16. `brandos project new / list`, project.yaml, project patterns.
17. `brandos submit --by`, submissions stored per project.
18. `brandos review approve | request-changes | reject` with typed confirmation and reason.
19. Approved work goes into memory with who, when, why and which version.
20. Revision history and stored feedback.
21. Exceptions with owner, reason, scope and expiry.

### Phase 3: AI reviewer (optional, no MCP needed)
22. Judges AI-marked rules, configured in brandos.toml.
23. Compares work with approved and discouraged examples.
24. Findings with severity, rule or example, evidence, suggested fix and confidence. No score.
25. A new direction that breaks no must is flagged as a possible new pattern, not an error.
25a. Side-by-side with the closest rival examples: findings for "could be mistaken for a rival" and
     "a rival does this basic better", each with the rival example as evidence (section 8b).

### Phase 4: Similar-work search
26. Image fingerprints of approved work with a small local model.
27. Reviews pull in the 3 to 5 closest approved designs: project, then brand, then company.
27a. The same search over rival examples, so reviews pull in the closest rival work too.

### Phase 5: Specialist reviewers
28. Rule checker, art director, independent critic.
29. Each judges on its own first; disagreements are kept and shown.

### Phase 6: Pattern changes through approval
30. Proposals can change patterns.
31. When the brand changes, list patterns and stored work that use old values.

### Phase 7: Better automatic checks
32. Approved colour pairs, sizes, spacing, type hierarchy.
33. Values read straight from SVG or Figma exports.

### Phase 8: HTTP API and Docker image

### Phase 9: Figma
34. Review frames, post findings as comments, sync variables, submit from Figma.

### Phase 10: Hosted teams
35. Logins, email invites, roles, per-project access for agencies and freelancers.
36. Audit log.
37. Dashboard: assignments, review queue, visual memory, brand health.

### Phase 11: Brand intelligence
38. Trends: first-time approval rate, revision rounds, repeated mistakes by project and team.
39. Patterns that keep getting approved, suggested as new patterns. A person approves them.
40. Drift: teams or projects moving away from approved work.
41. Rival watch: when a rival's new work moves close to yours, flag it for a person.

---

## 12. What you will have at each stage

| After | What you can use |
|---|---|
| Phase 0 to 0.5 | A tool a new company can clone to build its brand step by step and keep it in git |
| Phase 1 to 2 | Projects, designers, submissions and recorded approvals. Useful for a small team |
| Phase 3 to 5 | AI design review against past approved work, with explained findings |
| Phase 6 to 9 | A full system for a design team: Figma, API, self-hosting |
| Phase 10 to 11 | A product for agencies and larger companies: logins, dashboard, brand trends |

---

## 13. What never changes

- Only a person approves brand changes and design decisions.
- Every review records which brand, project and pattern versions it used.
- AI gives findings with evidence, never a final verdict or a single score.
- Rival work is evidence for comparison, never a template to copy.
- A company's brand data stays in its own repository, under its own control.
