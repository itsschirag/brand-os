# Architecture decision records

One load-bearing structural decision per record, from `company/templates/ADR-TEMPLATE.md`. Born `Status: proposed`;
the CEO accepts by setting `Status: accepted`, after which a guard blocks edits and the decision changes only through
a superseding ADR. An accepted ADR wins on architecture (how); the spec wins on scope (what).

Next free number: **ADR-007**

| ADR | Title | Status | Drives |
|---|---|---|---|
| [ADR-001](ADR-001-phase0-layout.md) | Core and adapters split by module, not by moving the core | proposed | FR-P0-01, FR-P0-02, BR-P0-02, OQ-P0-01 |
| [ADR-002](ADR-002-one-schema.md) | Every persisted shape lives in brandos/models.py | proposed | FR-P0-03, FR-P0-05, FR-P0-08, FR-P0-14 |
| [ADR-003](ADR-003-company-root-discovery.md) | The company root is found in layout.py and slots into the brands lookup | proposed | FR-P0-06, BR-P0-03, OQ-P0-02 |
| [ADR-004](ADR-004-sub-brand-read-time-resolution.md) | Sub-brands resolve at read time; writes start from the stored record | proposed | FR-P0-08, FR-P0-09, FR-P0-10, OQ-P0-04 |
| [ADR-005](ADR-005-config-seam.md) | Settings reach behaviour only through Store.config and a config argument | proposed | FR-P0-03, FR-P0-04, BR-P0-02 |
| [ADR-006](ADR-006-single-writer.md) | store.py is the only writer of brand files and company.yaml | proposed | BR-P0-04, FR-P0-11, FR-P0-14 |
