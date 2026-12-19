@AGENTS.md

<!-- claude-company:begin -->
## claude-company

This project runs **claude-company**, a hierarchical SDLC system for Claude Code.

- Main sessions act as CEO: drive the project through `/company` and `COMPANY.md`.
- Subagents obey their brief plus `company/METHOD.md` - the brief is the contract.
- Gates are the definition of done and are hook-enforced. Red stays red until proven green.
- Run gates with `company/run-gates.sh`; configure them in `company/gates.config`.
- Frozen surfaces (`company/frozen-surfaces.json`) change only via a change request in `company/change-requests/`.
- Project state lives in `company/state/` (STATUS, RESUME, WORRIES, DECISIONS).

New to this project, or adopting an existing codebase? Run `/company-init`. Then `/company`.
<!-- claude-company:end -->

<!-- claude-company:conventions begin (from /company-init audit, 2026-12-19) -->
## Engineering conventions (from evidence)

- **Python env:** all deps live in `.venv` (`python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"`). Run
  everything with `.venv/bin/python`; system `python3` has no `mcp`. Tests: `.venv/bin/python -m pytest` (109 tests).
- **Layout:** `brandos/` package (`server.py` MCP tools, `store.py` the only writer of brand files, `models.py`
  schema, `checks.py`/`color.py` contrast and palette, `art.py`, `cli.py`); `brandos/studio/` the multi-agent
  studio engine; `rules/*.yaml` the 168 sourced rules; `knowledge/` advisory boxes; `brands/sample/` the template.
- **Single writer:** brand files are written only by `store.py`, under a per-brand `fcntl` lock. Never write
  `core.yaml`, `decisions.yaml`, `history/` or `proposals/` from anywhere else (also human-approval policy above).
- **Generated files:** `agents/*.md` come from `studio/agents.yaml` via `.venv/bin/python scripts/gen_agents.py`.
  Edit the registry, regenerate, commit both. Gate `agents-sync` fails on drift.
- **Rules evidence:** quotes in `rules/evidence/` were verified against page text with `rules/verify_evidence.py`;
  the book texts are not in the repo, so never edit or add a quote you cannot verify.
- **Brand lookup order:** `BRANDOS_BRANDS`, nearest `.brand-os/brands`, `./.brand-os/brands` if `BRANDOS_PROJECT`,
  else bundled `brands/`. `BRANDOS_HOME` overrides the package root for rules and the template.
- **Style:** ruff config in `pyproject.toml` (line length 160). Plain, short wording in user-facing text.
<!-- claude-company:conventions end -->
