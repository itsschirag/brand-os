# ADR-006: store.py is the only writer of brand files and company.yaml, enforced by an allow-table gate

Status: proposed
Date: 2026-12-19

## Context

BR-P0-04 extends the single-writer rule to company.yaml. Wave 1 adds two writers of other files: `brandos init`
(brandos.toml, CI workflow, CODEOWNERS, README) and `brandos migrate`. The rule lived only in prose (CLAUDE.md);
nothing would notice a new module writing core.yaml directly.

## Decision

Brand files (core.yaml, patterns.yaml, decisions.yaml, history/, proposals/) and company.yaml are written only by
`brandos/store.py` (`Store.new`, `Store.new_company`, `Store.migrate` and the existing approval paths).
`brandos/scaffold.py` writes the non-brand files of `brandos init` and calls the store for the rest. The allow-table
in `company/checks/single_writer.py` lists the modules that may write and with what; every other module in
`brandos/` must contain no file-writing call.

## Consequences

- A new writer is an edit to the allow-table, which is a change to this ADR.
- The check is static (AST): it catches direct calls, not writes hidden behind a helper in an allowed module.
- `brandos init` writes company.yaml through `Store.new_company`, so its validation runs before the file exists.

## Scope

- `brandos/store.py`
- `brandos/scaffold.py`
- `company/checks/single_writer.py`

## Supersedes

none
