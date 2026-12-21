# MODULE: adapters (and service.py, server.py, home.py, packaging)

| What | Where |
|---|---|
| Spec | `company/specs/spec-wave1-phase0.md` (FR-P0-01, 02, 10 MCP side; BR-P0-01, 02); `company/specs/spec-phase05-brand-builder.md` (FR-BB-14, 15; BR-BB-01); `company/specs/shipped/spec-phase2-projects.md` (FR-P2-02, 04, 05, 10, 11, 14, 17, 20, 21 surface side; BR-P2-01, 06, 07) |
| Brief | `company/briefs/brief-wave1-lane-a.md`; `company/briefs/brief-bb-lane-e.md`; `company/briefs/brief-p2-lane-e.md` |
| Decisions | ADR-001 (split by module), ADR-003 (plugin finds brands from the project folder), ADR-005 (config on every check), ADR-016 (file copy, OQ-P2-12), ADR-017 (a decision names the revision typed), ADR-023 (connectors read projects and submit work only) |
| Contracts | `brandos/store.py` (`Store`, `core`, `lineage`, `config`), `brandos/review.py` (`review`), `brandos/checks.py` |
| Owned surfaces | 42 MCP tools (`adapters/mcp.py`), `brandos.server` alias, `brandos/service.py`, `brandos.__version__`, `scripts/brandos-mcp`, `.claude-plugin/`, `pyproject.toml` |
| Tests | `tests/test_adapters.py`, `tests/test_cli_builder.py` (CLI side of the builder), `tests/test_cli_projects.py` (CLI side of projects); old surface: `tests/test_brandos.py::test_server_over_stdio`, `tests/test_fixes.py`; negative space: `tests/test_p2_waist.py` |

## What lives here
- `adapters/mcp.py`: the MCP server. Argument parsing (`PairIn`, Literals), error mapping (`tool`, `_message`) and
  transport only. Without the `mcp` extra, importing it exits with one line naming `pip install 'brandos[mcp]'`.
- Importing `adapters.mcp` without the extra raises `SystemExit`, not `ImportError`: `try: import ... except
  ImportError` does not catch it. No connector, CLI path or core module may import the adapter optionally; only the
  `brandos-mcp` entry point and `python -m brandos.server` import it.
- `../server.py`: replaces itself in `sys.modules` with `adapters.mcp`, so `brandos.server.store` patching reaches the
  real store; run as `__main__` it starts the server.
- `../service.py`: the result dicts every connector returns (brand view, tokens, palette and design reports, rules,
  patterns, art catalog). Results about one brand carry `brand`, `version` and `lineage` (child first). Every check
  call passes `store.config`. Name new functions so they do not shadow `check_core`/`check_design`/`check_pattern`:
  `tests/test_waist.py` treats any call by those names as a check call that must pass `config`.
- `../home.py`: program data: `BRANDOS_HOME`, else the source checkout, else `brandos/_data` inside a wheel.
- `scripts/brandos-mcp` builds from a temp copy of the plugin folder (never in place: setuptools reuses `build/lib`,
  so deleted files would stay installed), and starts in `CLAUDE_PROJECT_DIR`, warning and staying put when it is not
  a usable folder.
- Packaging: `pyproject.toml` maps `rules/`, `art/`, `studio/`, `builder/` and `brands/sample/` into `brandos/_data` with
  `package-dir`; a new data folder needs an entry there and in `package-data`.

## The Brand Builder (Phase 0.5, lane E)
- 12 tools: `get_builder_steps`, `get_builder_dialogue`, `check_strategy`, `check_names`, `check_voice`,
  `suggest_palettes`, `suggest_type`, `get_logo_brief`, `check_logo`, `get_starter_patterns`, `get_rivals` (read-only)
  and `propose_changes` (WRITE: a proposal only). Each calls one `service.py` function; the CLI's `brandos builder`
  calls the same one, and its `--format json` is the tool's result (BR-P0-02).
- Results that carry `changes` (palettes, type pairs, strategy and voice with `brand`) also carry `needs_evidence`:
  the paths of changes that touch a locked item (OQ-BB-04, OQ-BB-09). The agent adds evidence to those changes.
- Deviation from the connector contract: `check_strategy` and `check_voice` take an optional trailing `brand`; with
  it they return the change list (`strategy_changes`, `voice_changes`), so the sub-brand voice rule (CEO D2) is
  applied by Brand OS, not re-implemented by the agent.
- `check_names` leaves the brand's own id out of the brand ids it compares with: a name equal to it names this brand.
- `get_builder_dialogue` refuses the steps without a dialogue file (rivals, art, patterns, book) with a line saying
  where that step lives.
- Person-only writers (`add_rival`, `add_rival_example`, `add_logo_version`, `set_logo_size`, `start_patterns`) are
  named only in `cli.py` and `store.py`; no tool reaches them (`tests/test_bb_waist.py`).

## Projects and submissions (Phase 2, lane E)
- 6 tools: `list_projects`, `get_project`, `get_brief`, `list_submissions`, `get_submission` (read-only) and
  `submit_work` (WRITE: a submission or a revision only). `review_design` takes a trailing optional `project`; with
  it, `BRANDOS_AS` limits the references. Each tool calls one `service.py` function; the CLI's `project`,
  `submissions`, `submission show`, `exception list` and `submit` call the same one, and `--format json` is the
  tool's result.
- `as_person` falls back to `BRANDOS_AS` (`service.looking`). A hidden project and a missing one give the same
  refusal, checked before the project is read (`service._may_see`). The brief functions take no person, so the
  service checks first. A name that is not a person is refused without listing anyone (`service._visible`).
- A stored review lists what its submitter could see. `get_submission` and `submit_work`'s result pass every review
  through `service._shown_review`: references, discouraged work and withheld lines of projects the reader may not
  see are left out (`submit_work` reads the reader from `BRANDOS_AS`; it has no `as_person`).
- `submit_work` passes the files through `service.files_inside(files, Path.cwd())` (OQ-P2-12): realpath inside the
  working folder, the path itself passed on unresolved so the store's link, hard-link, FIFO and swap checks still
  run. The CLI's `submit` takes any path a person names, with the same store checks. Both refuse a file whose
  realpath is inside a brands folder (`service._outside_brands`), so stored work of a hidden project cannot be
  copied into a visible one.
- `validate` (`service.project_findings`) reads each project file on its own: an unreadable one is an error, and the
  project's submissions are still checked. A memory entry whose submission could not be read is not reported as
  having no submission.
- `service.submission_made` reviews with `project` and `person=submitted_by`, keeps the review with
  `record.stored_review`, then calls `Store.submit` or `Store.revise`; `next_step` names the person's command. A
  revision keeps its submission's pattern (a different one is refused).
- Service names no person-only store method (`new_project`, `change_project`, `decide_submission`,
  `add_exception`, `end_exception`); only `cli.py` and `store.py` do. Service and adapters import only the allow-list
  in `tests/test_p2_waist.py` (no `getattr`, `os` only for `environ`) and use no private Store method
  (`tests/test_bb_waist.py`), so the project patterns are merged here (`_sourced`, as review.py does) rather than
  through `Store._sourced_patterns`.
- `service.project_findings` is `brandos validate`'s Phase 2 check: every record through the store's readers into
  `projects.checks`; a record that cannot be read is one `project-record` error, and the rest is still checked.

## Seams
- Upstream: `Store.core()` returns the resolved view and `Store.lineage()` the chain (lane C); `Store.config` the
  company settings (lane B). Adapters never read brand files or brandos.toml themselves.
- Downstream: the CLI (lane D) calls `service` for the same results; no adapter holds brand logic that `service.py`
  or `review.py` does not. No tool approves, rejects or rolls back (`tests/test_waist.py`).

## Changelog notes
- 2026-12-19 lane A: server body moved here from `brandos/server.py` (CR-3).
- 2026-12-20 bb-lane-e: 12 builder tools, version 0.4.0 (CR-8), `builder/` shipped in the wheel; tool count 36 (CR-11).
- 2026-12-21 p2-lane-e: 6 project tools and `review_design(project)`, version 0.5.0 with `brandos.__version__`;
  tool count 42 (CR-16).
