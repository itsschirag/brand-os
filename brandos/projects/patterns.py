"""A project's patterns: the brand's plus its own, never overriding (FR-P2-03, BR-P2-04, PLAN section 6 rule 1).

Built in the waist (CEO ruling 9); integrator-owned. Pure.
"""
from ..errors import BrandError
from ..models import Core, Patterns
from .contracts import SourcedPattern


def merge_patterns(brand: list[SourcedPattern], project: Patterns | None, project_id: str, core: Core,
                   rule_ids: set[str]) -> list[SourcedPattern]:
    """The brand's patterns (already sourced, child brand first) followed by the project's own, each marked
    source "project" with holder project_id. BrandError when a project pattern id equals a brand pattern id, when two
    project patterns share an id, or when a project pattern names a colour or font key the resolved core lacks or a
    rule id not in rule_ids."""
    taken = {s.pattern.id: s.holder for s in brand}
    out = list(brand)
    for p in (project.patterns if project else []):
        if p.id in taken:
            where = "this project" if taken[p.id] == project_id else f"brand '{taken[p.id]}'"
            raise BrandError(f"project pattern '{p.id}' has the id of a pattern in {where}; a project adds patterns, "
                             "it never overrides one")
        for kind, used, known in (("colors", p.colors, core.colors), ("fonts", p.fonts, core.type), ("rules", p.rules, rule_ids)):
            if unknown := sorted(set(used) - set(known)):
                raise BrandError(f"project pattern '{p.id}' {kind} not in the brand: {', '.join(unknown)}")
        taken[p.id] = project_id
        out.append(SourcedPattern(pattern=p, source="project", holder=project_id))
    return out
