# Architecture decision records

One load-bearing structural decision per record, from `company/templates/ADR-TEMPLATE.md`. Born `Status: proposed`;
the CEO accepts by setting `Status: accepted`, after which a guard blocks edits and the decision changes only through
a superseding ADR. An accepted ADR wins on architecture (how); the spec wins on scope (what).

Next free number: **ADR-025**

| ADR | Title | Status | Drives |
|---|---|---|---|
| [ADR-001](ADR-001-phase0-layout.md) | Core and adapters split by module, not by moving the core | accepted | FR-P0-01, FR-P0-02, BR-P0-02, OQ-P0-01 |
| [ADR-002](ADR-002-one-schema.md) | Every persisted shape lives in brandos/models.py | accepted | FR-P0-03, FR-P0-05, FR-P0-08, FR-P0-14 |
| [ADR-003](ADR-003-company-root-discovery.md) | The company root is found in layout.py and slots into the brands lookup | accepted | FR-P0-06, BR-P0-03, OQ-P0-02 |
| [ADR-004](ADR-004-sub-brand-read-time-resolution.md) | Sub-brands resolve at read time; writes start from the stored record | accepted | FR-P0-08, FR-P0-09, FR-P0-10, OQ-P0-04 |
| [ADR-005](ADR-005-config-seam.md) | Settings reach behaviour only through Store.config and a config argument | accepted | FR-P0-03, FR-P0-04, BR-P0-02 |
| [ADR-006](ADR-006-single-writer.md) | store.py is the only writer of brand files and company.yaml | accepted | BR-P0-04, FR-P0-11, FR-P0-14 |
| [ADR-007](ADR-007-change-set-record.md) | A change set is a second proposal record beside the single-path one, told apart by `kind` | accepted | FR-BB-09, BR-BB-05 |
| [ADR-008](ADR-008-change-set-kernel.md) | The store applies a change set to the brand's own record in one lock, as one decision | accepted | FR-BB-09, BR-BB-01, BR-BB-05, FR-P0-09, OQ-BB-04, OQ-BB-05, OQ-BB-06 |
| [ADR-009](ADR-009-rival-and-logo-records.md) | Rivals and logo files are brand records written only by person-only store methods | accepted | FR-BB-07, FR-BB-11, FR-BB-12, FR-BB-13, BR-BB-01, BR-BB-06, OQ-BB-03, OQ-BB-08 |
| [ADR-010](ADR-010-builder-program-data.md) | Builder dialogues and the font catalogue are program data in builder/, with verified licence facts | accepted | FR-BB-01, FR-BB-06, BR-BB-03 |
| [ADR-011](ADR-011-builder-module-layout.md) | brandos/builder/ is pure functions over models, one module per lane, with a frozen contracts module | accepted | FR-BB-02 to FR-BB-10, FR-BB-14, BR-P0-02, BR-BB-01 |
| [ADR-012](ADR-012-phase2-record-layout.md) | Phase 2 records live in the brand's own folder, one folder per project, submission and revision | accepted | FR-P2-01, FR-P2-06, FR-P2-15, FR-P2-17, BR-P2-06 |
| [ADR-013](ADR-013-append-only-format.md) | Append-only records are a YAML mapping whose last key is an entries list, appended as text | accepted | BR-P2-02, FR-P2-21 |
| [ADR-014](ADR-014-derived-state.md) | Mutable state is derived from append-only records, journal first | accepted | FR-P2-05, FR-P2-09, FR-P2-15 |
| [ADR-015](ADR-015-ids.md) | Submission, revision and exception ids are per-scope sequences taken under the brand lock; a duplicate never stops a read and memory duplicates fail closed | accepted | FR-P2-06, FR-P2-08, FR-P2-11, FR-P2-20, OQ-P2-05 |
| [ADR-016](ADR-016-submission-file-copy.md) | Submitted files are checked, copied and hashed into <company root>/.brandos-tmp/ outside the lock and published by one rename under it | accepted | FR-P2-06, FR-P2-20, BR-P2-02, OQ-P2-12 |
| [ADR-017](ADR-017-one-decision-kernel.md) | One kernel entry takes every submission transition on a named revision, from a table, and enforces who may act | accepted | FR-P2-09, FR-P2-11, FR-P2-12, BR-P2-01, OQ-P2-01, OQ-P2-08 |
| [ADR-018](ADR-018-basis-and-staleness.md) | A review records a Basis; a decision is stale when its compared fields differ, by content hash | accepted | FR-P2-07, FR-P2-13, BR-P2-05, OQ-P2-06 |
| [ADR-019](ADR-019-references-from-memory.md) | References are picked from the brand's own memory index by pattern and its source, within what the person may see | accepted | FR-P2-03, FR-P2-16, BR-P2-07, OQ-P2-07 |
| [ADR-020](ADR-020-exceptions-relabel-findings.md) | An exception re-labels a warning as an ExceptedFinding, re-checked at every use; Finding is unchanged | accepted | FR-P2-17, FR-P2-18, FR-P2-19, OQ-P2-02, OQ-P2-04 |
| [ADR-021](ADR-021-projects-package.md) | brandos/projects/ is pure functions over models, one file per owner, with a frozen contracts module | accepted | FR-P2-03, FR-P2-04, FR-P2-16, FR-P2-18, FR-P2-20, BR-P2-07 |
| [ADR-022](ADR-022-stored-review-schema.md) | The review stored with a revision is a schema (StoredReview), not the review dict | accepted | FR-P2-07, BR-P2-03 |
| [ADR-023](ADR-023-phase2-connector-surface.md) | Connectors read projects and submit work; only a person's terminal decides or changes records | accepted | FR-P2-14, BR-P2-01 |
| [ADR-024](ADR-024-who-may-manage.md) | Who may create or change a project and add or end an exception is contracts data read by policy; the store names no role | accepted | FR-P2-02, FR-P2-05, FR-P2-17, OQ-P2-09, OQ-P2-14 |
