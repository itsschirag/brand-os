"""Approved and discouraged earlier work for a review (FR-P2-16, ADR-019). Similar-look search is Phase 4.

Lane C. Pure.
"""
from ..models import Company, MemoryEntry, ReferenceRef


def pick_references(memory: list[MemoryEntry], project: str, pattern: str, source: str, company: Company | None,
                    person: str | None = None) -> tuple[list[ReferenceRef], list[ReferenceRef]]:
    """(approved, discouraged) for a review of `pattern` from `source` ("brand" or "project") in `project`, from the
    brand's own memory index. Only entries of the same pattern from the same source count; for a project pattern,
    only entries of the same project (another project's pattern of the same id is another pattern, CEO ruling 8).
    Entries of projects `person` may not see (policy.visible_projects, BR-P2-07) are left out. Approved: same project
    first, then the rest of the brand, newest first within each, at most contracts.MOST_REFERENCES; rejected: newest
    first, at most contracts.MOST_DISCOURAGED. The first entry for a (project, submission) counts (ADR-015). Each
    carries its decision reason and pattern_source."""
    raise NotImplementedError("lane C: references.pick_references")
