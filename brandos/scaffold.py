"""`brandos init` and `brandos brand new`: lay out a company brand repo (FR-P0-11, FR-P0-12).

Brand files and company.yaml come only from the store (Store.new_company, Store.new), so they are validated before
they exist (BR-P0-04, ADR-006). This module writes the rest - brandos.toml, the rules folder's README, the CI
workflow, CODEOWNERS and the README - with Path.write_text and Path.mkdir only; the single-writer gate allows
nothing else here. Nothing here approves, rejects or rolls back (BR-P0-01).
"""
import os
import re
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from .errors import BrandError
from .layout import BRANDS, CONFIG_ENV, CONFIG_FILE, PROJECTS, RULES, find_company_root
from .models import SCHEMA_VERSION, Company, Slug
from .store import Store, errors_text

# A folder that holds only these may still be initialised: `git init` first is the usual order.
IGNORED_IN_EMPTY = {".git"}
GITKEEP = ".gitkeep"  # git keeps no empty folder, so projects/ holds this empty file (CEO decision)
MARKDOWN_ACTIVE = re.compile(r"([\\`*_\[\]<>#|!])")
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
      - run: pip install brandos   # pin the version your team uses, such as brandos==0.4.0
      - run: brandos validate
"""

CODEOWNERS = """\
# Changes to the brand and to the people list need a review from the brand's owners.
# Replace @your-org/brand-owners with real GitHub users or teams.
/brands/** @your-org/brand-owners
/company.yaml @your-org/brand-owners
"""


def markdown_text(value: str) -> str:
    """Text shown as itself in Markdown: every Markdown-active character escaped, so a value cannot become a link,
    an image, HTML or a heading."""
    return MARKDOWN_ACTIVE.sub(r"\\\1", value)


def _readme(brand: str, name: str) -> str:
    name = markdown_text(name)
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


def _enclosing_repo(target: Path) -> Path | None:
    """The nearest folder above target holding brandos.toml, checked up to and including $HOME (or up to / when the
    target is outside $HOME), with or without a git root. Discovery (layout.find_company_root) stops at the git root;
    this check does not, so a new repo is never nested in another one (CEO decision)."""
    try:
        home = Path.home().resolve()
    except (RuntimeError, KeyError):
        home = None
    for folder in target.resolve().parents:
        if (folder / CONFIG_FILE).is_file():
            return folder
        if folder == home:
            return None
    return None


def _check_id_and_name(brand: str, name: str) -> Company:
    """The brand id and name checked against the schema before anything is written: the company.yaml for them."""
    try:
        TypeAdapter(Slug).validate_python(brand)
    except ValidationError:
        raise BrandError(f"'{brand}' is not a valid brand id (lower case letters, digits, - and _; at most 80 "
                         "characters)") from None
    try:  # Company.name (a single line) is stricter than Core.name, so a name it accepts fits both
        return Company.model_validate({"schema_version": SCHEMA_VERSION, "name": name, "people": [PLACEHOLDER_PERSON]})
    except ValidationError as e:
        raise BrandError(f"company.yaml: {errors_text(e)}") from None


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
    if os.environ.get(CONFIG_ENV):
        raise BrandError(f"{CONFIG_ENV} names the company repo at {find_company_root(target)}; unset it to start a new "
                         "repo here")
    if outer := _enclosing_repo(target):
        raise BrandError(f"{target} is inside the company repo at {outer}; add a brand there with brandos brand new, "
                         "or run brandos init outside it")
    company = _check_id_and_name(brand, name)
    store = Store(company=target)  # named, so nothing is discovered from above the new repo
    if not (template := store.root / "brands" / "sample" / "core.yaml").is_file():
        raise BrandError(f"the starting template {template} is missing; reinstall Brand OS or set BRANDOS_HOME")
    made = [store.new_company(target, company), store.new(brand, name), store.new_patterns(brand)]
    for rel, text in ((f"{BRANDS}/{brand}/{PROJECTS}/{GITKEEP}", ""), (f"{RULES}/README.md", RULES_README), (".github/workflows/brand.yml", WORKFLOW),
                      ("CODEOWNERS", CODEOWNERS), ("README.md", _readme(brand, name)), (".gitignore", ".brandos-tmp/\n"), (CONFIG_FILE, BRANDOS_TOML)):
        _write(target / rel, text)
        made.append(target / rel)
    return made


def new_brand(store: Store, brand: str, name: str, extends: str | None = None) -> Path:
    """Add a brand, or a sub-brand holding only extends and its name, to the company repo the store is in."""
    root, brands = store.company_root, store.brands_dir
    if root is None and os.environ.get("BRANDOS_BRANDS") and (found := find_company_root()):
        root = found  # the repo the person stands in, which BRANDOS_BRANDS hides from the store
    if root is None:
        raise BrandError("no company repo here (no brandos.toml in this folder or above it, up to the git root); "
                         "run brandos init first, or use brandos new for a project's own brands")
    if brands.resolve() != (root / BRANDS).resolve():  # only <company root>/brands, never another folder
        raise BrandError(f"BRANDOS_BRANDS points to {brands} but the company repo at {root} keeps brands in "
                         f"{root / BRANDS}; unset it")
    path = store.new(brand, name, extends)
    _write(path.parent / PROJECTS / GITKEEP, "")
    return path

