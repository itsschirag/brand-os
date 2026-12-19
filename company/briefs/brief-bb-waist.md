# BRIEF: bb-waist

_Type: program-workstream. Date: 2026-12-19._

**Spec: `company/specs/spec-phase05-brand-builder.md`** - read it in full. Also `docs/PLAN.md` sections 8, 8b, 11,
the shipped Phase 0 spec and ADRs in `company/adr/` (ADR-001..006 accepted), CLAUDE.md, AGENTS.md, company/METHOD.md.

The architect lands the narrow waist for Phase 0.5: change-set proposal model and its store path signature, Rival and
Logo models, builder data schemas (dialogues, fonts catalogue shape), MCP/CLI surface names, ADRs, ownership map,
wave plan with exit criteria, golden-path tests (pending), CRs. No interior implementation beyond stubs.

## You own
- `brandos/models.py` (CR required: file CR-7 first)
- `brandos/builder/` (new package: stubs and data models only)
- `builder/` (new program data folder: schema examples only, no real font entries)
- `brandos/store.py` (seam signatures and stubs only)
- `tests/test_bb_waist.py` (new)
- `tests/test_golden_bb.py` (new)
- `company/adr/` (new ADRs from ADR-007)
- `company/change-requests/CR-7-bb-waist.md` (new)
- `company/specs/spec-phase05-brand-builder.md`

Executed by the architect.
