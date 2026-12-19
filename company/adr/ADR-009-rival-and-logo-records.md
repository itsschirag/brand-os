# ADR-009: Rivals and logo files are brand records written only by person-only store methods

Status: accepted (CEO, 2026-12-19, after audit and CR-7 Amendment 1)
Date: 2026-12-19

## Context

FR-BB-07 and FR-BB-11 to 13 add two kinds of brand files: `rivals/<rival-id>/rival.yaml` with collected example
files, and `logo/logo.yaml` with SVG or PNG files. Both hold binary files copied from a person's disk and links to
other people's sites. BR-BB-01 and BR-BB-06: only a person changes them, and only store.py writes brand files.
FR-BB-12: a sub-brand inherits its parent's rivals unless it has its own. Risks: path traversal through a file name
or a `file://` link, an agent writing rival examples it found on the web (OQ-BB-03), large files, and two lanes
editing store.py at once.

## Decision

The shapes live in `brandos/models.py`: `Rival`, `RivalExample`, `Logo`, `LogoVersion`, with `Url` (http or https
with a host, nothing else), `FileName` (a plain file name: no folder, no `..`, no leading dot, an allowed
extension), `Day` (a real `YYYY-MM-DD` date) and the constants `RIVAL_FILE_TYPES`, `LOGO_FILE_TYPES`,
`REQUIRED_LOGO_KINDS`, `MAX_ASSET_BYTES`. Files sit beside their record: `rivals/<id>/<file>`, `logo/<file>`.
A rival example is either a `file` or a `link`, never both.

The only writers are these `Store` methods, which copy a person's file in with the store's atomic writers under
the brand lock and refuse to overwrite: `add_rival`, `add_rival_example`, `add_logo_version`, `set_logo_size`
(and `start_patterns` for FR-BB-08). They are person-only operations: like approve, only `brandos/cli.py` and
`brandos/store.py` may name them, and no MCP tool may reach them. Readers: `Store.rivals(brand)` (own `rivals/`
when present, else the nearest parent's, whole folder replacing, FR-BB-12) and `Store.logo(brand)` returning the
folder and record (same inheritance, // OQ-BB-08 assumption). `core.competitors` stays the source for the colour
check; a rival folder does not change it.

## Consequences

- Negative space in `tests/test_bb_waist.py`: no MCP tool reaches a person-only method; no module outside
  `cli.py` and `store.py` names one; no builder module writes a file.
- The schema refuses `file:///etc/passwd`, `javascript:` and `../x.png` before any I/O (pinned now, before lane A).
- The store checks the copied file's size against `MAX_ASSET_BYTES` and its type by extension; it does not parse
  images. `check_logo` (lane D) parses SVG to read fill and stroke colours, read-only.
- The frozen-surface registry gains `brands/*/rivals/**` and `brands/*/logo/**` (person-only brand records).
- Cost: lane A owns every store change of the phase (change sets, rivals, logo, starter patterns), so it is the
  largest lane; lane D builds the pure logic over these records against the models.

## Scope

- `brandos/models.py` (`Rival`, `RivalExample`, `Logo`, `LogoVersion`, `Url`, `FileName`, `Day`)
- `brandos/store.py` (rival, logo and starter-pattern readers and writers)
- `brandos/cli.py` (the person commands)
- `brands/*/rivals/`, `brands/*/logo/`

## Supersedes

none
