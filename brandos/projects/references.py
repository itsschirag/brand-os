"""Approved and discouraged earlier work for a review (FR-P2-16, ADR-019). Similar-look search is Phase 4.

Lane C. Pure.
"""
from collections import Counter
from datetime import UTC, datetime

from ..errors import BrandError
from ..models import Company, MemoryEntry, ReferenceRef
from .contracts import MOST_DISCOURAGED, MOST_REFERENCES, SOURCES, Picked
from .policy import visible_projects

_UNDATED = datetime.min.replace(tzinfo=UTC)  # a hand-written date that does not parse sorts as the oldest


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
    if source not in SOURCES:
        raise BrandError(f"source must be one of {', '.join(SOURCES)}, not '{source}'")
    seen = set(visible_projects(company, person, brand, sorted({e.project for e in memory})))
    entries = [e for e in memory if e.pattern == pattern and e.pattern_source == source and e.project in seen]
    if source == "project":  # ADR-019: a project's pattern is its own; another project's 'hero' is another pattern
        entries = [e for e in entries if e.project == project]
    counts = Counter((e.project, e.submission) for e in memory)  # over the whole index: a clone may differ in anything
    doubled = dict.fromkeys((e.project, e.submission) for e in entries if counts[(e.project, e.submission)] > 1)
    shown = newest_first([e for e in entries if (e.project, e.submission) not in doubled])
    approved = [e for e in shown if e.outcome == "approved"]
    approved = [e for e in approved if e.project == project] + [e for e in approved if e.project != project]
    rejected = [e for e in shown if e.outcome == "rejected"]
    return Picked(approved=[_ref(e) for e in approved[:MOST_REFERENCES]],
                  discouraged=[_ref(e) for e in rejected[:MOST_DISCOURAGED]],
                  withheld=[f"{p}/{s} withheld: {counts[(p, s)]} memory entries for one submission (a clone merge); "
                            "run brandos validate" for p, s in doubled])


def _when(entry: MemoryEntry) -> datetime:
    try:
        when = datetime.fromisoformat(entry.date)
    except ValueError:
        return _UNDATED
    return when if when.tzinfo else when.replace(tzinfo=UTC)


def newest_first(entries: list[MemoryEntry]) -> list[MemoryEntry]:
    """By decision date, newest first; of two with the same date, the one appended later first."""
    order = sorted(range(len(entries)), key=lambda i: (_when(entries[i]), i), reverse=True)
    return [entries[i] for i in order]


def _ref(e: MemoryEntry) -> ReferenceRef:
    return ReferenceRef(project=e.project, submission=e.submission, revision=e.revision,
                        pattern_source=e.pattern_source, outcome=e.outcome, reason=e.reason, date=e.date)
