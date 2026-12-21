"""Approved and discouraged earlier work for a review (FR-P2-16, ADR-019). Similar-look search is Phase 4.

Lane C. Pure.
"""
from ..models import Company, MemoryEntry
from .contracts import Picked


def pick_references(memory: list[MemoryEntry], brand: str, project: str, pattern: str, source: str,
                    company: Company | None, person: str | None = None) -> Picked:
    """What a review of `pattern` from `source` ("brand" or "project") in `brand`/`project` shows, from the brand's
    own memory index (every entry, as Store.memory returns them). Only entries of the same pattern from the same
    source count; for a project pattern, only entries of the same project (another project's pattern of the same id
    is another pattern). Entries of projects `person` may not see (policy.visible_projects with `brand`, BR-P2-07)
    are left out. A (project, submission) with more than one entry (a clone merge, ADR-015) fails closed: none of its
    entries is shown, and `withheld` names it. Approved: same project first, then the rest of the brand, newest first
    within each, at most contracts.MOST_REFERENCES; rejected: newest first, at most contracts.MOST_DISCOURAGED. Each
    carries its decision reason and pattern_source."""
    raise NotImplementedError("lane C: references.pick_references")
