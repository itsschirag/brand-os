# CR-13: p2-waist

_Requesting agent/task: architect / p2-waist. Date: 2026-12-21._
_Status: PROPOSED_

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
     `MAX_SUBMISSION_FILE_BYTES` (25 MB), `MAX_EXCEPTION_DAYS` (365), `PROJECT_REF`, `SUBMISSION_REF`.
   - field types: `Sha256`, `SubmissionId` (`s<n>`), `RevisionId` (`r<k>`), `ExceptionId` (`e<n>`), `Feedback`.
   - records: `Project`, `ProjectChange`, `ProjectHistory`, `SubmittedFile`, `SubmittedValues`, `PatternsRef`,
     `Basis`, `ExceptedFinding`, `CodeFinding`, `ReferenceRef`, `StoredReview`, `Submission`, `Revision`,
     `SubmissionDecision`, `SubmissionDecisions`, `MemoryEntry`, `MemoryIndex`, `RuleException`, `ExceptionEnd`,
     `ExceptionEntry`, `ExceptionLog`.
   `Finding`, `Proposal`, `Decision`, `Pattern`, `Patterns`, `Person`, `Company`, `Core`, `SubBrand` and every other
   existing class, field and validator are unchanged (pinned by `tests/test_p2_waist.py`).
2. `brandos/store.py`, additive only: one import block extension and a new section "Phase 2" at the end of `Store`
   with these public methods, each a stub returning `not_built("lane A: ...")` (imported from `brandos.projects`,
   which raises `NotImplementedError`; store.py itself names no `NotImplementedError`, so the Phase 0.5 test
   `test_no_store_method_is_a_stub` keeps guarding the existing methods; lane A removes every call):
   readers `project`, `project_history`, `project_patterns`, `exception_log`, `submissions`, `submission`,
   `revisions`, `submission_decisions`, `revision_files`, `file_hashes`, `memory`, `basis`;
   the agent-reachable writers `submit`, `revise`; the person-only writers `new_project`, `change_project`,
   `decide_submission`, `add_exception`, `end_exception`. Signatures are pinned by
   `tests/test_p2_waist.py::test_p2_seam_signatures`. `Store.projects()` (Phase 0) is unchanged.
3. `company/frozen-surfaces.json`: append to `surfaces[]` now:
```json
    {
      "pattern": "brandos/projects/contracts.py",
      "why": "Phase 2 contract: the submission transition table, decider roles, staleness fields and the DTOs every lane returns and every adapter reads (ADR-017, ADR-021). Integrator-owned."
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
