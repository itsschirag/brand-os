# Add to your stack

Use only the parts you need. Each one calls the same core functions, so a check gives the same result however you
reach it.

| Part | Install | Use it for |
|---|---|---|
| Python library | `pip install brandos` | Your own scripts and services |
| Command line | `pip install brandos` | People, CI and pipelines |
| MCP server | `pip install 'brandos[mcp]'` | AI agents in any MCP client |
| Claude Code plugin | see the [README](../README.md#quick-start) | Claude Code and Cowork |

There is no HTTP API yet; it is planned (see [PLAN.md](PLAN.md)). Brand OS is not on PyPI yet: until it is, install
from a copy of this repository with `pip install ./brand-os` (or `'./brand-os[mcp]'`).

The examples use a company repo made with `brandos init acme` and `brandos brand new acme-kids --extends acme`. The
whole `brands/acme-kids/core.yaml` is:

```yaml
# A sub-brand of acme. It uses every acme value and holds only what differs.
schema_version: 1
id: acme-kids
name: Acme Kids
version: '0.1'
extends: acme
colors:
  glow:
    value: '#F2C14E'
    role: support
    status: flexible
    reason: Brighter for children
```

A child colour is a complete entry (`value`, `role`, `status`, `reason`), and colours merge per colour name: acme-kids
gets its own `glow` and every other colour from acme. See [Use the whole thing](use-the-whole-thing.md#sub-brands).

The output below is real. Counts such as the number of rules change between versions.

## Python library

The library needs no network, no AI and no `mcp`.

```python
from pathlib import Path

from brandos import service
from brandos.checks import check_core, check_design
from brandos.models import DesignPair
from brandos.review import review
from brandos.store import BrandError, Store

store = Store(company=Path("acme-brand"))   # the folder that holds brandos.toml

kids = store.core("acme-kids")              # acme's values with acme-kids' own on top
print(kids.colors["lead"].value, kids.colors["glow"].value)
print([(ref.id, ref.version) for ref in store.lineage("acme-kids")])

result = review(store, "acme", colors=["#1F5C4A", "#FF00FF"], fonts=["Inter"],
                pairs=[DesignPair(foreground="#1C1B19", background="#FAF6EE", use="text")])
print(result["passed_code_checks"], [f["rule"] for f in result["code_findings"]])

core = store.core("acme")
print([f.rule for f in check_core(core, store.config)])
print([f.rule for f in check_design(core, store.retired_colors("acme"), ["#FF00FF"], [], [], store.config)])

print(service.tokens(store, "acme-kids")["tokens"]["color"]["glow"])

try:
    store.core("nope")
except BrandError as e:
    print(f"BrandError: {e}")
```

```text
#1F5C4A #F2C14E
[('acme-kids', '0.1'), ('acme', '0.1')]
False ['use-approved-values']
['not-color-alone']
['use-approved-values']
{'$type': 'color', '$value': '#F2C14E', '$description': 'support, flexible'}
BrandError: no brand 'nope' in acme-brand/brands; available: acme, acme-kids
```

What to know:

- **`Store`** reads and writes brand files. Name the company repo with `Store(company=...)` or a brands folder with
  `Store(brands=...)`, so the result never depends on the current folder. With neither, it finds the repo the way
  the command line does.
- **`store.core(id)`** is the brand as everyone reads it; for a sub-brand, the parent's values with the child's on
  top. `store.own(id)` is the file as stored. `store.lineage(id)` lists the brand and its parents, child first.
- **`review(store, brand, ...)`** is the full design review, the same dict that `brandos review <brand> --format json`
  prints and the MCP tool `review_design` returns.
- **Checks** (`check_core`, `check_design`, `check_pattern` in `brandos.checks`) take the company settings as their
  last argument. Always pass `store.config`; leave it out and the defaults apply, ignoring `brandos.toml`.
- **`brandos.service`** builds the same results the MCP tools return: `brand_view` (`get_brand`), `tokens`
  (`get_tokens`), `palette_report` (`check_palette`), `design_report` (`check_design`), `rules_view` (`get_rules`),
  `patterns_view` (`get_patterns`), `art_catalog` (`get_art_catalog`).
- **`brand`, `version` and `lineage`** are in the results of `brand_view`, `tokens`, `palette_report`,
  `design_report` and `review`, and so of `get_brand`, `get_tokens`, `check_palette`, `check_design`, `review_design`
  and `brandos review <brand> --format json`. `rules_view`, `patterns_view` and `art_catalog` do not carry them.
- Errors you should expect are `BrandError` (from `brandos.store` or `brandos.errors`), with a plain message that
  names the file or value.
- Only the store writes brand files. Change a brand through `store.propose(...)`; approving is for a person at the
  command line.

## Command line in a pipeline

`brandos review <brand> --format json` prints the review as JSON on standard output:

```bash
brandos review acme --colors '#1F5C4A' '#FF00FF' --fonts Inter --format json > review.json
```

Its top-level keys are `brand`, `version`, `lineage`, `patterns_version`, `passed_code_checks`, `code_findings`,
`pattern`, `judge_now`, `for_people`, `not_checked`, `how_to_report` and `patterns_to_consider`. A finding looks
like this:

```json
{
  "severity": "error",
  "rule": "use-approved-values",
  "message": "#FF00FF is not in the brand; nearest is 'alert' #B3261E"
}
```

Exit codes:

| Code | `review` | `validate` |
|---|---|---|
| 0 | Every code check passed. Warnings do not fail. | Everything is valid. Warnings do not fail. |
| 1 | A code check found an error. The review is on standard output. | A brand file, a setting or the palette has an error, or the brand does not exist. |
| 2 | It could not review: unknown brand or pattern, bad colour, pair or size, bad `brandos.toml`. Nothing on standard output; the reason is on standard error. | |

A usage error, such as `--format xml`, is 2 for every command. `brandos --help` lists the codes.

```text
$ brandos review acme --colors red --format json
Error: not valid: colors[0] 'red'; colors are hex such as #1F5C4A, fonts are family names
$ echo $?
2
```

A CI step that keeps the review and fails only on real findings or a broken call:

```bash
set +e
brandos review acme --colors '#1F5C4A' '#FF00FF' --fonts Inter --format json > review.json
status=$?
set -e
case $status in
  0) echo "review passed" ;;
  1) echo "review found errors, see review.json"; exit 1 ;;
  *) echo "review could not run"; exit $status ;;
esac
```

Run `brandos validate` in CI to check every brand, `brandos.toml` and `company.yaml`. `brandos init` writes a GitHub
workflow that does this.

## MCP for AI agents

The MCP server is an optional extra:

```bash
pip install 'brandos[mcp]'
```

Start it with `brandos-mcp` or `python -m brandos.server`. It serves 24 tools over stdio: the brand tools listed in
the [README](../README.md#mcp-tools) and 11 studio tools. None of them can approve, reject or roll back. Run it from
inside the company repo, or set `BRANDOS_CONFIG` to the repo's `brandos.toml`, so it finds your brands.

Without the extra, importing the server stops the program with one line:

```text
Brand OS: the MCP server needs the mcp extra. Install it with: pip install 'brandos[mcp]'
```

This is `SystemExit`, not `ImportError`. Never import `brandos.adapters.mcp` or `brandos.server` "just in case"
inside `try: ... except ImportError:`; it will exit your program, not fall through. Import `brandos.store`,
`brandos.checks`, `brandos.review` and `brandos.service` instead: they never need `mcp`.

## The Claude Code plugin

The plugin builds its own Python environment with the MCP extra and starts the server in your project folder. From
there it finds brands in this order:

1. The folder named by `BRANDOS_BRANDS`, if set.
2. `brands/` of the company repo: the nearest folder holding `brandos.toml`, up to the git root.
3. The nearest `.brand-os/brands` folder, from the project folder upward.
4. Otherwise `.brand-os/brands` in the project folder.

The plugin's own `brandos` command (its full path is shown whenever Claude proposes a change) uses the same order
from the folder you run it in. Approving with it works as in [Use the whole thing](use-the-whole-thing.md#approval-stays-with-a-person).
