"""Approved and discouraged earlier work for a review (FR-P2-16, ADR-019). Similar-look search is Phase 4.

Lane C. Pure.
"""
from ..models import MemoryEntry, ReferenceRef


def pick_references(memory: list[MemoryEntry], project: str, pattern: str) -> tuple[list[ReferenceRef], list[ReferenceRef]]:
    """(approved, discouraged) for a review of `pattern` in `project`, from the brand's own memory index: approved
    entries of the pattern, same project first, then the rest of the brand, newest first within each, at most
    contracts.MOST_REFERENCES; rejected entries of the pattern, newest first, at most contracts.MOST_DISCOURAGED.
    Each carries its decision reason."""
    raise NotImplementedError("lane C: references.pick_references")
