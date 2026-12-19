"""`brandos init` and `brandos brand new`: lay out a company brand repo (FR-P0-11, FR-P0-12).

Brand files and company.yaml come only from the store (Store.new_company, Store.new), so they are validated before
they exist (BR-P0-04, ADR-006). This module writes the rest - brandos.toml, the rules folder's README, the CI
workflow, CODEOWNERS and the README - with Path.write_text and Path.mkdir only; the single-writer gate allows
nothing else here. Nothing here approves, rejects or rolls back (BR-P0-01).
"""
from pathlib import Path

from pydantic import ValidationError

from .errors import BrandError
from .layout import BRANDS, CONFIG_FILE, PROJECTS, RULES, find_company_root
from .models import SCHEMA_VERSION, Company
from .store import SLUG, Store, errors_text

# A folder that holds only these may still be initialised: `git init` first is the usual order.
IGNORED_IN_EMPTY = {".git"}
GITKEEP = ".gitkeep"  # git keeps no empty folder, so projects/ holds this empty file (CEO decision)
PLACEHOLDER_PERSON = {"id": "founder", "name": "Your name", "role": "founder"}

BRANDOS_TOML = f"""\
# Brand OS settings for this company. Every key is optional; a missing key keeps the default.
# Unknown keys and unknown rule ids are errors, so `brandos validate` catches typos.
schema_version = {SCHEMA_VERSION}

[rules]
# Rule ids to switch off, such as ["use-approved-values"].
off = []
# Folders of the company's own rules, beside the built-in ones.
folders = ["{RULES}"]

# [thresholds]
# cvd_distance = 8.0      # how far apart signal colors must look for color-blind viewers (0-100)
# rival_distance = 10.0   # how far the lead color must be from each competitor's (0-100)
#
# [thresholds.contrast]   # minimum contrast per use; may be raised, never set below WCAG 2.2 AA
# text = 4.5
# large_text = 3.0
# ui = 3.0
"""

RULES_README = """\
# Company rules

Put the company's own rules here as `*.yaml` files. They load beside Brand OS's built-in rules and use the same
shape. An id that a built-in rule already uses is an error. `brandos validate` loads them.

This folder is listed in `brandos.toml` under `[rules] folders`.
"""

WORKFLOW = """\
# Checks every brand file, brandos.toml and company.yaml on each push and pull request.
name: brand
on: [push, pull_request]
jobs:
  validate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install brandos   # pin the version your team uses, such as brandos==0.3.0
      - run: brandos validate
"""

CODEOWNERS = """\
# Changes to the brand and to the people list need a review from the brand's owners.
# Replace @your-org/brand-owners with real GitHub users or teams.
/brands/** @your-org/brand-owners
/company.yaml @your-org/brand-owners
"""


def _readme(brand: str, name: str) -> str:
    return f"""\
# {name} brand

This repo holds {name}'s approved brand decisions for Brand OS.

- `brands/{brand}/core.yaml`: the brand's values. It starts as a copy of an invented sample: replace every value
  and reason.
- `brands/{brand}/patterns.yaml`: patterns for recurring jobs, written by a person.
- `company.yaml`: the people who work on the brand. Fill in the founder's name.
- `brandos.toml`: company settings, such as rules switched off and stricter thresholds.
- `rules/`: the company's own rules.

Check everything with `brandos validate`. Add a sub-brand with `brandos brand new <id> --extends {brand}`.
Agents propose changes; only a person approves them, with `brandos approve` in their own terminal.
"""


def default_name(brand: str) -> str:
    """A readable name from a brand id: acme-kids -> Acme Kids."""
    return " ".join(part.capitalize() for part in brand.replace("_", "-").split("-") if part)


def _check_empty(target: Path) -> None:
    if not target.is_dir():
        raise BrandError(f"{target} is not a folder")
    if found := sorted(p.name for p in target.iterdir() if p.name not in IGNORED_IN_EMPTY):
        shown = ", ".join(found[:5]) + (", ..." if len(found) > 5 else "")
        raise BrandError(f"{target} is not empty ({shown}); run brandos init in an empty folder")


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def init(target: Path, brand: str, name: str) -> list[Path]:
    """Lay out a company brand repo in the empty folder `target` with one brand. Returns every file made.

    Inputs are checked before the first write. The store writes company.yaml and the brand's files; this module
    writes the rest, with brandos.toml last, so a folder that stops part way is never taken for a company root.
    """
    target = Path(target)
    _check_empty(target)
    if outer := find_company_root(target):  # CEO decision: no company repo nested in another
        if not target.resolve().is_relative_to(outer):
            raise BrandError(f"BRANDOS_CONFIG names the company repo at {outer}; unset it to start a new repo here")
        raise BrandError(f"{target} is inside the company repo at {outer}; add a brand there with brandos brand new, "
                         "or run brandos init outside it")
    if not SLUG.fullmatch(brand):
        raise BrandError(f"'{brand}' is not a valid brand id (lower case letters, digits, - and _)")
    try:
        company = Company.model_validate({"schema_version": SCHEMA_VERSION, "name": name, "people": [PLACEHOLDER_PERSON]})
    except ValidationError as e:
        raise BrandError(f"company.yaml: {errors_text(e)}") from None
    store = Store(company=target)  # named, so nothing is discovered from above the new repo
    if not (template := store.root / "brands" / "sample" / "core.yaml").is_file():
        raise BrandError(f"the starting template {template} is missing; reinstall Brand OS or set BRANDOS_HOME")
    made = [store.new_company(target, company), store.new(brand, name), store.new_patterns(brand)]
    for rel, text in ((f"{BRANDS}/{brand}/{PROJECTS}/{GITKEEP}", ""), (f"{RULES}/README.md", RULES_README), (".github/workflows/brand.yml", WORKFLOW),
                      ("CODEOWNERS", CODEOWNERS), ("README.md", _readme(brand, name)), (CONFIG_FILE, BRANDOS_TOML)):
        _write(target / rel, text)
        made.append(target / rel)
    return made


def new_brand(store: Store, brand: str, name: str, extends: str | None = None) -> Path:
    """Add a brand, or a sub-brand holding only extends and its name, to the company repo the store is in."""
    if store.company_root is None:
        raise BrandError("no company repo here (no brandos.toml in this folder or above it, up to the git root); "
                         "run brandos init first, or use brandos new for a project's own brands")
    path = store.new(brand, name, extends)
    _write(path.parent / PROJECTS / GITKEEP, "")
    return path

