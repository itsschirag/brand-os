# BRIEF: p2-integ

_Type: feature (integrator task, delegated). Date: 2026-12-21. Phase 2 Wave 1 integration gate._

**Spec: `company/specs/spec-phase2-projects.md`** - read "Wave 1 integrated (integrator's gate)" and the mutant lists
in "Wave plan and hard exit criteria". Lanes A, B and C are merged on main.

Build the integrator's permanent mutant gate, like `tests/test_testset_mutants.py`:
- `tests/test_p2_kernel_mutants.py`: copies `brandos/` to a temp folder, plants each of m01-m33 (one line each) into
  the MERGED code (store.py, workflow.py, exceptions.py, references.py, review.py as each mutant needs), runs the
  golden file plus the lane test files against the copy, and asserts each mutant fails at least one test. An
  unchanged copy must pass first. A mutant whose source line no longer exists fails the test (so a refactor must
  update the list). Documented equivalents (if any) are listed with the reason and skipped. Keep it under ~3 min:
  run mutants in parallel and only the test files a mutant can reach.
- `tests/test_p2_integration.py`: for the sample-style main brand and a sub-brand with a project and project
  patterns, `review._sourced(...)` and `Store._sourced_patterns(...)` give equal lists (ids, sources, holders), so
  the two computations of what a project sees cannot drift.

Guides: the architect's mutant generator `/tmp/claude-1000/s/840053561238/scratchpad/w0v3/mut/` and
`run_mutants.sh`, lane A's `/tmp/claude-1000/s/840053561238/scratchpad/lane-a/run_mutants.py`, lane B's and C's
planted-mutant tests in `tests/test_projects_exceptions.py` and `tests/test_projects_review.py`.

## You own
- `tests/test_p2_kernel_mutants.py` (new)
- `tests/test_p2_integration.py` (new)

Everything else is read-only. A mutant that survives is a finding: report it, do not change code to kill it.
Never write under brands/. Keep company/state/adherence.log (commit it). Commit with
`Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Run bash company/run-gates.sh. Report the per-mutant
results (killed by which test), the runtime, and any survivors.
