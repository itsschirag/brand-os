# SPEC: Phase 2 - projects, designers and submissions

_Status: DRAFT Part 1 (CEO, 2026-12-21); Part 2 proposed (architect, 2026-12-21). Source: docs/PLAN.md section 6 (company, brands and projects), section 7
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
  `channels` (list of pattern channel ids; Part 1 correction C-2), `lead` (person id), `team` (person ids), `start` and `due` (dates, optional), `status`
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
- FR-P2-05 Changing a project (status, team, dates, goal) is a person command (`brandos project change`, Part 1
  correction C-6) with typed confirmation of the project id. Each change raises `version` and is appended to the project's own history.

**Submissions**
- FR-P2-06 `brandos submit <brand>/<project> <file>... --pattern ID --by P [--values values.yaml] [--note ...]`
  creates submission `s<n>` in `<brand>/projects/<project>/submissions/s<n>/`. The files are copied in (regular
  files only, no links, at most 20 files and 25 MB each, extensions svg, png, jpg, jpeg, pdf, webp, plain names in
  lower-case extension, Part 1 correction C-3), and each is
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
- FR-P2-11 `brandos submission approve | request-changes | reject <brand>/<project>/s<n> --as P --reason "..."`
  (Part 1 correction C-1: `brandos review <brand>` already exists) records a
  decision on the latest revision. It needs a terminal and the submission path typed in full, like `brandos approve`.
  The reason is required and is stored word for word. `request-changes` may add `--feedback F` (a text file) stored
  with the decision on that revision (Part 1 correction C-5: a revision never changes).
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
- FR-P2-19 An exception may not cover a must-pass rule (`level: must_pass`) or a locked brand value (read as: a locked
  pattern, Part 1 correction C-4, OQ-P2-04); such a request is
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
- `submission approve acme/spring/s1 --as priya` is refused (own work); `--as chirag` with no terminal is refused; with a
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
_Architect pass: 2026-12-21, branch `task/p2-waist`; revised the same day for the audit HALT on 7f70178 (see
"Audit HALT response" below) and again for the second audit of 48dc51b (SHIP-WITH-FIXES, "Second audit
response"). Decisions: `company/adr/ADR-012` to `ADR-024` (proposed). CR:
`company/change-requests/CR-13-p2-waist.md`. Options memo: the appendix at the end of this spec (recommended: option
2, pure rules around a thin kernel)._

### Part 1 corrections (architect; the CEO accepts or rejects each)
- C-1 FR-P2-11: `brandos review` already takes a brand as its first argument (`brandos review acme --pattern ...`),
  so `brandos review approve ...` would read `approve` as a brand. Decisions are `brandos submission approve |
  request-changes | reject | withdraw <brand>/<project>/s<n>`, beside `brandos submission show` (FR-P2-10).
- C-2 FR-P2-01: `channels` are pattern channel ids (Slug, such as `instagram`), so the brief can pick the patterns a
  project uses by channel (FR-P2-04). Free text could not be matched.
- C-3 FR-P2-06: each file is copied in under its own name, which must be a plain name (letters, digits, `.`, `_`,
  `-`, no folder) ending in a lower-case allowed extension, as for logo files. The CLI tells the person to rename.
- C-4 FR-P2-19: an exception covers a rule, not a value; "a locked brand value" is read as a pattern whose `status`
  is `locked` (an exception naming it is refused). OQ-P2-04.
- C-5 FR-P2-11: feedback is stored in the decision entry on the revision (`SubmissionDecision.feedback`, up to 20,000
  characters), because a revision is written once and never changed (BR-P2-02).
- C-6 FR-P2-05: the command is `brandos project change <brand>/<project> --as P --reason R [field options]`.

### Audit HALT response (7f70178)
Each CEO ruling, the change and the test that proves it. `golden` means `tests/test_golden_p2.py` (pending until
the named lanes merge; each was run green against the throwaway kernel, see Wave 0); `waist` means
`tests/test_p2_waist.py` (green now).

| # | Finding | Change | Test |
|---|---|---|---|
| 1 | a revision nobody saw is approved | `Store.decide_submission(..., submission, revision, action, ...)`; refused unless `revision` is the latest; the CLI shows the latest revision and takes `acme/spring/s1/r1` typed (`models.REVISION_REF`); ADR-017 | golden `test_B_a_revision_added_after_the_person_looked_is_never_decided`, `test_the_cli_decision_needs_a_terminal_and_the_typed_path`; waist seam |
| 2 | self-approval through a revision | `workflow.may_act(..., project, revisions)`: a decider who submitted any revision is refused; ADR-017 | golden `test_A_a_decider_who_made_any_revision_may_not_decide_it` |
| 3 | exceptions on must_pass rules or locked patterns | `policy.exception_problem` at add and at every use; `apply_exceptions` and `check_project` take `rules` and `patterns`; `StoredReview.exceptions_not_applied`; `ExceptedFinding.was` is `warning`; ADR-020 | golden `test_a_hand_written_must_pass_exception_is_never_applied`, `test_validate_reports_a_must_pass_exception`, `test_an_exception_stops_applying_when_its_pattern_is_locked`; waist `test_exception_problem`, `test_an_any_pattern_exception_stops_on_a_locked_reviewed_pattern`, BAD `was: error` |
| 4 | golden tests let a wrong kernel through | golden tests that kill m01, m02, m03, m09, m10, m11 (and m04, m05, m06, m12, m13); lane A's exit: every mutant fails a test, kept as `tests/test_p2_kernel_mutants.py` | golden `test_withdraw_by_the_submitter_or_the_lead_only` (m01), `test_a_changed_project_patterns_file_makes_a_decision_stale` (m02), `test_a_stale_decision_is_refused_unless_accepted` (m03, m10), `test_a_paused_project_takes_no_submission` (m09), `test_an_append_keeps_a_hand_formatted_entry_and_its_comment` (m11) |
| 5 | negative space gaps | writer closure under `submit`/`revise`; no dynamic dispatch or process call in `service.py` and `adapters/`; the exact 42 tool names; ADR-023 | waist `test_agent_reachable_store_writers_never_decide` (4 plants), `test_connectors_use_no_dynamic_dispatch_or_processes` (9 plants, the audit's 1, 2, 6 and 8 among them); golden `test_mcp_adds_five_read_tools_and_submit_work`, `test_the_tool_list_before_phase_2_is_pinned` |
| 6 | file safety | realpath of every component, `st_nlink == 1`, `fstat` after `O_NOFOLLOW` open equal to `lstat`; ADR-016, OQ-P2-12, lane A and E exits | golden `test_a_hard_link_a_fifo_or_a_linked_folder_is_refused` |
| 7 | a clone merge makes the brand unreadable | no cross-entry rule in `MemoryIndex`/`ExceptionLog`; loaders return every entry; exceptions use the first per id; memory duplicates fail closed (second audit, item 5); validate errors with a fix; ADR-015 | golden `test_a_clone_merge_duplicate_never_makes_the_brand_unreadable`, `test_validate_reports_clone_merge_duplicates_with_a_fix`; waist GOOD duplicates |
| 8 | references cross projects | `pattern_source` on `MemoryEntry` and `ReferenceRef`; `pick_references(memory, project, pattern, source, company, person=None)`; `review(..., person=)`; ADR-019 | golden `test_D_a_project_pattern_takes_references_only_from_its_own_project`, `test_references_leave_out_projects_the_person_may_not_see` |
| 9 | lanes depend on each other's merge | `policy.py` and `patterns.merge_patterns` built in the waist; wave plan restated so no exit needs another lane's merge; ADR-021 | waist `test_merge_patterns_*`, `test_check_exception`, `test_visible_projects`, lane map |
| 10 | who may manage | `contracts.MANAGE_BY`, `policy.may_manage`; `new_project(created_by)`, `add_exception(added_by)`; no role word in store.py; ADR-024 | waist `test_may_manage_reads_the_table`, `test_store_names_no_role`; golden `test_who_may_create_or_change_a_project` |
| 11 | validate trusts recorded deciders | `checks.check_submission` re-checks own work (error) and role (warning, OQ-P2-15) for every decision | golden `test_validate_rechecks_who_decided` |
| 12 | `not_built` may outlive the waist | lane A removes it | golden `test_the_waist_stub_helper_is_gone` (pending A) |
| 13 | staging inside a record tree | `<company root>/.brandos-tmp/`; `brandos init` ignores it; ADR-016 | golden `test_staging_is_outside_every_record_tree`, `test_init_ignores_the_staging_folder` (pending E) |

### Second audit response (48dc51b, SHIP-WITH-FIXES)

| # | Finding | Change | Test |
|---|---|---|---|
| 1 | deny-lists let plants through | allow-lists: in `service.py` and `adapters/` no `getattr`, `setattr`, `delattr`, `eval`, `exec`, `compile`, `__import__`, `vars`, `globals`, `locals`, `__getattribute__`, `__dict__` outside `DYNAMIC_ALLOWED` keyed by (file, function, statement text), each matched exactly once; imports only from `CONNECTOR_IMPORTS`/`CONNECTOR_FROM`; `os` only for `environ`. The writer closure enters every Store method (any receiver, called or not) and store.py function `submit`/`revise` refer to, except write-free `CLOSURE_READERS`; it refuses log appends and overwrites, record types, dynamic lookups, imports, and any string or f-string part containing "decision" or "memory"; ADR-023 | waist `test_a_planted_dynamic_dispatch_is_caught` (28 plants: all 16 of plant_dyn.py plus the first audit's), `test_a_second_copy_of_an_allowed_lookup_is_caught` (plant_allow.py), `test_a_planted_decision_under_an_agent_writer_is_caught` (14 plants: all 7 of plant_writer.py), `test_the_closure_readers_write_nothing`, `test_the_closure_covers_what_lane_a_will_call`. The three audit scripts, run unchanged, report every plant CAUGHT |
| 2 | the memory repair launders decisions | `SubmissionDecision.decider_role` recorded at decision time; `policy.decision_problem` (built in the waist) used by the repair and by validate; the repair skips any decision it refuses; validate errors on own work, a missing role, or a non-decider role, and warns only on a valid role changed since; ADR-014, ADR-017, OQ-P2-15 | golden `test_F_a_hand_written_self_approval_is_never_repaired_into_memory`, `test_a_decision_records_the_deciders_role`, `test_validate_rechecks_who_decided` (3 cases), `test_validate_only_warns_when_a_valid_deciders_role_changed_since` |
| 3 | sibling mutants | golden tests for m25, m26, m28, m29 | golden `test_m25_...`, `test_m26_...`, `test_m28_...`, `test_m29_...`; fresh mutant run below (Wave 0) |
| 4 | wave plan not provable per lane | each lane's mutants in its exit; the full set plus golden is the integrator's Wave 1 gate in `tests/test_p2_kernel_mutants.py`; C's tests fake the Store readers from their pinned docstrings; ADR-021 | the wave plan below |
| 5 | duplicate memory entries pick a winner | fail closed: `Store.memory` returns every entry, `pick_references` withholds a doubled submission (`contracts.Picked.withheld`, `StoredReview.references_withheld`), validate errors; ADR-015 | golden `test_E_clones_that_decided_differently_give_no_reference`, `test_a_clone_merge_duplicate_never_makes_the_brand_unreadable` |
| 6 | freelancer scope ignores the brand | `policy.visible_projects(company, person, brand, projects)`: freelance and agency see nothing of a brand outside `Person.brands`; `pick_references` takes `brand`; the validate docstring now matches its three cases | waist `test_visible_projects` (sequence G); golden `test_a_freelancer_sees_only_assigned_projects` (beta) |

### Known hazards
- **The brand lock is shared.** Every project write takes the lock of the brand folder that holds the project, the
  same lock `brandos approve` takes. Copying 500 MB under it would block approvals: files are copied and hashed into a
  staging folder under `<company root>/.brandos-tmp/` before the lock and published by one rename under it
  (ADR-016). The staging folder is never inside a record tree, so a killed process leaves nothing git or a reader
  would take for a record; `brandos init` writes `.brandos-tmp/` into `.gitignore` (lane E).
- **File copy safety.** Sources may be links (at the file or any folder above it), hard links, FIFOs (an `open`
  blocks for ever), devices, folders, a file swapped between check and open, files growing while read, or two
  names equal but for case. `_stage_files` requires `realpath == abspath` (no link in any component), an `lstat`
  regular file with `st_nlink == 1`, an `O_NOFOLLOW | O_NONBLOCK` open whose `fstat` dev and inode equal the
  `lstat`'s, reads at most the limit plus one byte, hashes the bytes kept, refuses case-duplicate names, and removes
  the staging folder on any failure. This differs from the rival copier, which follows links (CEO ruling F7): the
  spec says "no links" here.
- **Append-only is a property, not a promise.** The brand's `decisions.yaml` is re-dumped whole on every append.
  Phase 2 logs append text so old bytes stay a prefix (ADR-013), proven for every log model in the waist test.
  A hand edit of an earlier entry is not detected (no hash chain, OQ-P2-13); the check is against accidents.
- **Staleness.** A patterns.yaml `version` is typed by hand; the basis compares file hashes (ADR-018). A sub-brand's
  basis includes its parents' versions and patterns, so a parent approval makes the child's open reviews stale,
  as intended. A project change (team, dates) does too; `--accept-stale` records both bases.
- **Clones and branches.** Ids are per clone (ADR-015): two people submitting from two branches both create `s3`,
  and appends to one log from two branches conflict in a merge. Nothing auto-commits (BR-P2-06). OQ-P2-05.
- **Sub-brands.** A sub-brand's projects live in its own folder, read the resolved brand, take its own lock and its
  own memory (ADR-019); the parent's patterns are seen with their holder; a sub-brand's references never include
  its parent's work.
- **review.py resolves a pattern's references through `Store.pattern_owner`**, which knows brand files only. A
  project pattern's references are paths in the project folder. Found by the Wave 0 acceptance run; lane C changes
  `_pattern` to use `SourcedPattern.source` and `holder`.
- **A pattern id is not unique across projects.** Two projects may each own a `hero`. Memory entries and references
  carry `pattern_source`; a project pattern's references come only from its own project (ADR-019).
- **Exceptions are data a person can write by hand.** Every use re-checks the rule's level and the pattern's lock
  (ADR-020); `validate` reports an exception that may not apply.
- **Clone merges.** git merges two appended entries "keep both" without a conflict. No schema rule spans entries of
  the memory index or an exception log; an exception id counts by its first entry, a doubled memory entry is
  withheld from references, and `validate` reports both (ADR-015).
- **review returns a dict, the store keeps a model.** `StoredReview` (ADR-022) is the persisted shape;
  `record.stored_review` converts; both sides are lane C's. A new review field reaches records only by a models.py CR.
- **The brandos version is not single-sourced.** `importlib.metadata.version("brandos")` reports 0.1.0 in the dev
  venv (stale editable metadata); `VERSION` lives in `adapters/mcp.py`, which the store cannot import (mcp is
  optional). Lane E adds `brandos.__version__ = "0.5.0"` and pins it equal to pyproject, plugin.json and the adapter;
  `Store.basis` reads `brandos.__version__`. Until then lane A records `"0.5.0.dev0"` from a constant in store.py.
- **Projects need company.yaml.** Person ids are checked against it (FR-P2-01), so outside a company repo (the bundled
  `brands/`, a plugin's `.brand-os/brands`) `project new` is refused with the reason. `scaffold.init` puts a
  `.gitkeep` in `projects/`; `Store.projects()` lists folders only.
- **Third severity.** Consumers of `code_findings` (the CLI's review screen, `review_design` callers) meet
  `excepted`; `passed_code_checks` ignores it by construction (only must_pass rules raise errors, and must_pass
  rules cannot be excepted).
- **Clock.** Expiry reads `Store.today()` (UTC); pure functions take `today` as an argument. Tests patch the one
  method; nothing else reads the date.
- **Tool count.** 36 to 42 MCP tools: `tests/test_adapters.py` (lane E) and frozen `tests/test_fixes.py` (lane E files
  a CR, as CR-11 did) pin the count and the set of writers.
- **Stubs and the Phase 0.5 completeness test.** `tests/test_brand_assets.py::test_no_store_method_is_a_stub` fails
  on any `NotImplementedError` named in store.py. The waist's Store stubs therefore return
  `brandos.projects.not_built("lane A: ...")`, which raises it; the test stays green and still guards every Phase
  0.5 method. Lane A's exit removes every call and the helper (golden `test_the_waist_stub_helper_is_gone`).
  Packaging: `brandos.projects` is listed in `pyproject.toml` (`test_every_package_and_script_is_shipped`); the
  architect made that one-line edit, accepted under CR-13 item 5.
- **Worktrees.** The worktree `.venv` is the main venv with an editable install of the main checkout: run pytest via
  `python -m` from the worktree root and set `PYTHONPATH` to the worktree for scripts.

### The narrow waist (landed on `task/p2-waist`)
Modules interact through these three surfaces and nothing else.
1. **Schema** - `brandos/models.py`, section "Phase 2" (ADR-002, CR-13). Vocabularies: `ProjectStatus`,
   `ProjectField`, `SubmissionState`, `SubmissionOutcome`, `MemoryOutcome`, `FINAL_STATES`. Limits:
   `SUBMISSION_FILE_TYPES`, `MAX_SUBMISSION_FILES` (20), `MAX_SUBMISSION_FILE_BYTES` (25 MB), `MAX_EXCEPTION_DAYS`
   (365), `PROJECT_REF`, `SUBMISSION_REF`, `REVISION_REF`, `PatternSource`. Field types: `Sha256`, `SubmissionId`, `RevisionId`, `ExceptionId`,
   `Feedback`. Records (all `schema_version: 1` at file level): `Project`, `ProjectChange`, `ProjectHistory`,
   `SubmittedFile`, `SubmittedValues`, `PatternsRef`, `Basis`, `ExceptedFinding`, `CodeFinding`, `ReferenceRef`,
   `StoredReview`, `Submission`, `Revision`, `SubmissionDecision`, `SubmissionDecisions`, `MemoryEntry`,
   `MemoryIndex`, `RuleException`, `ExceptionEnd`, `ExceptionEntry`, `ExceptionLog`. The brief's "Exception" model is
   `RuleException` (Python's `Exception` is a builtin). Existing models unchanged (pinned).
2. **Contracts** - `brandos/projects/contracts.py` (ADR-017, ADR-021): `Action`, `ACTIONS`, `STATES`,
   `TRANSITIONS` (the state machine as data), `START_STATE`, `OUTCOMES`, `DECIDING_ACTIONS`, `PERSON_ACTIONS`,
   `DECIDER_ROLES`, `WITHDRAW_BY`, `SUBMIT_BY`, `MANAGE_BY` (ADR-024), `STALE_FIELDS`, `MEMORY_OUTCOMES`,
   `MOST_REFERENCES`, `MOST_DISCOURAGED`, `SOURCES`; DTOs `SourcedPattern`, `Applied`, `SubmissionSummary`,
   `Staleness`. Built in the waist (integrator, frozen; lanes consume them, CEO ruling 9):
   - `policy`: `person_of(company, person)`, `may_manage(company, person, act, project=None)`,
     `exception_problem(exception, rules, patterns, pattern=None) -> str | None`, `check_exception(exception, rules,
     patterns, company, today)`, `visible_projects(company, person, brand, projects)`,
     `decision_problem(company, decision, submission, revisions, project) -> str | None`.
   - `patterns`: `merge_patterns(brand, project, project_id, core, rule_ids)`.
   Pure-function seams (stubs, signatures pinned by `tests/test_p2_waist.py::test_p2_seam_signatures`):
   - `workflow` (A): `state_of(revisions, decisions)`, `after(state, action)`, `may_submit(company, person, project)`,
     `may_act(company, person, action, submission, project, revisions)`, `stale(reviewed, current) -> Staleness`,
     `next_id(taken, prefix)`.
   - `exceptions` (B): `active_exceptions(entries, today)`, `apply_exceptions(findings, entries, pattern, today,
     rules, patterns) -> Applied`.
   - `checks` (B): `check_project(project, history, exceptions, company, today, rules, patterns)`,
     `check_submission(submission, revisions, decisions, hashes, company, project)` (CR-14), `check_memory(entries, decisions)`.
   - `references` (C): `pick_references(memory, brand, project, pattern, source, company, person=None) -> Picked`.
   - `record` (C): `stored_review(result) -> StoredReview`.
   - `brief` (C): `brief_md(core, lineage, project, patterns, work)`, `brief_html(...)` same arguments.
3. **Kernel** - `brandos/store.py` (ADR-006, ADR-013, ADR-014, ADR-016, ADR-017, ADR-018): the only writer.
   Readers: `today()`, `project(brand, project)`, `project_history`, `project_patterns`, `exception_log`,
   `submissions(brand, project)`, `submission(brand, project, submission)`, `revisions`, `submission_decisions`,
   `revision_files(brand, project, submission, revision)`, `file_hashes(...)`, `memory(brand)`, `basis(brand,
   project)`. Agent-reachable writers: `submit(brand, project, files, pattern, submitted_by, review, values, note)`,
   `revise(brand, project, submission, files, submitted_by, review, values, note)`. Person-only writers:
   `new_project(brand, project, created_by, login, reason)`, `change_project(brand, project, update, changed_by,
   login, reason)`, `decide_submission(brand, project, submission, revision, action, decided_by, login, reason,
   feedback, accept_stale)`, `add_exception(brand, project, rule, owner, reason, until, pattern, added_by, login)`,
   `end_exception(brand, project, exception, ended_by, login, reason)`. Private writers (lane A names them exactly
   so): `_append_entry` (ADR-013), `_stage_files` (ADR-016). `submit`, `revise` and every store-private method under
   them name no person-only method and no decision or memory record (waist test). Extension points, so a new
   feature never edits the kernel: a new submission action is a `TRANSITIONS` entry (CR); a new who-may rule is a
   `DECIDER_ROLES`, `WITHDRAW_BY`, `SUBMIT_BY` or `MANAGE_BY` entry read by `workflow.may_act` or
   `policy.may_manage`; a new picker is a `references` function; a new validate check is a `checks` function; a new
   connector calls `service.py`.

**Connector contract (lane E; the golden test pins its slice).**
Service (`brandos/service.py`; every result about one brand carries `brand`, `version`, `lineage`):
`project_list(store, brand, as_person=None)`, `project_view(store, brand, project, as_person=None)`,
`brief_view(store, brand, project, as_person=None)` (`brief` markdown), `brief_page(store, brand, project,
as_person=None) -> str` (HTML), `submission_list(store, brand, project=None, state=None, by=None, as_person=None)`,
`submission_view(store, brand, project, submission, as_person=None)`, `submission_made(store, brand, project, files,
pattern, submitted_by, values, note, revise, cli)` (review with the project and `person=submitted_by`,
`record.stored_review`, then
`Store.submit` or `Store.revise`; returns the submission, revision, state, review and `next_step` naming `brandos
submission approve|request-changes|reject <brand>/<project>/s<n> --as P --reason ...`). `as_person` falls back to
`BRANDOS_AS` (BR-P2-07). No service function names a person-only store method.
MCP (read-only unless marked): `list_projects(brand, as_person?)`, `get_project(brand, project, as_person?)`,
`get_brief(brand, project, as_person?)`, `list_submissions(brand, project?, state?, by?, as_person?)`,
`get_submission(brand, project, submission, as_person?)`, `submit_work(brand, project, files, pattern, by, values?,
note?, revise?)` (WRITE: a submission or revision only), and `review_design(..., project?)` (trailing optional). 42
tools.
CLI (`--format md|json` on reads): `brandos project new <brand> <project> --name N --lead P [--assign P ...] [--goal
G] [--channel C ...] [--start D] [--due D] [--reason R]` (person), `project list <brand> [--as P]`, `project show
<brand>/<project> [--as P]`, `project brief <brand>/<project> [--as P] [--out F] [--force]`, `project change
<brand>/<project> --as P --reason R [--name] [--goal] [--channel ...] [--lead] [--assign ...] [--unassign ...]
[--start] [--due] [--status]` (person); `brandos submit <brand>/<project> FILE... --pattern ID --by P [--values F]
[--note N] [--revise s<n>]` (no terminal needed: an agent may run it, as `submit_work`); `brandos submissions
<brand>[/<project>] [--state S] [--by P] [--as P]`; `brandos submission show <brand>/<project>/s<n>`; `brandos
submission approve | request-changes | reject <brand>/<project>/s<n> --as P --reason R [--feedback F]
[--accept-stale]` and `submission withdraw <brand>/<project>/s<n> --as P --reason R` (person: a terminal; the CLI
shows the latest revision, its files and review, and the person types that revision's full path,
`<brand>/<project>/s<n>/r<k>`, which is passed to the kernel as `revision`; ADR-017); `brandos exception add
<brand>/<project> --rule ID --owner P --as P --reason R --until DATE [--pattern ID]` and `exception end
<brand>/<project> <e-id> --as P --reason R` (person: typed project path), `exception list <brand>/<project>`.
`brandos project new` takes `--as P` (the creator, `MANAGE_BY`). `validate` and `migrate` cover the new files
(FR-P2-20, FR-P2-21).

### Ownership map
Directory-disjoint by construction (file-disjoint inside `brandos/projects/`, assigned per file and pinned by
`test_every_projects_module_has_a_lane`). Anything unlisted is read-only to every lane. Each lane keeps
`brandos/projects/MODULE.md` notes through its report (the integrator merges them).

| Lane | Wave | Owns (writes) | Reads only (shared) | FRs |
|---|---|---|---|---|
| A kernel | 1 | `brandos/store.py`, `brandos/projects/workflow.py`, `tests/test_projects_store.py`, `tests/test_projects_workflow.py`, `tests/test_p2_kernel_mutants.py` (new) | waist; `inherit.py`, `config.py`, `layout.py`, `checks.py` | FR-P2-01, 02 (store), 05, 06, 07 (basis), 08, 09, 11 (store), 12, 13, 15, 17 (store), 21 (store side); BR-P2-01, 02, 05 |
| B rules | 1 | `brandos/projects/exceptions.py`, `checks.py`; `tests/test_projects_exceptions.py`, `tests/test_projects_checks.py` (new) | waist (`policy` included); `rules/*.yaml` (levels) | FR-P2-17, 18, 19, 20 (checks); BR-P2-04, 07 |
| C review and brief | 1 | `brandos/review.py`, `brandos/projects/references.py`, `record.py`, `brief.py`; `tests/test_projects_review.py`, `tests/test_projects_brief.py` (new) | waist (`policy`, `patterns` included); `checks.py`, `builder/book.py` (escaping pattern) | FR-P2-03, 04 (content), 07 (review), 16, 18 (in review); BR-P2-03, 04, 05 |
| E surface | 2 | `brandos/service.py`, `brandos/cli.py`, `brandos/adapters/mcp.py`, `brandos/adapters/MODULE.md`, `brandos/__init__.py`, `brandos/scaffold.py` (the `.gitignore` line only), `pyproject.toml`, `scripts/brandos-mcp`, `.claude-plugin/**` (CR), `tests/test_adapters.py`, `tests/test_cli.py`, `tests/test_cli_projects.py` (new), `tests/test_fixes.py` (CR), `skills/projects/**` (new), `docs/**` except `docs/PLAN.md`, `CHANGELOG.md`, `README.md`, a new "Projects and submissions" section of `AGENTS.md` | everything above | FR-P2-02, 04, 05, 10, 11, 14, 17 (CLI and MCP sides), 20, 21 (commands); BR-P2-01, 06, 07 |
| CEO / integrator | - | `brandos/models.py`, `brandos/projects/__init__.py`, `brandos/projects/contracts.py`, `brandos/projects/policy.py`, `brandos/projects/patterns.py`, `brandos/projects/MODULE.md`, `tests/test_p2_waist.py`, `tests/test_golden_p2.py`, `tests/conftest.py`, `company/**`, `docs/PLAN.md`, `CLAUDE.md`, the rest of `AGENTS.md`, `agents/**`, `studio/agents.yaml` | - | - |
| Nobody (read-only) | - | `brands/**` (owner only), `rules/**`, `art/**`, `builder/**`, `studio/*.yaml`, `testset/**` (Phase 1 lane), `brandos/{checks,color,art,config,inherit,layout,home,errors,server}.py`, `brandos/scaffold.py` but E's one line, `brandos/builder/**`, `brandos/studio/**`, every other existing test | - | BR-P2-04 |

Seams each lane guarantees upstream (and may assume downstream only from the waist):
- A guarantees: every Phase 2 file is written under the holding brand's lock with `_write`, `_write_new`,
  `_append_entry` or `_stage_files`; logs keep old bytes as a prefix; revision and submission files are written once;
  every pair outside `TRANSITIONS` is refused before any byte changes; `may_act`, `may_submit` and
  `policy.may_manage` run in the kernel under the lock; a decision names the latest revision or is refused;
  `submit`/`revise` refuse a review whose `pattern` or `basis` is not current; a decision appends before its memory
  entry (with `pattern_source`) and a missing memory entry is appended before the next decision; readers return
  records sorted by number, and `memory` returns every entry; no link is followed below the brand
  folder or in a submitted path; staging is under `.brandos-tmp/`; no stub and no `not_built` is left.
- B guarantees: `apply_exceptions` returns as many findings as it got, in order, none dropped, re-labelling only
  covered warnings, never applying an exception `policy.exception_problem` refuses (it lists it in `not_applied`);
  every validate finding names the file and the record id, and duplicates and recorded deciders are re-checked.
- C guarantees: `review(store, brand, ..., project=None, person=None)` keeps today's output byte for byte when
  `project` is None; with a project it adds `basis`, `references`, `discouraged`, `expired_exceptions`,
  `exceptions_not_applied`, `project`, sees project patterns through `patterns.merge_patterns` (references resolved
  in the project folder), applies exceptions through `exceptions.apply_exceptions`, and picks references by source
  and the person's access; `stored_review(review(...))` always validates; `brief_html` is self-contained and
  escapes every brand string.
- E guarantees: every adapter calls `service.py` only; no tool reaches a person-only operation; names and parameters
  as in the connector contract; person commands need a terminal and the typed path or id; `submit` works without a
  terminal; versions agree at 0.5.0.

Dependencies: A, B and C depend only on the waist and run in parallel. No lane's code calls another lane's module:
A calls `workflow` (its own), `policy` and `patterns` (waist); C calls B's `apply_exceptions` only through the
pinned seam, and C's exit tests stand in a function with its documented behaviour. Each lane proves its exit on its
own branch with its own tests; golden tests that compose lanes carry the lanes they need and lose their marker at
integration, never as a lane's exit. E needs A, B and C merged.

### Wave plan and hard exit criteria
Every criterion is green on `main` (the CEO's ladder on integrated main) before the next wave's leads spawn.

**Wave 0 - the waist (architect; this branch).**
- W0-1 `tests/test_p2_waist.py` green (237 tests): existing models keep their fields; every Phase 2 record
  round-trips (clone-merge duplicates included) and refuses 47 bad inputs; the append-only prefix property for
  all four log models; the transition table is the schema's vocabulary, final states have no outgoing pair
  (generated complement), every state is reachable and every non-final state can end, revisions only from open and
  changes-requested; 43 seam signatures; every `brandos/projects/` file has an owner; `policy` and
  `merge_patterns` behave as documented; `MANAGE_BY` names only roles and the lead and store.py names no role;
  negative space, all allow-lists: no MCP tool reaches a Phase 2 person-only method (call graph, a planted decision
  goes red), no tool is named like a person operation, only store.py and cli.py name the five person-only methods
  (three plants), the writer closure of `submit`/`revise` never decides (14 plants, a lane-A coverage check, a
  write-free proof of its readers), `service.py` and `adapters/` hold no dynamic lookup, process call or unlisted
  import (28 plants and a second copy of the allowed lookup), no projects module writes a file, names a mutator or
  reaches a connector, projects modules import only the allow-table (13 plants), models.py does no I/O.
- W0-2 the existing tests pass unchanged.
- W0-3 `tests/test_golden_p2.py` collected: 74 tests `@pending`, 2 passing (the fixture; the pinned pre-Phase-2
  tool list).
- W0-4 gates green on this branch: tests, models, agents-sync, no-mcp, single-writer, seams, trace-p0, golden-p0,
  trace-bb, golden-bb.
- W0-5 ADR-012 to ADR-024 accepted by the CEO; CR-13 approved and its registry delta applied.
- **Wave 0 acceptance (kernel sufficiency), re-run after the second audit, after the last edit to the golden
  file:** a throwaway kernel written only against the waist (store methods with the ADR-014 repair through
  `policy.decision_problem`, `workflow`, `active_exceptions`/`apply_exceptions`, `pick_references`, `stored_review`
  and a `review(project=, person=)` wrapper over the real `policy` and `merge_patterns`; about 350 lines,
  monkeypatched in, not committed) passes every golden test that needs no lane-E surface (60 of the 74 pending with
  `--runxfail`). It fails only the 14 that need `service.py`, the CLI, `validate`, the MCP tools, `scaffold`'s
  `.gitignore`, or lane A's removal of `not_built`. Then 33 mutants of that kernel were run against the final golden
  file: m01-m16 (first audit), m17-m24 (first HALT rulings), m25-m31 (second audit), m32 (the repair trusts every
  decision) and m33 (no `decider_role` recorded). Result: 31 of 33 fail at least one golden test that passes on the unmutated
  kernel, each with the test written for it (m01, m02, m03, m09, m10, m11, m25, m26, m28, m29, m32 and m33 among
  them; m27 and m21 by sequence E and the clone-merge test). Survivors: m07 (lexical ids, needs ten submissions)
  and m08 (no lock in a decision, needs a concurrency harness); both are lane A's exit and the integrator's
  mutant gate.

**Wave 1 - lanes A, B, C in parallel.** Each lane proves its exit on its own branch, with its own tests, against
the waist only. Golden tests are integration evidence, never a lane's exit criterion. Each lane's exit includes
the mutants of its own code, each failing at least one of that lane's own tests: kernel mutants (m01-m12, m15-m17,
m21-m26, m30-m33) are A's, `active_exceptions`/`apply_exceptions` mutants (m20, m28, m29) are B's, review and
reference mutants (m13, m14, m18, m19, m27) are C's.
- A exits when: `tests/test_projects_store.py` proves, on a main brand and a sub-brand: every reader on a missing,
  linked or id-mismatched record raises BrandError naming the file; `memory` and `exception_log` return every entry,
  duplicates included, without raising; `new_project` refuses a creator outside
  `MANAGE_BY["create-project"]`, unknown people, an existing id and a company without company.yaml;
  `change_project` refuses a person who is neither the lead nor a decider, raises the version by one, appends the
  change with the whole record, refuses an update that sets nothing new and a field outside `ProjectField`;
  project.yaml differing from the last history entry is reported, not trusted; `submit` and `revise` refuse a
  paused or done project, a symlinked file, a file under a symlinked folder, a hard link (`st_nlink` 2), a FIFO
  (returns within 1 s), a device, a folder, a file swapped between `lstat` and open (patch `os.open` to swap the
  path once; refused on the dev/inode compare), a 25 MB + 1 byte file, a 21st file, a bad extension, a
  case-duplicate name, a review of another pattern and a review whose basis is no longer current, each leaving
  `brands/` byte-identical and `.brandos-tmp/` empty; staging is under `<company root>/.brandos-tmp/` and the
  publish is one directory rename from there; a file that grows while read is refused at the limit; the recorded
  sha256 is of the stored bytes; ids s1..s10 sort by number; the lock is not held while copying (a concurrent
  `approve` on the same brand completes while a submit's copy is paused); `decide_submission` refuses a revision
  that is not the latest and a decider who made any revision, records `decider_role`, appends before memory (the
  entry carries `pattern_source`), and a crash between the two (patch `_append_entry` to raise on the memory index
  once) is repaired by the next decision with one memory entry, while a hand-written decision that
  `policy.decision_problem` refuses is never repaired; `add_exception` and `end_exception` refuse a person outside
  `MANAGE_BY` and an exception `policy.check_exception` refuses; every log keeps its old bytes as a prefix after
  each write, a hand-formatted entry with a comment included. `tests/test_projects_workflow.py` covers each function
  against the table (generated complement included). Lane A's tests plant each of A's mutants into the real kernel
  and each fails at least one of them. The single-writer gate is green with
  `_append_entry` and `_stage_files` in `STORE_WRITERS` (CR-13 item 4). No Store method calls
  `brandos.projects.not_built`, store.py no longer imports it, and the helper is deleted.
- B exits when: `tests/test_projects_exceptions.py` proves: `active_exceptions` uses the first entry for an id, drops
  ended ones, splits active and expired on `today`; `apply_exceptions` keeps order and count, re-labels only covered
  warnings (and only the named pattern when set), never an error, reports an expired match, and never applies an
  exception on a must_pass rule, an unknown rule, or a locked or unknown pattern (named or reviewed), listing
  "exception e<n> not applied: <why>"; on 200 generated finding lists, the output's rules and messages equal the
  input's. `tests/test_projects_checks.py`: each validate finding of FR-P2-20 on a planted record (unknown person,
  missing file, hash mismatch, memory entry without submission, final decision without memory entry, expired
  exception, an exception that may not apply, a duplicate memory entry and a duplicate exception id each with the
  fix, an end without its exception, a decision by the submitter or by any revision's submitter (error), a decision by
  a person whose role today is not a decider (warning, OQ-P2-15), a decision on a revision that was not the latest
  at its date, a decision with no `decider_role` or a non-decider role (error, through `policy.decision_problem`),
  a doubled memory entry whose references are withheld). B reads the transition table from `contracts`, never from
  `workflow`. B's tests plant m20, m28 and m29 into `exceptions.py` and each fails one of them.
- C exits when: `tests/test_projects_review.py` proves `review(...)` without a project returns exactly today's output
  for the existing review test cases (byte-equal JSON); with a project it sees brand plus project patterns with
  sources (through `merge_patterns`), resolves a project pattern's references in the project folder, refuses a
  clash, passes findings, entries, rules and merged patterns to `exceptions.apply_exceptions` and stores what it
  returns (tested with a stand-in that follows the seam's docstring, so B's merge is not needed), lists references
  by ADR-019 (same source and pattern, a project pattern's only from its project, same project first, newest first,
  5 and 3 limits, a parent's memory never, a freelancer's hidden projects never), and carries the basis;
  `stored_review` validates on 50 generated reviews and refuses one without a project or pattern. C's tests stand in
  for every Store reader it calls (`memory`, `exception_log`, `project_patterns`, `basis`, `company`, `rules`) with
  fakes written from the readers' pinned docstrings (`memory` returns duplicates; `exception_log` every entry), and
  for `apply_exceptions` with a fake from its docstring, so neither A's nor B's merge is needed. `pick_references`
  withholds a doubled submission and fills `references_withheld`; a freelancer sees nothing of a brand outside
  `Person.brands`. C's tests plant m13, m14, m18, m19 and m27 and each fails one of them.
  `tests/test_projects_brief.py`: the brief names goal, channels, strategy, voice, colours, fonts, art, the patterns
  by channel (all when none), their examples and approved project work; `brief_html` has no `://` except the SVG
  namespace, no `<script`, `<link`, `@import`, and escapes a hostile brand name and project goal.
- Wave 1 integrated (integrator's gate): with A, B and C on main, every golden test not needing E passes and loses
  its marker (61: the 60 above plus `test_the_waist_stub_helper_is_gone`); `tests/test_p2_kernel_mutants.py`
  (integrator-owned, like `tests/test_testset_mutants.py`) plants the full set m01-m33 into the merged code and
  each fails at least one test of the golden file or a lane's tests; full ladder green; the CEO applies CR-13 item 4.

**Wave 2 - lane E.**
- E exits when: the MCP server serves exactly the 42 tools of the golden `ALL_TOOLS` set, with parameters as in the
  connector contract; only `propose_change`, `propose_changes`, `submit_work` and the studio writers are WRITE;
  `tests/test_p2_waist.py` negative space still green with the new tools (no dynamic dispatch in `service.py` or
  `adapters/`); every new result about one brand carries `brand`, `version`, `lineage`; `tests/test_cli_projects.py`
  proves every command in the connector contract, that person commands exit 2 without a terminal and change
  nothing without the typed path (for a decision, the latest revision's full path; a stale or earlier revision path
  is refused), that `submit` works without a terminal, that `--as`/`BRANDOS_AS` for a freelancer hides other
  projects in `project list`, `submissions`, the brief and the references of a review, that `brief --out` has
  `book --out`'s refusals, that `validate` prints the Phase 2 findings and exits 1 on an error, and that `migrate`
  lists the new files as current; `submit_work` refuses a file outside the server's working folder by realpath
  (a linked folder, a hard link, a FIFO and a file swapped during the copy included; OQ-P2-12); `brandos init`
  writes `.gitignore` with `.brandos-tmp/`; versions agree at 0.5.0 (`brandos.__version__`, pyproject, adapter,
  plugin.json via CR); docs, the `skills/projects/SKILL.md` skill and the AGENTS.md section exist and
  `tests/test_docs.py` passes. E runs on main after Wave 1, so the golden E tests also pass on its branch.
- Wave 2 integrated (program done): no `@pending` marker left in `tests/test_golden_p2.py`; `trace-p2` and
  `golden-p2` wired and green; full ladder green; CHANGELOG 0.5.0.

### Gate ladder (proposed `company/gates.config` entries)
Wave 0 merge adds no gate: `tests` runs `test_p2_waist.py` and `test_golden_p2.py`; `single-writer`, `no-mcp` and
`seams` already cover `brandos/projects/`. Wire these at Wave 2 exit (red until then by design: today `trace-p2`
names every FR-P2 and BR-P2 id without a source and test reference as an orphan):
```json
{"name": "trace-p2", "command": "python3 .claude/hooks/trace_check.py --spec company/specs/spec-phase2-projects.md", "blocking": true},
{"name": "golden-p2", "command": "! grep -q '^@pending' tests/test_golden_p2.py", "blocking": true}
```
When the spec moves to `company/specs/shipped/`, the CEO updates the `trace-p2` path (as for trace-p0 and trace-bb).
Negative-space tests (generated complements of allow-tables), in `tests/test_p2_waist.py`: no MCP tool reaches a
person-only or deciding method; no tool name carries a person-operation word; the five person-only names appear only
in store.py and cli.py; `submit`, `revise` and the store-private code under them name no person-only method and no
decision or memory record; `service.py` and `adapters/` hold no dynamic lookup or process call beyond the one-entry
`DYNAMIC_ALLOWED` table; store.py names no role; projects modules write nothing, name no mutator, import only the
allow-table; the final states have no outgoing pair. Every check has planted violations that must go red. In
`tests/test_golden_p2.py` (integrator-owned): every (state, action) pair outside `TRANSITIONS` is refused by the
real kernel with no byte changed; the MCP tool set equals `ALL_TOOLS` exactly. Lane A adds
`tests/test_p2_kernel_mutants.py` to the `tests` gate: a mutant that survives is a red gate. The golden path is the composition test; lanes
extend it through their reports and the CEO merges.

### Frozen-surface registry (delta; CEO applies via CR-13)
Add now: `brandos/projects/contracts.py`, `brandos/projects/policy.py`, `brandos/projects/patterns.py`,
`tests/test_p2_waist.py`, `tests/test_golden_p2.py`,
`brands/*/projects/**`, `brands/*/memory/**` (exact JSON in CR-13). Existing entries stay, including
`brandos/models.py` and `brandos/store.py` (lane A changes store.py under CR-13; it stays frozen after Wave 1). At
Wave 1 exit: `company/checks/single_writer.py` gains `_append_entry` and `_stage_files` (CR-13 item 4).

### CRs
- CR-13 (`company/change-requests/CR-13-p2-waist.md`): models.py additions, store.py stubs, registry delta,
  single-writer names at Wave 1 exit.
- Lane E files before its first commit there: a CR for `tests/test_fixes.py` (tool count 42, `submit_work` a writer,
  as CR-11) and one for `.claude-plugin/plugin.json` 0.5.0 (as CR-8).
- Lanes A, B and C touch no frozen surface beyond CR-13. A lane that needs a waist change files a CR and waits.

### Open questions
Owner policy (fallbacks stand unless vetoed): OQ-P2-01, OQ-P2-02, OQ-P2-03 as in Part 1, and:
- OQ-P2-09 Who may change a project (FR-P2-05)? Fallback: the project lead or a person whose role is in
  `DECIDER_ROLES`; recorded with `--as`. // OQ-P2-09 assumption
- OQ-P2-14 Who may create a project and add or end an exception (FR-P2-02, FR-P2-17)? Fallback: a person whose role
  is in `DECIDER_ROLES` (`contracts.MANAGE_BY`, ADR-024). // OQ-P2-14 assumption
- OQ-P2-15 A decider whose role later changes in company.yaml: does `validate` fail on their earlier decisions?
  Fallback: each decision records `decider_role` at decision time. An error when the decider made the submission or
  any revision, is not in company.yaml, recorded no role, or recorded a role that is not a decider role; a warning
  only when the recorded role was a decider role and today's role is not. // OQ-P2-15 assumption
Structural (architect's recommendation; the CEO decides):
- OQ-P2-04 "A locked brand value" in FR-P2-19. Fallback: a pattern with `status: locked`; an exception may name a
  pattern only when it is not locked. // OQ-P2-04 assumption
- OQ-P2-05 Two clones submitting at once take the same `s<n>` and conflict on log appends at merge. Fallback: keep
  `s<n>` (the spec's ids); docs say "submit and decide from one up-to-date clone, pull first"; validate reports a
  folder whose record id differs from its name. A later phase may add a per-person prefix. // OQ-P2-05 assumption
- OQ-P2-06 Are the brandos version and rule-set hash part of staleness? Fallback: recorded, not compared; an upgrade
  never blocks open decisions. // OQ-P2-06 assumption
- OQ-P2-07 Does a sub-brand's review list its parent's approved work? Fallback: no; own memory only. // OQ-P2-07
  assumption
- OQ-P2-08 May a decider approve or reject a submission in changes-requested without a new revision? Fallback: no;
  decisions only from open; withdraw and revise from both. // OQ-P2-08 assumption
- OQ-P2-10 Submitting to a paused or done project. Fallback: refused; only active projects take submissions.
  // OQ-P2-10 assumption
- OQ-P2-11 Which brand patterns the brief lists. Fallback: the project's own, plus brand patterns whose channels
  meet the project's channels; all brand patterns when the project lists none. // OQ-P2-11 assumption
- OQ-P2-12 Which files `submit_work` may copy. Fallback: only files whose realpath is inside the MCP server's
  working folder (the project folder), so an agent cannot copy an arbitrary file from the machine into the brand
  repo; for every source, from any caller, the store also requires no link in any path component, `st_nlink == 1`,
  and an `O_NOFOLLOW` open whose `fstat` dev and inode equal the `lstat`'s (ADR-016), which stops a hard link or a
  swapped file from carrying an outside file in. The CLI takes any path a person names, with the same store
  checks. // OQ-P2-12 assumption
- OQ-P2-13 Tamper evidence for append-only logs (a hash chain). Fallback: deferred to Phase 10 (logins); BR-P2-01
  guards against accidents only. // OQ-P2-13 assumption

### Appendix - Options memo: where Phase 2's rules and writes live
_Engagement: p2-waist. Author: architect. Date: 2026-12-21. Lenses: constraint variation (the lock and clones),
inversion (a store that knows nothing of projects), extreme scaling (10x submissions, 500 MB revisions)._

**The question.** Where do the Phase 2 state machine, rules and file writes live, so that three lanes build at once
and Phase 3 (AI review), Phase 4 (similar-look search) and Phase 10 (logins) extend it without editing it?

| # | Option | Reasoning (why it could win) | Production risks | Trade-offs |
|---|---|---|---|---|
| 1 | Grow the kernel: every Phase 2 rule and write as `Store` methods in store.py, as change sets were (ADR-008) | One file to read; the precedent; every rule enforced at the lowest layer | store.py goes from 1,429 to about 2,600 lines; failures in policy and I/O tangle; only one lane can work; 10x: fine | Simple to see, serial to build; every later phase edits the frozen kernel |
| 2 | Pure rules, thin kernel: records in models.py, the state machine as data in a frozen contracts module, policy in pure `brandos/projects/` modules (one lane per file), store.py does lock, append, copy and calls the guards | Three lanes in parallel on disjoint files; policy testable without disk; Phase 3 and 4 swap a pure function; the builder proved the shape (ADR-011) | The store imports `workflow` (lane A's own) and the waist's `policy` and `patterns`, so a bug there is a kernel bug; the review dict and the stored model must move together (ADR-022); 10x: logs and folders scale, the lock is held only for a rename | More files and seams; the contracts module must be right first (the Wave 0 acceptance tested it) |
| 3 | Project journal (event-sourced): one append-only `journal.yaml` per project holding every event (created, changed, submitted, revised, decided, exception added or ended); all state folded at read time; the store has one generic `append_event` and one `copy_files` | Inversion: the kernel knows nothing of projects; append-only by construction; one writer to audit; trivial resume | One file per project grows without bound and is read whole for every view; every submission in a project contends on one file and one git merge point; the spec's `project.yaml` and `memory/index.yaml` become derived caches; a fold bug misreports every state; 10x: reads O(n) per call | Elegant audit trail; poor git diffs; the spec's file layout would need a CR |

| # | Value | Prod risk | Build cost | Op cost | Reversible | Verdict |
|---|---|---|---|---|---|---|
| 1 | medium | medium | high (serial) | low | low (kernel grows) | rejected |
| 2 | high | low | medium | low | high (swap functions) | **recommended** |
| 3 | medium | high | medium | medium | low (format) | rejected |

**Recommendation: option 2, pure rules around a thin kernel.** It keeps one writer and one lock (ADR-006) while
moving policy into small pure modules three lanes build in parallel; the transition table is data, so the kernel's
check is generic and its negative space is generated. It costs a frozen contracts module and a review-to-record
seam (ADR-022); the risk to watch is the kernel calling lane code, mitigated by giving `workflow.py` to the kernel's
own lane.

**Strongest rejected option:** #3, the project journal. Its append-only guarantee is the cleanest, but one file per
project is a merge and contention point and turns the spec's records into caches. If append-only evidence (OQ-P2-13)
becomes a requirement, reopen this memo: the per-file logs of option 2 can gain a hash chain without changing the
layout.

**Decisions that are yours:** OQ-P2-01, OQ-P2-02, OQ-P2-03 (Part 1) and OQ-P2-09 (who may change a project).

> Proceeding on option 2 unless you object. No action needed to approve.
