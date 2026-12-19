# ADR-005: Company settings reach behaviour only through Store.config and a config argument on every check

Status: proposed
Date: 2026-12-19

## Context

FR-P0-03 turns rules off and changes thresholds; BR-P0-02 demands one result however a check is reached. Checks are
called from the store (proposals, approvals, rollbacks), review.py, the MCP server, the CLI and the studio engine.
Module-level threshold constants read by each caller, or each adapter reading brandos.toml itself, would let two
connectors disagree.

## Decision

`Store.config` (from `config.load_config(company_root)`) is the one settings object. `check_core`, `check_design`
and `check_pattern` take `config: Config | None` (None means `Config()`, today's values) and apply its thresholds
and drop findings citing an off rule. `Store.rules()` returns switched-on rules only (`config.active_rules`) and
refuses unknown off ids (`config.check_rule_ids`); company rule files join the built-in ones in
`Store._rule_files()` (`config.company_rule_files`). Every caller passes `store.config`; no module reads
brandos.toml except `config.py`.

## Consequences

- Lane B implements every behaviour behind already-wired calls in store.py and review.py; it never edits store.py.
- The studio engine's palette flags read thresholds from `store.config` (lane B edits the two import sites).
- `Config()` equals today's constants, pinned by `tests/test_waist.py`.
- Cost: brandos.toml is read on each call; lane B may cache by file mtime inside `config.py`.

## Scope

- `brandos/config.py`
- `brandos/checks.py`
- `brandos/studio/engine.py`

## Supersedes

none
