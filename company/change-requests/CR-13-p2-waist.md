# CR-13: p2-waist

_Requesting agent/task: architect / p2-waist. Date: 2026-12-21._
_Status: APPROVED (CEO, 2026-12-21, after audits of 7f70178 HALT, 48dc51b SHIP-WITH-FIXES, fixes in 64f9445 verified)_

## Frozen surface affected
- `brandos/models.py` (registry entry `brandos/models.py`): additive Phase 2 shapes.
- `brandos/store.py` (registry entry `brandos/store.py`): Phase 2 seam signatures as stubs that raise
  `NotImplementedError`; no existing method, helper or behaviour changes.
- `company/frozen-surfaces.json` (registry delta below; the CEO applies it, the architect does not edit it).
- `company/checks/single_writer.py` (proposed for Wave 1 exit, applied by the CEO; see item 4).

## Why (cite the requirement)
FR-P2-01 (Project), FR-P2-05 (project history), FR-P2-06 to FR-P2-09 (Submission, Revision, file records, states),
FR-P2-07 and BR-P2-05 (the versions a review and a decision were made against), FR-P2-11 to FR-P2-13
(SubmissionDecision, who may decide, staleness), FR-P2-15 and FR-P2-16 (MemoryEntry, references), FR-P2-17 to
FR-P2-19 (exceptions), FR-P2-21 (`schema_version: 1` on every new format), BR-P2-02 (store.py the only writer,
append-only). ADR-002 (one schema), ADR-006 (single writer), ADR-012 to ADR-023 (proposed with this CR).

## Exact proposed change
1. `brandos/models.py`, additive only (diff on `task/p2-waist`, section "Phase 2"):
   - vocabularies and limits: `ProjectStatus`, `ProjectField`, `SubmissionState`, `SubmissionOutcome`,
     `FINAL_STATES`, `MemoryOutcome`, `SUBMISSION_FILE_TYPES`, `MAX_SUBMISSION_FILES` (20),
     `MAX_SUBMISSION_FILE_BYTES` (25 MB), `MAX_EXCEPTION_DAYS` (365), `PROJECT_REF`, `SUBMISSION_REF`,
     `REVISION_REF` (the typed confirmation `acme/spring/s1/r1`), `PatternSource` (`brand` or `project`).
   - field types: `Sha256`, `SubmissionId` (`s<n>`), `RevisionId` (`r<k>`), `ExceptionId` (`e<n>`), `Feedback`.
   - records: `Project`, `ProjectChange`, `ProjectHistory`, `SubmittedFile`, `SubmittedValues`, `PatternsRef`,
     `Basis`, `ExceptedFinding`, `CodeFinding`, `ReferenceRef`, `StoredReview`, `Submission`, `Revision`,
     `SubmissionDecision`, `SubmissionDecisions`, `MemoryEntry`, `MemoryIndex`, `RuleException`, `ExceptionEnd`,
     `ExceptionEntry`, `ExceptionLog`.
   After the audit HALT on 7f70178: `ExceptedFinding.was` is `warning` only; `StoredReview.exceptions_not_applied`;
   `MemoryEntry.pattern_source` and `ReferenceRef.pattern_source`; `RuleException.added_by` is a person id and
   `RuleException.login` records the terminal; `MemoryIndex` and `ExceptionLog` carry no rule across entries, so a
   clone merge's duplicate loads (ADR-015).
   `Finding`, `Proposal`, `Decision`, `Pattern`, `Patterns`, `Person`, `Company`, `Core`, `SubBrand` and every other
   existing class, field and validator are unchanged (pinned by `tests/test_p2_waist.py`).
2. `brandos/store.py`, additive only: one import block extension and a new section "Phase 2" at the end of `Store`
   with these public methods, each a stub returning `not_built("lane A: ...")` (imported from `brandos.projects`,
   which raises `NotImplementedError`; store.py itself names no `NotImplementedError`, so the Phase 0.5 test
   `test_no_store_method_is_a_stub` keeps guarding the existing methods; lane A removes every call):
   readers `project`, `project_history`, `project_patterns`, `exception_log`, `submissions`, `submission`,
   `revisions`, `submission_decisions`, `revision_files`, `file_hashes`, `memory`, `basis`;
   the agent-reachable writers `submit`, `revise`; the person-only writers `new_project`, `change_project`,
   `decide_submission`, `add_exception`, `end_exception`. After the audit: `decide_submission` takes `revision`
   (after `submission`), `new_project` takes `created_by`, `add_exception` takes `added_by` (ADR-017, ADR-024).
   Signatures are pinned by
   `tests/test_p2_waist.py::test_p2_seam_signatures`. `Store.projects()` (Phase 0) is unchanged.
3. `company/frozen-surfaces.json`: append to `surfaces[]` now:
```json
    {
      "pattern": "brandos/projects/contracts.py",
      "why": "Phase 2 contract: the submission transition table, decider roles, staleness fields and the DTOs every lane returns and every adapter reads (ADR-017, ADR-021). Integrator-owned."
    },
    {
      "pattern": "brandos/projects/policy.py",
      "why": "Phase 2 policy built in the waist: who may manage projects and exceptions, when an exception may apply, what a freelancer may see (ADR-020, ADR-021, ADR-024). Lanes consume it; integrator-owned."
    },
    {
      "pattern": "brandos/projects/patterns.py",
      "why": "Phase 2 pattern merge built in the waist: a project adds patterns, never overrides one (FR-P2-03, ADR-021). Lanes consume it; integrator-owned."
    },
    {
      "pattern": "tests/test_p2_waist.py",
      "why": "Phase 2 narrow-waist contract: schema, append-only format, transition table, seam signatures, negative space. Integrator-owned."
    },
    {
      "pattern": "tests/test_golden_p2.py",
      "why": "Integrator-owned golden path for projects and submissions; only the CEO merges changes (GATES.md composition rule)."
    },
    {
      "pattern": "brands/*/projects/**",
      "why": "Projects, project history, exceptions, submissions, revisions and submission decisions: written only by store.py under the brand lock, append-only (ADR-012, ADR-013, BR-P2-02)."
    },
    {
      "pattern": "brands/*/memory/**",
      "why": "The memory index of final decisions: append-only, written only by store.py inside a decision (ADR-013, FR-P2-15)."
    }
```
   The existing `brandos/models.py` and `brandos/store.py` entries stay. Project `patterns.yaml` files fall under
   `brands/*/projects/**`: a person writes them, as the brand's patterns.yaml.
4. Proposed for Wave 1 exit (the CEO applies it when lane A merges, not now): in `company/checks/single_writer.py`,
   add the two module-level writers ADR-013 and ADR-016 name to the set flagged on any receiver outside store.py:
```diff
-STORE_WRITERS = {"_write", "_write_new", "_tmp", "_locked", "_snapshot", "_append_decision"}
+STORE_WRITERS = {"_write", "_write_new", "_tmp", "_locked", "_snapshot", "_append_decision", "_append_entry",
+                 "_stage_files"}
```
   `ALLOW` is unchanged: no module but store.py gains a write idiom in Phase 2.

5. Not frozen, outside the waist brief's paths, needed for an existing test to stay green: `pyproject.toml` lists
   the new package `brandos.projects` (`tests/test_adapters.py::test_every_package_and_script_is_shipped`).

6. Not frozen, lane E's at its exit: `brandos/scaffold.py` writes `.gitignore` with `.brandos-tmp/` (ADR-016).

## Audit HALT on 7f70178: the rulings this CR now carries
| Ruling | Change in this CR | Test |
|---|---|---|
| 1 revision nobody saw | `decide_submission(..., revision, ...)`, `REVISION_REF`, CLI typed path | golden `test_B_...`, `test_the_cli_decision_needs_a_terminal_and_the_typed_path` |
| 2 self-approval via a revision | `may_act(..., revisions)` | golden `test_A_...` |
| 3 exceptions | `was: warning`, `exceptions_not_applied`, `apply_exceptions`/`check_project` take rules and patterns | golden must-pass and locked-later tests; waist `test_exception_problem` |
| 4 mutants | golden tests for m01-m06, m09-m12; lane A exit owns all | throwaway kernel run (spec Part 2, Wave 0) |
| 5 negative space | writer closure, dynamic-dispatch check, exact tool set | waist `test_agent_reachable_store_writers_never_decide`, `test_connectors_use_no_dynamic_dispatch_or_processes`; golden `test_mcp_adds_five_read_tools_and_submit_work` |
| 6 file safety | ADR-016 steps 1-5 | golden `test_a_hard_link_a_fifo_or_a_linked_folder_is_refused` |
| 7 clone merges | loaders return every entry; exception ids by first entry; memory duplicates withheld; validate reports | golden clone-merge tests |
| 8 references | `pattern_source`; `pick_references(..., source, company, person)` | golden `test_D_...`, access test |
| 9 lane dependencies | `policy.py`, `patterns.merge_patterns` built | waist policy and merge tests |
| 10 who may | `contracts.MANAGE_BY`, `policy.may_manage`, `new_project(created_by)` | waist `test_may_manage_reads_the_table`, `test_store_names_no_role`; golden `test_who_may_create_or_change_a_project` |
| 11 validate | `check_submission` re-checks deciders | golden `test_validate_rechecks_who_decided` |
| 12 not_built | lane A removes it | golden `test_the_waist_stub_helper_is_gone` |
| 13 staging | `<company root>/.brandos-tmp/` | golden `test_staging_is_outside_every_record_tree`, `test_init_ignores_the_staging_folder` |

## Second audit of 48dc51b (SHIP-WITH-FIXES): what this CR now also carries
- `brandos/models.py`: `SubmissionDecision.decider_role` (a `Role`, written by the kernel at decision time; optional
  only so a hand-written entry loads), `StoredReview.references_withheld`.
- `brandos/store.py` (docstrings only, stubs unchanged): `memory` returns every entry; `decide_submission` records
  `decider_role` and repairs memory only for decisions `policy.decision_problem` passes.
- `brandos/projects/policy.py` (frozen, built in the waist): `visible_projects(company, person, brand, projects)`
  scoped by `Person.brands`; new `decision_problem`. `contracts.Picked`; `pick_references` takes `brand` and
  returns `Picked`.
- Tests: negative space rewritten as allow-lists; golden sequences E and F and the m25, m26, m28, m29 killers. The
  item-by-item table is in spec Part 2, "Second audit response".

## Blast radius
- Readers of `models.py`: every module; the change is additive, so no existing import or dump changes. Old records
  are untouched (no field added to an existing model).
- `store.py`: lane A (kernel) owns it in Wave 1 and replaces every stub. Lanes B and C call only the pure modules in
  `brandos/projects/` and the readers; lane E calls `service.py`, which calls the store. Nobody else edits store.py.
- Gates that re-run: tests (`test_p2_waist.py` new, `test_golden_p2.py` new and pending), models, single-writer
  (the stubs write nothing), no-mcp, seams. `tests/test_bb_waist.py` negative space covers the new methods as they
  are named (its private-method check reads Store from source).

## Owner sign-off needed?
No. Additive schema for new files only; no existing record changes bytes; no money, auth or production schema.

## Workaround if rejected
Lanes cannot start in parallel: lane A would define the shapes and seams in Wave 1 while B and C wait, which turns
the program into one serial lane.

---
_CEO decision and remarks:_
