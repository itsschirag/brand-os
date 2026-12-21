"""A project's patterns: the brand's plus its own, never overriding (FR-P2-03, BR-P2-04, PLAN section 6 rule 1).

Lane C. Pure.
"""
from ..models import Core, Patterns
from .contracts import SourcedPattern


def merge_patterns(brand: list[SourcedPattern], project: Patterns | None, project_id: str, core: Core,
                   rule_ids: set[str]) -> list[SourcedPattern]:
    """The brand's patterns (already sourced, child brand first) followed by the project's own, each marked
    source "project" with holder project_id. BrandError when a project pattern id equals a brand pattern id, when two
    project patterns share an id, or when a project pattern names a colour or font key the resolved core lacks or a
    rule id not in rule_ids."""
    raise NotImplementedError("lane C: patterns.merge_patterns")
