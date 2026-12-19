# Architecture decision records

One load-bearing structural decision per record, from `company/templates/ADR-TEMPLATE.md`. Born `Status: proposed`;
the CEO accepts by setting `Status: accepted`, after which a guard blocks edits and the decision changes only through
a superseding ADR. An accepted ADR wins on architecture (how); the spec wins on scope (what).

Next free number: **ADR-012**

| ADR | Title | Status | Drives |
|---|---|---|---|
| [ADR-001](ADR-001-phase0-layout.md) | Core and adapters split by module, not by moving the core | accepted | FR-P0-01, FR-P0-02, BR-P0-02, OQ-P0-01 |
| [ADR-002](ADR-002-one-schema.md) | Every persisted shape lives in brandos/models.py | accepted | FR-P0-03, FR-P0-05, FR-P0-08, FR-P0-14 |
| [ADR-003](ADR-003-company-root-discovery.md) | The company root is found in layout.py and slots into the brands lookup | accepted | FR-P0-06, BR-P0-03, OQ-P0-02 |
| [ADR-004](ADR-004-sub-brand-read-time-resolution.md) | Sub-brands resolve at read time; writes start from the stored record | accepted | FR-P0-08, FR-P0-09, FR-P0-10, OQ-P0-04 |
| [ADR-005](ADR-005-config-seam.md) | Settings reach behaviour only through Store.config and a config argument | accepted | FR-P0-03, FR-P0-04, BR-P0-02 |
| [ADR-006](ADR-006-single-writer.md) | store.py is the only writer of brand files and company.yaml | accepted | BR-P0-04, FR-P0-11, FR-P0-14 |
| [ADR-007](ADR-007-change-set-record.md) | A change set is a second proposal record beside the single-path one, told apart by `kind` | proposed | FR-BB-09, BR-BB-05 |
| [ADR-008](ADR-008-change-set-kernel.md) | The store applies a change set to the brand's own record in one lock, as one decision | proposed | FR-BB-09, BR-BB-01, BR-BB-05, FR-P0-09, OQ-BB-04, OQ-BB-05, OQ-BB-06 |
| [ADR-009](ADR-009-rival-and-logo-records.md) | Rivals and logo files are brand records written only by person-only store methods | proposed | FR-BB-07, FR-BB-11, FR-BB-12, FR-BB-13, BR-BB-01, BR-BB-06, OQ-BB-03, OQ-BB-08 |
| [ADR-010](ADR-010-builder-program-data.md) | Builder dialogues and the font catalogue are program data in builder/, with verified licence facts | proposed | FR-BB-01, FR-BB-06, BR-BB-03 |
| [ADR-011](ADR-011-builder-module-layout.md) | brandos/builder/ is pure functions over models, one module per lane, with a frozen contracts module | proposed | FR-BB-02 to FR-BB-10, FR-BB-14, BR-P0-02, BR-BB-01 |
