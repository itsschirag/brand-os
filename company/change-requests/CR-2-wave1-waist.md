# CR-2: wave1-waist

_Requesting agent/task: architect / wave1-waist. Date: 2026-12-19._
_Status: APPROVED_

## Frozen surface affected
- `brandos/models.py` (registry entry `brandos/models.py`)
- `company/frozen-surfaces.json` (registry delta below; the CEO applies it, the architect does not edit it)

## Why (cite the requirement)
FR-P0-03, FR-P0-05 (Config, Company, Person, Role models), FR-P0-08, FR-P0-09, FR-P0-10 (SubBrand, BrandRef,
`Core.extends`, STATUS_ORDER, MAX_EXTENDS_DEPTH), FR-P0-14 (SCHEMA_VERSION), BR-P0-03, BR-P0-04; spec Part 2
"Frozen surfaces touched"; ADR-002, ADR-004, ADR-006.

## Exact proposed change
1. `brandos/models.py`, additive only (diff on `task/wave1-waist`):
   - constants `SCHEMA_VERSION = 1`, `STATUS_ORDER`, `MAX_EXTENDS_DEPTH = 3`;
   - `Core.extends: Slug | None = Field(default=None, exclude=True)` - never dumped, so existing files and
     approvals write exactly what they wrote before;
   - new classes `SubBrand`, `BrandRef`, `ContrastLimits`, `Thresholds`, `RuleSettings`, `Reviewer`, `Config`,
     `Person`, `Company`; new literals `Role`, `PersonType`.
   No existing field, validator or class is removed or renamed.
2. `company/frozen-surfaces.json`: append to `surfaces[]`:
```json
    {
      "pattern": "brandos/errors.py",
      "why": "BrandError, raised by every core module and re-exported by brandos.store; a rename breaks every lane (ADR-001)."
    },
    {
      "pattern": "tests/test_waist.py",
      "why": "Wave 1 narrow-waist contract: schema, seam signatures, negative space. Integrator-owned; lanes change it only by CR."
    },
    {
      "pattern": "tests/test_golden_phase0.py",
      "why": "Integrator-owned golden path for Phase 0; only the CEO merges changes (GATES.md composition rule)."
    },
    {
      "pattern": "tests/test_brandos.py",
      "why": "BR-P0-03: existing tests pass unchanged through Wave 1."
    },
    {
      "pattern": "tests/test_fixes.py",
      "why": "BR-P0-03: existing tests pass unchanged through Wave 1."
    },
    {
      "pattern": "tests/test_studio.py",
      "why": "BR-P0-03: existing tests pass unchanged through Wave 1."
    },
    {
      "pattern": "company/checks/no_mcp_import.py",
      "why": "Gate for the core/adapter wall (FR-P0-01/02, ADR-001); editing it moves the wall."
    },
    {
      "pattern": "company/checks/single_writer.py",
      "why": "Gate and allow-table for the single writer (BR-P0-04, ADR-006); editing it moves the wall."
    }
```
3. Seam edits on unfrozen files, recorded here for the audit: `brandos/store.py` (BrandError from errors.py,
   `ROOT = program_home()`, company step in `brands_dir`, `Store(company=)`, `company_root`, `config`, `company()`,
   `own`, `lineage`, `projects`, `new(extends=)`, `new_company`, `migrate`, config calls in rule loading and checks),
   `brandos/checks.py` (`config` argument), `brandos/review.py` (passes `store.config`); new `brandos/errors.py`,
   `home.py`, `layout.py`, `inherit.py`, `config.py`, `tests/test_waist.py`, `tests/test_golden_phase0.py`,
   `company/checks/no_mcp_import.py`, `company/checks/single_writer.py`.

## Blast radius
Every Wave 1 lane reads models.py and the seams; none may edit them after merge. Existing brand files load unchanged
and dump unchanged (`Core.extends` excluded; pinned by `test_existing_core_files_load_and_dump_unchanged`). The
127 existing tests pass. Gates re-run: tests, models, agents-sync; new no-mcp and single-writer scripts green.
studio/models.py, server.py and .claude-plugin are untouched (CR-3 covers lane A's changes there).

## Owner sign-off needed?
No: additive schema, no existing format changes, no money or approval policy change. The approval rule (only a
person approves) is strengthened by a test, not altered.

## Workaround if rejected
Lanes define their models locally (B in config.py, C in inherit.py) and the CEO merges them into models.py at
Wave 1 exit; expect drift in role and section names and a later CR to reconcile.

---
_CEO decision and remarks:_ Approved 2026-12-19 by the CEO. Additive; Core.extends excluded from dumps, pinned by test. Registry delta applied.
