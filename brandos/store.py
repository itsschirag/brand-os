"""Reads and writes brand files. The only code that can change a Core, and the only writer of brand files and
company.yaml (BR-P0-04, ADR-006). Owned by lane C in Wave 1; the seams below were landed by the architect."""
import hashlib
import os
import re
import tempfile
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field, ValidationError

from . import config as settings
from .art import Catalog, Dialogue
from .checks import check_core
from .color import normalize
from .errors import BrandError
from .home import program_home
from .layout import BRANDS, company_root_beside, find_company_root
from .models import BrandRef, Company, Config, Core, Decision, Finding, Patterns, Proposal, Rule, Slug, Strict, SubBrand, Text

try:
    import fcntl
except ImportError:  # Windows: no advisory locks; single-user use only
    fcntl = None  # type: ignore[assignment]

ROOT = program_home()
LOCAL = Path(".brand-os") / "brands"  # a project's own brands
SECTIONS = ("strategy", "voice", "colors", "type", "art")
ART_KEYS = ("medium", "style", "system")  # art entries a proposal may add
NONE = "(none)"
SLUG = re.compile(r"[a-z][a-z0-9_-]*")
_old_umask = os.umask(0o022)
os.umask(_old_umask)
NEW_FILE_MODE = 0o666 & ~_old_umask


def find_local(start: Path | None = None) -> Path | None:
    """The nearest .brand-os/brands folder in this folder or any parent."""
    here = (start or Path.cwd()).resolve()
    for folder in (here, *here.parents):
        if (folder / LOCAL).is_dir():
            return folder / LOCAL
    return None


def brands_dir(root: Path = ROOT) -> Path:
    """Where brands live, in order: BRANDOS_BRANDS; <company root>/brands when a company root is found (FR-P0-06);
    the nearest .brand-os/brands from the current folder upward; ./.brand-os/brands when BRANDOS_PROJECT is set
    (the plugin); otherwise the bundled brands/ folder."""
    if env := os.environ.get("BRANDOS_BRANDS"):
        return Path(env)
    if company := find_company_root():
        return company / BRANDS
    if found := find_local():
        return found
    if os.environ.get("BRANDOS_PROJECT"):
        return Path.cwd() / LOCAL
    return Path(root) / "brands"


# --- reading and writing YAML -------------------------------------------------------------

class _Loader(getattr(yaml, "CSafeLoader", yaml.SafeLoader)):  # type: ignore[misc]
    """Safe loading that refuses duplicate keys, so a second entry cannot silently replace a locked one."""


def _mapping(loader, node):
    seen = set()
    for key_node, _ in node.value:
        if key_node.tag == "tag:yaml.org,2002:merge":
            continue
        key = loader.construct_object(key_node, deep=True)
        if key in seen:
            raise yaml.constructor.ConstructorError("while reading a mapping", node.start_mark,
                                                    f"found duplicate key '{key}'", key_node.start_mark)
        seen.add(key)
    loader.flatten_mapping(node)
    return loader.construct_mapping(node, deep=True)


_Loader.add_constructor("tag:yaml.org,2002:map", _mapping)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds")


def _read(path: Path):
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise BrandError(f"{path} is missing") from None
    except (OSError, UnicodeDecodeError) as e:
        raise BrandError(f"cannot read {path}: {e}") from None
    try:
        return yaml.load(text, Loader=_Loader)
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None) or getattr(e, "context_mark", None)
        where = f" at line {mark.line + 1}, column {mark.column + 1}" if mark else ""
        problem = getattr(e, "problem", None) or str(e)
        raise BrandError(f"{path} is not valid YAML{where}: {problem}") from None


def _dump(data) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=100)


def _tmp(path: Path, text: str) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(tmp, path.stat().st_mode & 0o777 if path.exists() else NEW_FILE_MODE)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return tmp


def _write(path: Path, data, text: str | None = None) -> None:
    """Replace the file in one step, so a crash never leaves half a file. Keeps the file's permissions."""
    tmp = _tmp(path, _dump(data) if text is None else text)
    try:
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _write_new(path: Path, text: str) -> bool:
    """Create the file only if it does not exist yet, atomically. False if it already exists."""
    tmp = _tmp(path, text)
    try:
        os.link(tmp, path)
        return True
    except FileExistsError:
        return False
    except OSError:  # file systems without hard links
        try:
            with open(path, "x", encoding="utf-8") as f:
                f.write(text)
            return True
        except FileExistsError:
            return False
    finally:
        Path(tmp).unlink(missing_ok=True)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@contextmanager
def _locked(folder: Path):
    """One writer per brand at a time (POSIX advisory lock)."""
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / ".brandos.lock", "a") as f:
        if fcntl:
            fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            if fcntl:
                fcntl.flock(f, fcntl.LOCK_UN)


def errors_text(e: ValidationError) -> str:
    """A short, readable version of a pydantic error."""
    parts = []
    for err in e.errors()[:6]:
        loc = ".".join(str(x) for x in err["loc"])
        msg = err["msg"].removeprefix("Value error, ")
        parts.append(f"{loc}: {msg}" if loc else msg)
    more = len(e.errors()) - 6
    return "; ".join(parts) + (f"; and {more} more" if more > 0 else "")


def _validated(model: type[BaseModel], data, label: str):
    try:
        return model.model_validate(data)
    except ValidationError as e:
        raise BrandError(f"{label}: {errors_text(e)}") from None


def _list(data, label: str) -> list:
    if data is None:
        return []
    if not isinstance(data, list):
        raise BrandError(f"{label} must be a list")
    return data


# --- rule data shapes that only the store checks -------------------------------------------

class Note(Strict):
    id: Slug
    kind: Literal["design", "psychology"]
    p: int = Field(ge=1)
    note: Text
    q: Text


class ConflictSide(Strict):
    rule: Slug | None
    rating: Literal["strong", "moderate", "expert", "weak"]
    basis: Text
    fits: Text


class Conflict(Strict):
    topic: Text
    sides: list[ConflictSide] = Field(min_length=1)
    resolution: Text
    decided_by: Text


class Store:
    def __init__(self, root: Path = ROOT, brands: Path | None = None, company: Path | None = None):
        """root: the program's data (rules, art, template). brands: an explicit brands folder. company: an explicit
        company root (the folder holding brandos.toml); otherwise it is discovered (FR-P0-06, ADR-003)."""
        self.root = Path(root)
        self._brands = Path(brands) if brands else None
        self._company = Path(company) if company else None
        self._rules_cache: tuple | None = None

    @property
    def brands_dir(self) -> Path:
        """Resolved on every use, so brands created after start-up are found."""
        if self._brands:
            return self._brands
        if self._company:
            return self._company / BRANDS
        return brands_dir(self.root)

    # --- company level (seams: ADR-003, ADR-005)
    @property
    def company_root(self) -> Path | None:
        """The company repo root, or None outside a company repo (FR-P0-06, ADR-003). Settings come from the same
        place as the brands: with a named brands folder (brands= or BRANDOS_BRANDS) nothing is discovered from cwd."""
        if self._company:
            return self._company
        named = self._brands or (Path(env) if (env := os.environ.get("BRANDOS_BRANDS")) else None)
        return company_root_beside(named) if named else find_company_root()

    @property
    def config(self) -> Config:
        """The company's brandos.toml, or Config() when there is none (FR-P0-03, BR-P0-03). Every check reads its
        thresholds and switched-off rules from here, however it is reached (BR-P0-02, ADR-005)."""
        return settings.load_config(self.company_root)

    def company(self) -> Company | None:
        """company.yaml validated against this store's brands, or None when there is none (FR-P0-05)."""
        return settings.load_company(self.company_root, self.brands())

    def new_company(self, root: Path, company: Company) -> Path:
        """Create <root>/company.yaml; refuse when it exists (FR-P0-11, BR-P0-04). Used by brandos init.

        STUB (lane C).
        """
        raise NotImplementedError("Store.new_company: lane C")

    # --- brands
    def _dir(self, brand: str) -> Path:
        if not isinstance(brand, str) or not SLUG.fullmatch(brand):
            raise BrandError(f"'{brand}' is not a valid brand id (lower case letters, digits, - and _)")
        path = self.brands_dir / brand
        if not (path / "core.yaml").is_file():
            raise BrandError(f"no brand '{brand}' in {self.brands_dir}; available: {', '.join(self.brands()) or 'none'}")
        return path

    def brands(self) -> list[str]:
        return sorted(p.parent.name for p in self.brands_dir.glob("*/core.yaml")
                      if SLUG.fullmatch(p.parent.name) and p.is_file())

    def new(self, brand: str, name: str, extends: str | None = None) -> Path:
        """Start a brand from the sample's shape. A person must then replace every value.

        With extends: a sub-brand file holding only schema_version, id, name, version and extends (FR-P0-12);
        the parent must exist. STUB (lane C) for extends.
        """
        if extends is not None:
            raise NotImplementedError("Store.new(extends=...): lane C")
        if not SLUG.fullmatch(brand):
            raise BrandError(f"'{brand}' is not a valid brand id (lower case letters, digits, - and _)")
        template = self.root / "brands" / "sample" / "core.yaml"
        if not template.is_file():
            raise BrandError(f"the starting template {template} is missing; reinstall Brand OS or set BRANDOS_HOME")
        data = _read(template)
        data.update(id=brand, name=name, version="0.1")
        _validated(Core, data, "new brand")
        path = self.brands_dir / brand / "core.yaml"
        header = "# Starting values copied from the invented sample. Replace every value and reason.\n"
        if not _write_new(path, header + _dump(data)):
            raise BrandError(f"brand '{brand}' already exists at {path}")
        return path

    def core(self, brand: str) -> Core:
        path = self._dir(brand) / "core.yaml"
        raw = _read(path)
        if isinstance(raw, dict) and "extends" in raw:  # lane C replaces this with resolution (FR-P0-08, ADR-004)
            raise BrandError(f"{path} is a sub-brand (extends: {raw['extends']}); sub-brands need a newer Brand OS")
        core = _validated(Core, raw, str(path))
        if core.id != brand:
            raise BrandError(f"{path} has id '{core.id}' but is in folder '{brand}'")
        return core

    def own(self, brand: str) -> Core | SubBrand:
        """The brand's core.yaml exactly as stored: a Core for a main brand, a SubBrand for a sub-brand. Every write
        path starts from this, never from core(), so a resolved view is never written (FR-P0-08, ADR-004).

        STUB (lane C).
        """
        raise NotImplementedError("Store.own: lane C")

    def lineage(self, brand: str) -> list[BrandRef]:
        """The brand and each ancestor with the version read, child first (FR-P0-10). Every adapter output for a
        brand names these. A main brand gives one entry.

        Lane C adds the ancestors of a sub-brand.
        """
        core = self.core(brand)
        return [BrandRef(id=core.id, version=core.version)]

    def projects(self, brand: str) -> list[str]:
        """Project ids: folders under <brand>/projects/ whose names are valid slugs, sorted (FR-P0-07).

        STUB (lane C).
        """
        raise NotImplementedError("Store.projects: lane C")

    def migrate(self, brand: str | None = None) -> list[Path]:
        """Upgrade the brand's files (or every brand's, and company.yaml) to SCHEMA_VERSION in place, keeping a copy
        of each changed file in history/. Returns the files changed; empty when current. A newer schema_version
        than this program knows is a BrandError (FR-P0-14).

        STUB (lane C).
        """
        raise NotImplementedError("Store.migrate: lane C")

    def edited_by_hand(self, brand: str) -> str | None:
        """A warning if core.yaml differs from what the last decision wrote."""
        last = next((d for d in reversed(self.decisions(brand)) if d.core_sha256), None)
        if not last:
            return None
        text = (self._dir(brand) / "core.yaml").read_text(encoding="utf-8")
        if _sha(text) != last.core_sha256:
            return f"core.yaml was changed outside an approval since version {last.version} ({last.date})"
        return None

    # --- rules
    def _rule_files(self) -> tuple[list[Path], list[Path], Path]:
        folder = self.root / "rules"
        if not folder.is_dir():
            raise BrandError(f"no rules folder at {folder}; set BRANDOS_HOME to the Brand OS folder "
                             "or install it with pip install -e")
        files = sorted(folder.glob("*.yaml"))
        if not files:
            raise BrandError(f"no rule files in {folder}")
        files += settings.company_rule_files(self.company_root, self.config)  # FR-P0-04
        return files, sorted((folder / "evidence").glob("*.yaml")), folder / "conflicts" / "conflicts.yaml"

    def _load_rules(self) -> tuple[list[Rule], list[Conflict]]:
        files, note_files, conflicts_file = self._rule_files()
        everything = [*files, *note_files] + ([conflicts_file] if conflicts_file.exists() else [])
        key = tuple((str(f), f.stat().st_mtime_ns, f.stat().st_size) for f in everything)
        if self._rules_cache and self._rules_cache[0] == key:
            return self._rules_cache[1], self._rules_cache[2]

        rules: list[Rule] = []
        where: dict[str, str] = {}
        for f in files:
            data = _read(f)
            if not isinstance(data, list) or not data:
                raise BrandError(f"{f} must be a non-empty list of rules")
            for i, raw in enumerate(data, 1):
                rid = raw.get("id", "?") if isinstance(raw, dict) else "?"
                rule = _validated(Rule, raw, f"{f.name}, rule {i} ({rid})")
                if rule.id in where:
                    raise BrandError(f"rule id '{rule.id}' is used twice: in {where[rule.id]} and {f.name}")
                where[rule.id] = f.name
                rules.append(rule)

        notes: dict[str, str] = {}
        for f in note_files:
            for i, raw in enumerate(_list(_read(f), str(f)), 1):
                note = _validated(Note, raw, f"{f.name}, note {i}")
                if note.id in notes:
                    raise BrandError(f"evidence note '{note.id}' is used twice: in {notes[note.id]} and {f.name}")
                notes[note.id] = f.name

        by_id = {r.id: r for r in rules}
        for r in rules:
            if missing := set(r.sources) - notes.keys():
                raise BrandError(f"rule '{r.id}' cites unknown notes: {', '.join(sorted(missing))}")
            if r.evidence in ("research", "expert_opinion") and not r.sources:
                raise BrandError(f"rule '{r.id}' is labelled {r.evidence} but has no sources")
            if r.id in r.conflicts_with:
                raise BrandError(f"rule '{r.id}' lists itself in conflicts_with")
            for other in r.conflicts_with:
                if other not in by_id:
                    raise BrandError(f"rule '{r.id}' conflicts with unknown rule '{other}'")
                if r.id not in by_id[other].conflicts_with:
                    raise BrandError(f"rule '{r.id}' conflicts with '{other}', but '{other}' does not list '{r.id}'")
            if r.conflicts_with and not r.applies_when:
                raise BrandError(f"rule '{r.id}' is in a conflict, so it needs applies_when")

        conflicts: list[Conflict] = []
        if conflicts_file.exists():
            for i, raw in enumerate(_list(_read(conflicts_file), str(conflicts_file)), 1):
                c = _validated(Conflict, raw, f"conflicts.yaml, topic {i}")
                named = [s.rule for s in c.sides if s.rule]
                for rid in named:
                    if rid not in by_id:
                        raise BrandError(f"conflicts.yaml topic '{c.topic}' names unknown rule '{rid}'")
                for a in named:
                    for b in named:
                        if a != b and b not in by_id[a].conflicts_with:
                            raise BrandError(f"conflicts.yaml pairs '{a}' and '{b}', but '{a}' does not list '{b}' in conflicts_with")
                conflicts.append(c)

        self._rules_cache = (key, rules, conflicts)
        return rules, conflicts

    def rules(self, stage: str | None = None, engine: str | None = None) -> list[Rule]:
        """Switched-on rules (FR-P0-03), filtered by stage and engine."""
        rules, _ = self._load_rules()
        config = self.config
        settings.check_rule_ids(config, {r.id for r in rules})
        return [r for r in settings.active_rules(rules, config) if (not stage or stage in r.stages) and (not engine or engine in r.engines)]

    def conflicts(self, rule_ids: set[str] | None = None) -> list[Conflict]:
        """Rated disagreements between rules, optionally only those touching the given rules."""
        _, conflicts = self._load_rules()
        if rule_ids is None:
            return conflicts
        return [c for c in conflicts if any(s.rule in rule_ids for s in c.sides)]

    def folder(self, brand: str) -> Path:
        """The brand's own folder, for files it references."""
        return self._dir(brand)

    def patterns(self, brand: str) -> Patterns | None:
        """The brand's patterns, or None if it has no patterns.yaml. A person writes this file."""
        path = self._dir(brand) / "patterns.yaml"
        if not path.exists():
            return None
        found = _validated(Patterns, _read(path), str(path))
        core, rule_ids = self.core(brand), {r.id for r in self._load_rules()[0]}  # a pattern may name a rule that is off
        ids = [p.id for p in found.patterns]
        if len(ids) != len(set(ids)):
            raise BrandError("patterns.yaml has duplicate pattern ids")
        for p in found.patterns:
            for kind, used, known in (("colors", p.colors, core.colors), ("fonts", p.fonts, core.type), ("rules", p.rules, rule_ids)):
                if unknown := set(used) - set(known):
                    raise BrandError(f"pattern '{p.id}' {kind} not in the brand: {', '.join(sorted(unknown))}")
        return found

    def art(self):
        """The art catalog and dialogue."""
        folder = self.root / "art"
        if not folder.is_dir():
            raise BrandError(f"no art folder at {folder}; set BRANDOS_HOME to the Brand OS folder")
        return (_validated(Catalog, _read(folder / "forms.yaml"), "art/forms.yaml"),
                _validated(Dialogue, _read(folder / "dialogue.yaml"), "art/dialogue.yaml"))

    # --- decisions and proposals
    def decisions(self, brand: str) -> list[Decision]:
        path = self._dir(brand) / "decisions.yaml"
        if not path.exists():
            return []
        return [_validated(Decision, d, f"{path}, entry {i}") for i, d in enumerate(_list(_read(path), str(path)), 1)]

    def retired_colors(self, brand: str) -> dict[str, str]:
        """Old color values and the color each one used to be."""
        live = {c.value for c in self.core(brand).colors.values()}
        return {d.old_value: d.path.split(".")[1] for d in self.decisions(brand)
                if d.outcome == "approved" and d.path.startswith("colors.") and d.old_value not in live}

    def _proposal_files(self, brand: str) -> list[Path]:
        return sorted((self._dir(brand) / "proposals").glob("p*.yaml"))

    def proposals(self, brand: str, status: str | None = "open") -> list[Proposal]:
        found = [_validated(Proposal, _read(p), str(p)) for p in self._proposal_files(brand)]
        return [p for p in found if status is None or p.status == status]

    def _options(self, core: Core) -> str:
        options = [f"{s}.{k}" for s in SECTIONS for k in getattr(core, s)]
        options += [f"art.{k}" for k in ART_KEYS if k not in core.art]
        return ", ".join(options)

    def _with_value(self, core: Core, path: str, value: str, reason: str = "set by proposal") -> tuple[Core, str, str]:
        """Return a validated copy with one value changed, the old value and its status."""
        section, dot, key = path.partition(".")
        if not dot or section not in SECTIONS or not SLUG.fullmatch(key):
            raise BrandError(f"'{path}' is not a value path; choose one of: {self._options(core)}")
        data = core.model_dump()
        if section == "art" and key in ART_KEYS and key not in core.art:
            data["art"][key] = {"value": value, "status": "flexible", "reason": reason}
            return _validated(Core, data, path), NONE, "flexible"
        if key not in getattr(core, section):
            raise BrandError(f"cannot change '{path}'; choose one of: {self._options(core)}")
        item = getattr(core, section)[key]
        data[section][key]["value"] = value
        return _validated(Core, data, path), item.value, item.status

    def propose(self, brand: str, path: str, new_value: str, reason: str, evidence: list[str], proposed_by: str) -> Proposal:
        """Record a suggested change. The Core itself is untouched."""
        folder, core = self._dir(brand), self.core(brand)
        if not isinstance(reason, str) or not reason.strip():
            raise BrandError("a reason is required")
        if not isinstance(path, str) or path.count(".") != 1:
            raise BrandError(f"'{path}' is not a value path; choose one of: {self._options(core)}")
        if path.startswith("colors."):
            new_value = normalize(new_value)
        if path in ("art.medium", "art.style"):
            catalog, _ = self.art()
            forms = catalog.mediums if path == "art.medium" else catalog.styles
            if new_value not in {f.id for f in forms}:
                raise BrandError(f"{path} must be a {path[4:]} id from art/forms.yaml, such as {forms[0].id}")
        changed, old, status = self._with_value(core, path, new_value, reason)
        if new_value == old:
            raise BrandError(f"{path} is already {old}")
        evidence = [e.strip() for e in evidence if isinstance(e, str) and e.strip()]
        if status == "locked" and not evidence:
            raise BrandError(f"{path} is locked, so the proposal needs evidence")
        fields: dict[str, Any] = {"path": path, "old_value": old, "new_value": new_value, "reason": reason.strip(),
                                  "evidence": evidence, "proposed_by": proposed_by, "created": _now(),
                                  "base_version": core.version, "findings": check_core(changed, self.config)}
        _validated(Proposal, {"id": "p0000", **fields}, "proposal")
        with _locked(folder):
            taken = [int(m.group(1)) for f in self._proposal_files(brand) if (m := re.fullmatch(r"p(\d+)", f.stem))]
            n = max(taken, default=0) + 1
            while True:
                proposal = Proposal(id=f"p{n:04d}", **fields)
                if _write_new(folder / "proposals" / f"{proposal.id}.yaml", _dump(proposal.model_dump())):
                    return proposal
                n += 1

    def _get(self, brand: str, proposal_id: str) -> Proposal:
        if not isinstance(proposal_id, str) or not re.fullmatch(r"p\d+", proposal_id):
            raise BrandError(f"'{proposal_id}' is not a proposal id such as p0001")
        path = self._dir(brand) / "proposals" / f"{proposal_id}.yaml"
        if not path.is_file():
            raise BrandError(f"no proposal '{proposal_id}'")
        return _validated(Proposal, _read(path), str(path))

    def _open(self, brand: str, proposal_id: str) -> Proposal:
        p = self._get(brand, proposal_id)
        if p.status != "open":
            raise BrandError(f"proposal '{proposal_id}' is already {p.status}")
        return p

    def preview(self, brand: str, proposal_id: str) -> tuple[Proposal, Core, str, list[Finding]]:
        """Re-check a proposal against the Core as it is now."""
        p, core = self._open(brand, proposal_id), self.core(brand)
        changed, current, status = self._with_value(core, p.path, p.new_value, p.reason)
        later = [d for d in self.decisions(brand) if d.outcome != "rejected" and d.date >= p.created
                 and d.path in (p.path, "*")]
        if current != p.old_value or later:
            raise BrandError(f"{p.path} has changed since {p.id} was made; reject it and propose it again")
        changed.version = self._next_version(core, status)
        return p, changed, status, check_core(changed, self.config)

    @staticmethod
    def _next_version(core: Core, status: str) -> str:
        major, minor = map(int, core.version.split("."))
        return f"{major + 1}.0" if status == "locked" else f"{major}.{minor + 1}"

    def _snapshot(self, folder: Path, core: Core) -> None:
        """Keep a copy of a version in history/, never overwriting an older copy."""
        text = _dump(core.model_dump())
        for n in range(1, 1000):
            name = f"core-{core.version}.yaml" if n == 1 else f"core-{core.version}-{n}.yaml"
            path = folder / "history" / name
            if path.exists() and path.read_text(encoding="utf-8") == text:
                return
            if _write_new(path, text):
                return
        raise BrandError(f"too many history copies of version {core.version}")

    def _append_decision(self, folder: Path, brand: str, decision: Decision) -> None:
        _write(folder / "decisions.yaml", [d.model_dump(exclude_none=True) for d in [*self.decisions(brand), decision]])

    def approve(self, brand: str, proposal_id: str, decided_by: str) -> Core:
        """Apply a proposal. Safe to run again if an earlier attempt stopped part-way."""
        folder = self._dir(brand)
        with _locked(folder):
            p = self._get(brand, proposal_id)
            done = next((d for d in self.decisions(brand) if d.proposal == p.id and d.outcome == "approved"), None)
            if done:  # finish an approval that was interrupted
                core = self.core(brand)
                if core.version != done.version:
                    changed, _, _ = self._with_value(core, p.path, p.new_value, p.reason)
                    changed.version = done.version
                    _write(folder / "core.yaml", None, _dump(changed.model_dump()))
                    core = changed
                if p.status != "approved":
                    _write(folder / "proposals" / f"{p.id}.yaml", {**p.model_dump(), "status": "approved"})
                    return core
                raise BrandError(f"proposal '{p.id}' is already approved")
            old = self.core(brand)
            p, changed, _, findings = self.preview(brand, proposal_id)
            if errors := [f.message for f in findings if f.severity == "error"]:
                raise BrandError("must-pass checks fail: " + "; ".join(errors))
            text = _dump(changed.model_dump())
            decision = Decision(proposal=p.id, path=p.path, old_value=p.old_value, new_value=p.new_value, reason=p.reason,
                                evidence=p.evidence, proposed_by=p.proposed_by, decided_by=decided_by, date=_now(),
                                version=changed.version, core_sha256=_sha(text))
            self._snapshot(folder, old)
            self._append_decision(folder, brand, decision)  # the decision is the journal entry
            _write(folder / "core.yaml", None, text)
            _write(folder / "proposals" / f"{p.id}.yaml", {**p.model_dump(), "status": "approved"})
            return changed

    def reject(self, brand: str, proposal_id: str, decided_by: str = "unknown", reason: str = "rejected") -> None:
        folder = self._dir(brand)
        with _locked(folder):
            p, core = self._open(brand, proposal_id), self.core(brand)
            self._append_decision(folder, brand, Decision(
                proposal=p.id, outcome="rejected", path=p.path, old_value=p.old_value, new_value=p.new_value,
                reason=reason, evidence=p.evidence, proposed_by=p.proposed_by, decided_by=decided_by, date=_now(),
                version=core.version))
            _write(folder / "proposals" / f"{p.id}.yaml", {**p.model_dump(), "status": "rejected"})

    def history(self, brand: str) -> list[str]:
        """Versions that can be restored."""
        files = (self._dir(brand) / "history").glob("core-*.yaml")
        return sorted({re.sub(r"-\d+$", "", f.stem.removeprefix("core-")) for f in files},
                      key=lambda v: tuple(map(int, v.split("."))))

    def rollback_preview(self, brand: str, version: str) -> tuple[Core, Core, list[Finding]]:
        """The current core, the restored core with its new version number, and its checks."""
        folder, current = self._dir(brand), self.core(brand)
        if version not in self.history(brand):
            raise BrandError(f"no saved version '{version}'; available: {', '.join(self.history(brand)) or 'none'}")
        target = _validated(Core, _read(folder / "history" / f"core-{version}.yaml"), f"history version {version}")
        seen = [current.version, *(d.version for d in self.decisions(brand)), *self.history(brand)]
        target.version = f"{max(int(v.split('.')[0]) for v in seen) + 1}.0"  # always move forward
        return current, target, check_core(target, self.config)

    def rollback(self, brand: str, version: str, decided_by: str, reason: str) -> Core:
        """Restore a saved version as a new, higher version. Open proposals made before it become stale."""
        folder = self._dir(brand)
        with _locked(folder):
            current, target, _ = self.rollback_preview(brand, version)
            text = _dump(target.model_dump())
            self._snapshot(folder, current)
            self._append_decision(folder, brand, Decision(
                proposal="rollback", outcome="rolled_back", path="*", old_value=current.version, new_value=version,
                reason=reason, decided_by=decided_by, date=_now(), version=target.version, core_sha256=_sha(text)))
            _write(folder / "core.yaml", None, text)
            return target
