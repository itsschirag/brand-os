# CR-8: plugin-0-4-0

_Requesting agent/task: developer, bb-lane-e. Date: 2026-12-20._
_Status: APPROVED_

## Frozen surface affected
`.claude-plugin/plugin.json` (registry entry `.claude-plugin/**`, "Published plugin and marketplace manifest").

## Why (cite the requirement)
Spec `spec-phase05-brand-builder.md`, Wave 2 exit criteria for lane E: "versions agree at 0.4.0 (CR-8 for
`.claude-plugin/plugin.json`)"; CRs section: "CR-8 (lane E files it before its first commit there):
`.claude-plugin/plugin.json` version bump to 0.4.0". `tests/test_adapters.py::test_versions_agree` pins
`pyproject.toml` == `plugin.json` == `brandos.adapters.mcp.VERSION`. Upgrade hazard (spec Part 2): a plugin pinned
to 0.3.0 cannot read change-set records, so the plugin must announce 0.4.0 for Claude Code to update it.

## Exact proposed change
In `.claude-plugin/plugin.json`:
```diff
-  "version": "0.3.0",
-  "description": "A brand's approved decisions, 169 design theory, branding and psychology rules, brand patterns with design review, and an art-direction dialogue, served to Claude as MCP tools",
+  "version": "0.4.0",
+  "description": "A brand's approved decisions, design theory, branding and psychology rules, brand patterns with design review, an art-direction dialogue and a step-by-step brand builder, served to Claude as MCP tools",
```
The description drops the rule count (the repo has 168 rules, CLAUDE.md; "169" was stale) and names the builder.
No other key changes. `.claude-plugin/marketplace.json` is unchanged (it carries no version).

## Blast radius
- Claude Code installs: the version change makes the plugin update and the launcher rebuild its venv (the launcher
  already rebuilds on any `pyproject.toml` or module change).
- Tests: `tests/test_adapters.py::test_versions_agree` (lane E's file) reads it.
- Gates: tests.

## Owner sign-off needed?
no - the version bump is planned in the spec; the description change is wording only.

## Workaround if rejected
None for the version: the exit criterion "versions agree at 0.4.0" cannot be met. The description change can be
dropped on its own.

---
_CEO decision and remarks:_

Approved 2026-12-20 by the CEO. Applied by lane E in .claude-plugin/plugin.json.
