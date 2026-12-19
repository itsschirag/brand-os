"""Reads and writes brand files. The only code that can change a Core."""
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import yaml

from .checks import check_core
from .color import normalize
from .models import Core, Decision, Finding, Patterns, Proposal, Rule

ROOT = Path(os.environ.get("BRANDOS_HOME") or Path(__file__).resolve().parent.parent)
LOCAL = Path(".brand-os") / "brands"  # a project's own brands, used when the folder exists


def brands_dir(root: Path = ROOT) -> Path:
    """Where brands live: BRANDOS_BRANDS, else ./.brand-os/brands if it exists, else the bundled brands/."""
    if env := os.environ.get("BRANDOS_BRANDS"):
        return Path(env)
    return LOCAL.resolve() if LOCAL.is_dir() else Path(root) / "brands"
SECTIONS = ("strategy", "voice", "colors", "type", "art")
ART_KEYS = ("medium", "style", "system")  # art entries a proposal may add
NONE = "(none)"


class BrandError(ValueError):
    """A problem the caller can fix; the message is safe to show."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _read(path: Path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _write(path: Path, data) -> None:
    """Replace the file in one step, so a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            yaml.safe_dump(data, f, sort_keys=False, allow_unicode=True, width=100)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


class Store:
    def __init__(self, root: Path = ROOT, brands: Path | None = None):
        self.root = Path(root)
        self.brands_dir = Path(brands) if brands else brands_dir(self.root)

    def _dir(self, brand: str) -> Path:
        if not re.fullmatch(r"[a-z][a-z0-9_-]*", brand):
            raise BrandError(f"'{brand}' is not a valid brand id")
        path = self.brands_dir / brand
        if not (path / "core.yaml").is_file():
            raise BrandError(f"no brand '{brand}'; available: {', '.join(self.brands()) or 'none'}")
        return path

    def brands(self) -> list[str]:
        return sorted(p.parent.name for p in self.brands_dir.glob("*/core.yaml"))

    def new(self, brand: str, name: str) -> Path:
        """Start a brand from the sample's shape. A person must then replace every value."""
        if not re.fullmatch(r"[a-z][a-z0-9_-]*", brand):
            raise BrandError(f"'{brand}' is not a valid brand id")
        path = self.brands_dir / brand / "core.yaml"
        if path.exists():
            raise BrandError(f"brand '{brand}' already exists at {path}")
        text = (self.root / "brands" / "sample" / "core.yaml").read_text(encoding="utf-8")
        text = text.replace("# Invented brand and competitors, for testing only.",
                            "# Starting values copied from the invented sample. Replace every value and reason.")
        text = re.sub(r"(?m)^id: sample$", f"id: {brand}", text)
        text = re.sub(r"(?m)^name: .*$", "name: " + yaml.safe_dump(name, default_style='"').strip(), text)
        text = re.sub(r'(?m)^version: .*$', 'version: "0.1"', text)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def core(self, brand: str) -> Core:
        core = Core.model_validate(_read(self._dir(brand) / "core.yaml"))
        if core.id != brand:
            raise BrandError(f"core.yaml has id '{core.id}' but is in folder '{brand}'")
        return core

    def rules(self, stage: str | None = None, engine: str | None = None) -> list[Rule]:
        folder = self.root / "rules"
        rules = [Rule.model_validate(r) for f in sorted(folder.glob("*.yaml")) for r in _read(f)]
        notes = {n["id"] for f in (folder / "evidence").glob("*.yaml") for n in _read(f)}
        ids = [r.id for r in rules]
        if len(ids) != len(set(ids)):
            raise BrandError("rules have duplicate ids")
        for r in rules:
            if missing := set(r.sources) - notes:
                raise BrandError(f"rule '{r.id}' cites unknown notes: {', '.join(sorted(missing))}")
            if r.evidence in ("research", "expert_opinion") and not r.sources:
                raise BrandError(f"rule '{r.id}' has no source")
            if unknown := set(r.conflicts_with) - set(ids):
                raise BrandError(f"rule '{r.id}' conflicts with unknown rules: {', '.join(sorted(unknown))}")
        return [r for r in rules if (not stage or stage in r.stages) and (not engine or engine in r.engines)]

    def folder(self, brand: str) -> Path:
        """The brand's own folder, for files it references."""
        return self._dir(brand)

    def patterns(self, brand: str) -> Patterns | None:
        """The brand's patterns, or None if it has no patterns.yaml. A person writes this file."""
        path = self._dir(brand) / "patterns.yaml"
        if not path.exists():
            return None
        found = Patterns.model_validate(_read(path))
        core, rule_ids = self.core(brand), {r.id for r in self.rules()}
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
        from .art import _load
        return _load(self.root)

    def decisions(self, brand: str) -> list[Decision]:
        path = self._dir(brand) / "decisions.yaml"
        return [Decision.model_validate(d) for d in (_read(path) or [])] if path.exists() else []

    def retired_colors(self, brand: str) -> dict[str, str]:
        """Old color values and the color each one used to be."""
        live = {c.value for c in self.core(brand).colors.values()}
        return {d.old_value: d.path.split(".")[1] for d in self.decisions(brand)
                if d.path.startswith("colors.") and d.old_value not in live}

    def proposals(self, brand: str, status: str | None = "open") -> list[Proposal]:
        found = [Proposal.model_validate(_read(p)) for p in sorted((self._dir(brand) / "proposals").glob("*.yaml"))]
        return [p for p in found if status is None or p.status == status]

    @staticmethod
    def _with_value(core: Core, path: str, value: str, reason: str = "set by proposal") -> tuple[Core, str, str]:
        """Return a validated copy with one value changed, the old value and its status."""
        section, _, key = path.partition(".")
        data = core.model_dump()
        if section == "art" and key in ART_KEYS and key not in core.art:
            data["art"][key] = {"value": value, "status": "flexible", "reason": reason}
            return Core.model_validate(data), NONE, "flexible"
        if section not in SECTIONS or key not in getattr(core, section):
            options = [f"{s}.{k}" for s in SECTIONS for k in getattr(core, s)]
            options += [f"art.{k}" for k in ART_KEYS if k not in core.art]
            raise BrandError(f"cannot change '{path}'; choose one of: {', '.join(options)}")
        item = getattr(core, section)[key]
        data[section][key]["value"] = value
        return Core.model_validate(data), item.value, item.status

    def propose(self, brand: str, path: str, new_value: str, reason: str, evidence: list[str], proposed_by: str) -> Proposal:
        """Record a suggested change. The Core itself is untouched."""
        folder = self._dir(brand)
        if path.startswith("colors."):
            new_value = normalize(new_value)
        if path in ("art.medium", "art.style"):
            catalog, _ = self.art()
            forms = catalog.mediums if path == "art.medium" else catalog.styles
            if new_value not in {f.id for f in forms}:
                raise BrandError(f"{path} must be a {path[4:]} id from art/forms.yaml, such as {forms[0].id}")
        changed, old, status = self._with_value(self.core(brand), path, new_value, reason or "set by proposal")
        if new_value == old:
            raise BrandError(f"{path} is already {old}")
        if not reason.strip():
            raise BrandError("a reason is required")
        evidence = [e.strip() for e in evidence if e.strip()]
        if status == "locked" and not evidence:
            raise BrandError(f"{path} is locked, so the proposal needs evidence")
        proposal = Proposal(id=f"p{len(self.proposals(brand, None)) + 1:04d}", path=path, old_value=old, new_value=new_value,
                            reason=reason, evidence=evidence, proposed_by=proposed_by, created=_now(), findings=check_core(changed))
        _write(folder / "proposals" / f"{proposal.id}.yaml", proposal.model_dump())
        return proposal

    def _open(self, brand: str, proposal_id: str) -> Proposal:
        for p in self.proposals(brand):
            if p.id == proposal_id:
                return p
        raise BrandError(f"no open proposal '{proposal_id}'")

    def preview(self, brand: str, proposal_id: str) -> tuple[Proposal, Core, str, list[Finding]]:
        """Re-check a proposal against the Core as it is now."""
        p, core = self._open(brand, proposal_id), self.core(brand)
        changed, current, status = self._with_value(core, p.path, p.new_value, p.reason)
        if current != p.old_value:
            raise BrandError(f"{p.path} has changed since {p.id} was made; propose it again")
        major, minor = map(int, core.version.split("."))
        changed.version = f"{major + 1}.0" if status == "locked" else f"{major}.{minor + 1}"
        return p, changed, status, check_core(changed)

    def approve(self, brand: str, proposal_id: str, decided_by: str) -> Core:
        folder, old = self._dir(brand), self.core(brand)
        p, changed, _, findings = self.preview(brand, proposal_id)
        if errors := [f.message for f in findings if f.severity == "error"]:
            raise BrandError("must-pass checks fail: " + "; ".join(errors))
        decision = Decision(proposal=p.id, path=p.path, old_value=p.old_value, new_value=p.new_value, reason=p.reason,
                            evidence=p.evidence, decided_by=decided_by, date=_now(), version=changed.version)
        _write(folder / "history" / f"core-{old.version}.yaml", old.model_dump())
        _write(folder / "decisions.yaml", [d.model_dump() for d in [*self.decisions(brand), decision]])
        _write(folder / "core.yaml", changed.model_dump())
        _write(folder / "proposals" / f"{p.id}.yaml", {**p.model_dump(), "status": "approved"})
        return changed

    def reject(self, brand: str, proposal_id: str) -> None:
        p = self._open(brand, proposal_id)
        _write(self._dir(brand) / "proposals" / f"{p.id}.yaml", {**p.model_dump(), "status": "rejected"})
