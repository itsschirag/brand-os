# SPEC: Phase 2 - projects, designers and submissions

_Status: DRAFT Part 1 (CEO, 2026-12-21). Source: docs/PLAN.md section 6 (company, brands and projects), section 7
(people and designers), Phase 2 items 16-21. Part 2 (waist, ownership map, waves) is the architect's._

## Part 1 - Product requirements

### Problem
Brand OS can build a brand and review a design, but a review is forgotten as soon as it is printed. There is no
project to group work, no record of who made a design, who decided on it and why, no revision history, and no store
of approved work for later reviews to compare against. A small team cannot use it day to day.

### Goal
A company can open projects under a brand, assign people, accept submissions of design work, review them, and have a
person approve, ask for changes or reject each one with a reason. Every decision is kept with who, when, why and which
brand, pattern and project versions it was made against. Approved work becomes a reference for later reviews.
Nothing in this phase lets an agent decide, and nothing scores a design.

### Functional requirements

**Projects**
- FR-P2-01 A project lives in `<brand>/projects/<project-id>/project.yaml`: `schema_version`, `id`, `name`, `goal`,
  `channels` (list of lines), `lead` (person id), `team` (person ids), `start` and `due` (dates, optional), `status`
  (`active`, `paused`, `done`), `version` (int, raised on every change). Person ids must exist in `company.yaml`.
- FR-P2-02 `brandos project new <brand> <project-id> --name N --lead P [--assign P ...] [--goal ...]` creates it
  through `store.py`. `brandos project list <brand>` and `brandos project show <brand>/<project>` read it. A project
  under a sub-brand works the same way and reads the resolved (inherited) brand.
- FR-P2-03 A project may have its own `patterns.yaml` with extra patterns, same schema as the brand's. A project
  pattern whose id equals a brand pattern id is refused: projects add, never override (PLAN section 6 rule 1).
  `get_patterns` and `review` with a project see brand patterns plus project patterns, each marked with its source.
- FR-P2-04 `brandos project brief <brand>/<project> [--as P] [--out F]` writes the designer brief (PLAN section 7
  step 2): goal, channels, strategy, voice, colours, fonts, art direction, the patterns the project uses, approved and
  discouraged examples, and approved project work so far. Markdown by default; one offline HTML file with `--out`,
  with the same refusals as `brandos book --out` (no path in the brands folder, no link, no folder, no overwrite
  without `--force`).
- FR-P2-05 Changing a project (status, team, dates, goal) is a person command with typed confirmation of the project
  id. Each change raises `version` and is appended to the project's own history.

**Submissions**
- FR-P2-06 `brandos submit <brand>/<project> <file>... --pattern ID --by P [--values values.yaml] [--note ...]`
  creates submission `s<n>` in `<brand>/projects/<project>/submissions/s<n>/`. The files are copied in (regular
  files only, no links, at most 20 files and 25 MB each, extensions svg, png, jpg, jpeg, pdf, webp), and each is
  recorded with its sha256. `--by` must be a person on the project team or its lead.
- FR-P2-07 On submit, Brand OS runs `review` with the given values and the project's patterns, and stores the result
  with the revision. The stored record names: brand id, brand `version`, patterns version, project version, pattern
  id, brandos version, rule set hash. A review never approves anything.
- FR-P2-08 `brandos submit --revise s<n> ...` adds revision `r<k>` to an open submission: new files, new values, new
  stored review. Earlier revisions are never changed or removed.
- FR-P2-09 Submission states: `open` (waiting for a decision), `changes-requested`, `approved`, `rejected`,
  `withdrawn`. A revision is allowed in `open` and `changes-requested` and moves it back to `open`. `approved`,
  `rejected` and `withdrawn` are final.
- FR-P2-10 `brandos submissions <brand>[/<project>] [--state S] [--by P]` lists them; `brandos submission show
  <brand>/<project>/s<n>` shows every revision, its review findings, and every decision with its reason.

**Decisions on submissions (person only)**
- FR-P2-11 `brandos review approve | request-changes | reject <brand>/<project>/s<n> --as P --reason "..."` records a
  decision on the latest revision. It needs a terminal and the submission path typed in full, like `brandos approve`.
  The reason is required and is stored word for word. `request-changes` may add `--feedback F` (a text file) stored
  with the revision.
- FR-P2-12 Who may decide: a person whose role is `founder`, `creative-director` or `brand-manager` in
  `company.yaml`, and who is not the submitter of that submission. Anyone else is refused with the reason.
  `withdraw` is allowed to the submitter or the project lead.
- FR-P2-13 A decision is refused if the brand, patterns or project changed since the latest revision's review, unless
  `--accept-stale` is given; the decision then records both the reviewed and the current versions.
- FR-P2-14 No MCP tool and no `service` function reachable from MCP can decide, withdraw, change a project, or add an
  exception. MCP gains read tools (`list_projects`, `get_project`, `get_brief`, `list_submissions`,
  `get_submission`) and one write tool, `submit_work`, which creates a submission or revision exactly like the CLI.

**Memory**
- FR-P2-15 Every final decision (approved or rejected) adds an entry to `<brand>/memory/index.yaml`: submission path,
  revision, pattern, project, submitter, decider, decision, reason, date, the versions from FR-P2-07, and file hashes.
  The submission's files stay where they are; memory points to them.
- FR-P2-16 `review` (and `review_design`) with a project and pattern lists up to 5 approved submissions as references:
  same project and pattern first, then same brand and pattern, newest first, each with its decision reason. Rejected
  work of the same pattern is listed as discouraged, at most 3. Picking by similar look is Phase 4.

**Exceptions**
- FR-P2-17 `brandos exception add <brand>/<project> --rule ID --owner P --reason "..." --until DATE [--pattern ID]`
  is a person command with typed confirmation. It is stored in `<brand>/projects/<project>/exceptions.yaml` with the
  date added. `--until` is required and at most 365 days ahead. `brandos exception list` and `exception end` exist.
- FR-P2-18 In a review inside that project (and pattern, if set), a code finding for an excepted rule keeps its rule,
  message and value but its severity becomes `excepted`, with the exception's owner, reason and expiry shown. It never
  disappears and it does not fail `passed_code_checks`. An expired exception is ignored and reported as expired.
- FR-P2-19 An exception may not cover a must-pass rule (`level: must_pass`) or a locked brand value; such a request is
  refused with the reason.

**Checks**
- FR-P2-20 `brandos validate` also checks projects, submissions, memory and exceptions: unknown people, missing
  files, hash mismatches, a memory entry with no submission, an expired exception (warning).
- FR-P2-21 Formats are versioned (`schema_version: 1`) and `brandos migrate` knows them.

### Business rules
- BR-P2-01 Only a person decides on a submission, by typing in their own terminal (AGENTS.md). The check is against
  accidents, not fraud: before logins (Phase 10) `--as` is self-declared, and the docs say so.
- BR-P2-02 All new files are written only by `store.py`, under the brand lock. Submissions, decisions, memory and
  history are append-only; nothing rewrites a past revision, decision or memory entry.
- BR-P2-03 No score anywhere: reviews give findings; decisions give a reason.
- BR-P2-04 Projects never change the brand: no project file can set brand values, override a brand pattern, or lower
  a brand rule except by an exception under FR-P2-17..19.
- BR-P2-05 Every review and decision records the versions it used (PLAN "What never changes").
- BR-P2-06 Brand data stays in the company's repository: nothing is uploaded, nothing auto-commits.
- BR-P2-07 Freelance and agency access limits are recorded (`projects:` in company.yaml) and applied to what
  `list`, `brief` and the MCP read tools show when `--as` or `BRANDOS_AS` names such a person. Real enforcement needs
  logins (Phase 10); the docs say so.

### Acceptance (binary, examples)
- In a temp company: `project new acme spring --lead chirag --assign priya`, then `submit acme/spring poster.svg
  --pattern social-post --by priya` gives `s1` with a stored review naming the brand, patterns and project versions.
- `review approve acme/spring/s1 --as priya` is refused (own work); `--as chirag` with no terminal is refused; with a
  terminal and the typed path it records the decision and adds a memory entry.
- A second submission's review lists `s1` as an approved reference with its reason.
- Revising `s1` after approval is refused. Revising after `request-changes` adds `r2`; `r1` bytes are unchanged.
- A project pattern named like a brand pattern is refused.
- An exception on a must-pass rule is refused; one on a warning-level rule turns that finding into `excepted`, and
  after its date it is ignored and reported expired.
- No MCP tool can decide, withdraw, change a project or add an exception (protection test lists them).
- `brandos validate` flags an edited submission file by hash.

### Scope
In: projects, project patterns, briefs, submissions with revisions, decisions, memory index, references by pattern,
exceptions, validate and migrate, MCP read tools plus `submit_work`, docs, CHANGELOG, version 0.5.0.
Out: AI judging (Phase 3), similar-look search (Phase 4), pattern proposals (Phase 6), Figma submit (Phase 9),
logins and real access control (Phase 10), email.

### Open questions (with fallbacks; owner may veto)
- OQ-P2-01 Can a founder approve their own submission (one-person company)? Fallback: no; the decider must differ
  from the submitter, and a one-person company submits `--by` someone recorded as the maker. Owner may relax this
  with a `brandos.toml` setting later.
- OQ-P2-02 Exceptions on must-pass rules: refused (FR-P2-19). Owner may veto.
- OQ-P2-03 Where approved files live: they stay in the submission folder; memory points to them. Large binary files
  in git are the company's choice (docs suggest Git LFS).

## Part 2 - Build readiness
_To be written by the architect: hazards, the narrow waist (models, store writers, service seams), ownership map,
wave plan with exit criteria, gate ladder, frozen-surface delta and CRs._
