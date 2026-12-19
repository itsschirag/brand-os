# ADR-006: store.py is the only writer of brand files and company.yaml, enforced by an allow-table gate

Status: accepted (CEO, 2026-12-19, after audit and CR-2 Amendment 1)
Date: 2026-12-19

## Context

BR-P0-04 extends the single-writer rule to company.yaml. Wave 1 adds two writers of other files: `brandos init`
(brandos.toml, CI workflow, CODEOWNERS, README) and `brandos migrate`. The rule lived only in prose (CLAUDE.md);
nothing would notice a new module writing core.yaml directly.

## Decision

Brand files (core.yaml, patterns.yaml, decisions.yaml, history/, proposals/) and company.yaml are written only by
`brandos/store.py` (`Store.new`, `Store.new_company`, `Store.migrate` and the existing approval paths).
`brandos/scaffold.py` writes the non-brand files of `brandos init` and calls the store for the rest. The allow-table
in `company/checks/single_writer.py` lists the modules that may write and with what: store.py anything, the studio
engine the store's writers and append-mode open, cli.py open with mode "w" (the --html report), scaffold.py
`write_text` and `mkdir`. Every other module in `brandos/` must name no file-writing idiom, resolved through import
aliases, from-imports, store private writers on any receiver, os/subprocess/tempfile/shutil and string getattr.

## Consequences

- A new writer is an edit to the allow-table, which is a change to this ADR.
- The check is static (AST): it cannot see a write hidden behind a helper in an allowed module, so lane D's exit
  also needs `test_init_writes_brand_files_only_through_the_store`, which lists every file init and brand new write.
- `tests/test_gates.py` plants each idiom in a temp copy and requires the gate to go red.
- `brandos init` writes company.yaml through `Store.new_company`, so its validation runs before the file exists.

## Scope

- `brandos/store.py`
- `brandos/scaffold.py`
- `company/checks/single_writer.py`

## Supersedes

none
