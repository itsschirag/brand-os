"""Company settings: brandos.toml, company rule folders and company.yaml (FR-P0-03, FR-P0-04, FR-P0-05, ADR-005).

Owned by lane B. Reads only: company.yaml is written by store.py (BR-P0-04). This module must not import store.py
at module level (store.py imports it); import inside a function if a store helper such as _read is needed.
"""
import tomllib
from collections.abc import Iterable
from pathlib import Path
from typing import get_args

from pydantic import BaseModel, ValidationError

from .errors import BrandError
from .layout import COMPANY_FILE, CONFIG_FILE
from .models import Company, Config, Finding, Rule

# brandos.toml by resolved path -> (file stamp, Config). Store.config is read many times per review(); the file is
# parsed again only when its stamp changes (ADR-005: one brandos.toml read per review()).
_cache: dict[Path, tuple[tuple[int, int, int], Config]] = {}


def _read_toml(path: Path) -> dict:
    """The one place brandos.toml is read from disk."""
    try:
        with path.open("rb") as f:
            return tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        raise BrandError(f"{path} is not valid TOML: {e}") from None
    except (OSError, UnicodeDecodeError) as e:
        raise BrandError(f"cannot read {path}: {e}") from None


def _fields(model: type[BaseModel], loc: tuple) -> list[str]:
    """The keys allowed at `loc` inside `model`, for naming them when a key is unknown."""
    for part in loc:
        if isinstance(part, int):  # an item of a list field: its model was taken from the list's type below
            continue
        field = model.model_fields.get(str(part))
        sub = field.annotation if field else None
        sub = next((a for a in get_args(sub) if isinstance(a, type)), sub)  # list[Person] -> Person
        if not (isinstance(sub, type) and issubclass(sub, BaseModel)):
            return []
        model = sub
    return list(model.model_fields)


def _problems(path: Path, model: type[BaseModel], e: ValidationError, name=lambda loc: ".".join(map(str, loc))) -> str:
    """Every problem in a pydantic error, each naming its key, prefixed by the file."""
    parts = []
    for err in e.errors()[:6]:
        loc = err["loc"]
        if err["type"] == "extra_forbidden":
            allowed = _fields(model, loc[:-1])
            parts.append(f"unknown key '{name(loc)}'" + (f" (allowed: {', '.join(allowed)})" if allowed else ""))
        else:
            msg = err["msg"].removeprefix("Value error, ")
            parts.append(f"{name(loc)}: {msg}" if loc else msg)
    more = len(e.errors()) - 6
    return f"{path}: " + "; ".join(parts) + (f"; and {more} more" if more > 0 else "")


def load_config(root: Path | None) -> Config:
    """brandos.toml at the company root as a Config (FR-P0-03). No root or no file: Config(), today's defaults.

    Unknown keys or bad values are a BrandError naming the file and the key. Cached by file stamp (mtime, size,
    inode), so repeated reads within one review() parse the file once; an edited file is read again.
    """
    if root is None:
        return Config()
    path = (Path(root) / CONFIG_FILE).resolve()
    try:
        st = path.stat()
    except FileNotFoundError:
        _cache.pop(path, None)
        return Config()
    stamp = (st.st_mtime_ns, st.st_size, st.st_ino)
    hit = _cache.get(path)
    if hit and hit[0] == stamp:
        return hit[1].model_copy(deep=True)  # callers may not change the cached settings
    data = _read_toml(path)
    try:
        config = Config.model_validate(data)
    except ValidationError as e:
        raise BrandError(_problems(path, Config, e)) from None
    _cache[path] = (stamp, config)
    return config.model_copy(deep=True)


def company_rule_files(root: Path | None, config: Config) -> list[Path]:
    """Rule files (*.yaml) in the company's rule folders, resolved against the root (FR-P0-04).

    Folders keep the order brandos.toml gives; files are sorted within each folder. A folder outside the root
    (including through a link) or missing is a BrandError naming brandos.toml and rules.folders. They load beside the
    built-in rules with the same schema; Store._load_rules refuses an id used twice, which covers a clash with a
    built-in rule.
    """
    if not config.rules.folders:
        return []
    if root is None:
        raise BrandError(f"{CONFIG_FILE}: rules.folders needs a company root to resolve against")
    base = Path(root).resolve()
    where = f"{base / CONFIG_FILE}: rules.folders"
    files: list[Path] = []
    for name in config.rules.folders:
        folder = (base / name).resolve()
        if not folder.is_relative_to(base):
            raise BrandError(f"{where}: '{name}' is outside the company root {base}")
        if folder == base:  # the root holds company.yaml, which is not a rule file
            raise BrandError(f"{where}: '{name}' is the company root itself; name a folder inside it, such as rules")
        if not folder.is_dir():
            raise BrandError(f"{where}: '{name}' is not a folder at {folder}")
        for f in sorted(folder.glob("*.yaml")):
            real = f.resolve()
            if not real.is_relative_to(base):
                raise BrandError(f"{where}: '{name}/{f.name}' links outside the company root {base}")
            if real not in files:
                files.append(real)
    return files


def check_rule_ids(config: Config, known: set[str]) -> None:
    """BrandError naming every id in config.rules.off that is not a loaded rule (FR-P0-03)."""
    if unknown := [i for i in dict.fromkeys(config.rules.off) if i not in known]:
        raise BrandError(f"{CONFIG_FILE}: rules.off names unknown rule ids: {', '.join(unknown)}")


def active_rules(rules: list[Rule], config: Config) -> list[Rule]:
    """The rules that are switched on (FR-P0-03)."""
    off = set(config.rules.off)
    return [r for r in rules if r.id not in off]


def active_findings(findings: list[Finding], config: Config) -> list[Finding]:
    """Findings without those citing a rule that is switched off, so no output cites an off rule (FR-P0-03)."""
    off = set(config.rules.off)
    return [f for f in findings if f.rule not in off]


def load_company(root: Path | None, brand_ids: Iterable[str]) -> Company | None:
    """company.yaml at the company root, validated (FR-P0-05). None when there is no root or no file.

    A BrandError names unknown roles (with the allowed list), duplicate ids, and brand ids not in `brand_ids`.
    Roles are recorded, not enforced, in this wave. // OQ-P0-03 assumption
    """
    if root is None:
        return None
    path = Path(root) / COMPANY_FILE
    if not path.is_file():
        return None
    from .store import _read  # the store's YAML loader: safe, refuses duplicate keys (import here: store imports us)

    data = _read(path)
    if not isinstance(data, dict):
        raise BrandError(f"{path}: must be a mapping with schema_version, name and people")
    people = data.get("people") if isinstance(data.get("people"), list) else []

    def name(loc: tuple) -> str:
        if len(loc) >= 2 and loc[0] == "people" and isinstance(loc[1], int):
            who = people[loc[1]].get("id") if loc[1] < len(people) and isinstance(people[loc[1]], dict) else None
            head = f"people {loc[1] + 1}" + (f" ({who})" if who else "")
            return ".".join([head, *map(str, loc[2:])])
        return ".".join(map(str, loc))

    try:
        company = Company.model_validate(data)
    except ValidationError as e:
        raise BrandError(_problems(path, Company, e, name)) from None
    known = set(brand_ids)
    for p in company.people:
        if unknown := [b for b in p.brands if b not in known]:
            raise BrandError(f"{path}: people '{p.id}'.brands names unknown brands: {', '.join(unknown)}; "
                             f"brands here: {', '.join(sorted(known)) or 'none'}")
    return company
