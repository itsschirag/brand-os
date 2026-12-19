"""What every connector returns for a brand: plain functions over a Store that build result dicts.

The MCP adapter, the CLI and any later connector call these, so a check gives one result however it is reached
(BR-P0-02, ADR-001). Connectors only parse arguments, map errors and move bytes. Nothing here imports mcp, decides
on a proposal or writes a file.

Every result about one brand names the brand, the version read and its lineage, child first (FR-P0-10).
"""
from collections.abc import Iterable, Mapping
from typing import Any

from pydantic import ValidationError

from .checks import check_core
from .checks import check_design as run_design_checks
from .errors import BrandError
from .models import DesignPair, Finding
from .store import Store, errors_text

SECTIONS = ("strategy", "voice", "colors", "type", "pairs", "competitors", "art")
COMPACT_RULE_KEYS = {"id", "kind", "level", "judge", "rule", "applies_when", "conflicts_with"}
NOT_CHECKED_BY_DESIGN = "color-blind confusion, layout, imagery, wording and anything you did not pass in"


def lineage(store: Store, brand: str) -> list[dict[str, str]]:
    """The brand and each ancestor with the version read, child first."""
    return [ref.model_dump() for ref in store.lineage(brand)]


def _about(store: Store, brand: str, version: str) -> dict[str, Any]:
    return {"brand": brand, "version": version, "lineage": lineage(store, brand)}


def report(findings: list[Finding]) -> dict[str, Any]:
    return {"passed": not any(f.severity == "error" for f in findings), "findings": [f.model_dump() for f in findings]}


def brand_list(store: Store) -> dict[str, Any]:
    return {"brands": store.brands(), "folder": str(store.brands_dir)}


def brand_view(store: Store, brand: str, section: str = "all") -> dict[str, Any]:
    """The resolved brand, or one section of it, or its decisions."""
    core = store.core(brand)
    about = _about(store, brand, core.version)
    if section == "decisions":
        return {**about, "decisions": [d.model_dump(exclude_none=True) for d in store.decisions(brand)]}
    data = core.model_dump()
    if section == "all":
        return {**data, **about}
    if section not in SECTIONS:
        raise BrandError(f"unknown section '{section}'; use all, decisions or one of: {', '.join(SECTIONS)}")
    return {**about, section: data[section]}


def tokens(store: Store, brand: str) -> dict[str, Any]:
    """Approved colors and fonts as design tokens (W3C design-token shape)."""
    core = store.core(brand)
    return {
        **_about(store, brand, core.version),
        "tokens": {
            "color": {k: {"$type": "color", "$value": c.value, "$description": f"{c.role}, {c.status}"} for k, c in core.colors.items()},
            "font": {k: {"$type": "fontFamily", "$value": t.value} for k, t in core.type.items()},
        },
    }


def palette_report(store: Store, brand: str) -> dict[str, Any]:
    """The brand's own palette checked for contrast, color-blindness and closeness to competitors."""
    core = store.core(brand)
    return {**report(check_core(core, store.config)), **_about(store, brand, core.version)}


def design_pairs(pairs: Iterable[Mapping[str, Any]]) -> list[DesignPair]:
    """Validate foreground/background pairs read from a design, naming every bad one by its position."""
    checked, bad = [], []
    for i, p in enumerate(pairs):
        try:
            checked.append(DesignPair.model_validate(dict(p)))
        except ValidationError as e:
            bad.append(f"pairs[{i}] {errors_text(e)}")
    if bad:
        raise BrandError("; ".join(bad))
    return checked


def design_report(store: Store, brand: str, colors: list[str], pairs: list[DesignPair], fonts: list[str]) -> dict[str, Any]:
    """Values read from a real design checked against the brand. Colors or fonts outside the brand fail."""
    if not (colors or pairs or fonts):
        raise BrandError("nothing to check: give colors, pairs or fonts read from the design")
    core = store.core(brand)
    findings = run_design_checks(core, store.retired_colors(brand), colors, pairs, fonts, store.config)
    return {**report(findings), **_about(store, brand, core.version), "not_checked": NOT_CHECKED_BY_DESIGN}


def rules_view(store: Store, stage: str | None = None, engine: str | None = None, ids: list[str] | None = None,
               detail: bool = False) -> dict[str, Any]:
    """Switched-on rules for a stage and/or engine, compact unless ids or detail ask for the full rules."""
    rules = store.rules(stage, engine)
    if ids:
        every = store.rules()
        wanted = set(ids)
        if unknown := wanted - {r.id for r in every}:
            raise BrandError(f"unknown rule ids: {', '.join(sorted(unknown))}")
        rules = [r for r in every if r.id in wanted]
    full = bool(ids) or detail
    out = [r.model_dump(exclude_none=True, exclude_defaults=not full, include=None if full else COMPACT_RULE_KEYS) for r in rules]
    conflicts = [c.model_dump() for c in store.conflicts({r.id for r in rules})]
    return {"count": len(out), "rules": out, "conflicts": conflicts,
            **({} if full else {"more": "call get_rules with ids=[...] for check, why, evidence and sources"})}


def patterns_view(store: Store, brand: str, task: str | None = None, channel: str | None = None,
                  engine: str | None = None) -> dict[str, Any]:
    """The brand's patterns for recurring jobs, filtered by task, channel and engine."""
    found = store.patterns(brand)
    if not found:
        return {"patterns": [], "message": f"brand '{brand}' has no patterns yet; a person writes them in patterns.yaml"}
    keep = [p for p in found.patterns if (not task or task in p.tasks) and (not channel or channel in p.channels)
            and (not engine or p.engine == engine)]
    return {"version": found.version, "patterns": [p.model_dump() for p in keep],
            "available": [{"id": p.id, "tasks": p.tasks, "channels": p.channels} for p in found.patterns] if not keep else []}


def art_catalog(store: Store, kind: str = "both", group: str | None = None) -> dict[str, Any]:
    """Art mediums and styles; group filters mediums only."""
    catalog, _ = store.art()
    groups = sorted({f.group for f in catalog.mediums if f.group})
    if group and group not in groups:
        raise BrandError(f"unknown group '{group}'; use one of: {', '.join(groups)}")
    out: dict[str, Any] = {}
    if kind in ("mediums", "both"):
        out["mediums"] = [f.model_dump(exclude_defaults=True) for f in catalog.mediums if not group or f.group == group]
    if kind in ("styles", "both"):
        out["styles"] = [f.model_dump(exclude_defaults=True) for f in catalog.styles]
    return {**out, "groups": groups, "basis": "General art knowledge and our judgment."}
