# BRIEF: wave1-waist

_Type: program-workstream. Date: 2026-12-19._

**Spec: `company/specs/spec-wave1-phase0.md`** - read it in full. The architect lands the narrow waist for Wave 1
(Phase 0): shared models, seam signatures with stubs, ADRs, ownership map, gate proposals. No interior implementation.

## You own
- `brandos/models.py`
- `brandos/errors.py`
- `brandos/home.py`
- `brandos/layout.py`
- `brandos/inherit.py`
- `brandos/config.py`
- `brandos/store.py`
- `brandos/checks.py`
- `brandos/review.py`
- `tests/test_waist.py`
- `tests/test_golden_phase0.py`
- `company/adr/`
- `company/checks/no_mcp_import.py`
- `company/checks/single_writer.py`
- `company/change-requests/CR-2-wave1-waist.md`
- `company/specs/spec-wave1-phase0.md`
- `company/specs/options-wave1-phase0.md`

Seam edits only in store.py, checks.py and review.py: signatures and call-site wiring to stubs. Lanes own the
interiors after this branch merges (ownership map in the spec, Part 2).

Executed by the architect.
