"""Exceptions to a brand rule inside one project (FR-P2-17 to FR-P2-19, ADR-020).

Lane B. Pure: the store calls check_exception before it appends an exception; review.py calls apply_exceptions on a
review's code findings. No file, no store, no connector.
"""
from datetime import date

from ..models import Company, ExceptedFinding, ExceptionEnd, Finding, Rule, RuleException
from .contracts import SourcedPattern


def check_exception(exception: RuleException, rules: list[Rule], patterns: list[SourcedPattern],
                    company: Company | None, today: date) -> None:
    """BrandError with the reason when the exception may not be added (FR-P2-17, FR-P2-19): an unknown rule, a
    must_pass rule (// OQ-P2-02 assumption), an unknown or locked pattern (// OQ-P2-04 assumption), an owner not in
    company.yaml, an `until` before today or more than MAX_EXCEPTION_DAYS after it."""
    raise NotImplementedError("lane B: exceptions.check_exception")


def active_exceptions(entries: list[RuleException | ExceptionEnd],
                      today: date) -> tuple[list[RuleException], list[RuleException]]:
    """(active, expired): exceptions not ended whose `until` is today or later, and those past it."""
    raise NotImplementedError("lane B: exceptions.active_exceptions")


def apply_exceptions(findings: list[Finding], entries: list[RuleException | ExceptionEnd], pattern: str | None,
                     today: date) -> tuple[list[Finding | ExceptedFinding], list[str]]:
    """Each finding whose rule an active exception covers (any pattern, or this pattern) becomes an ExceptedFinding
    with the exception's id, owner, reason and until; every other finding is returned unchanged, in order. Nothing is
    dropped. Also returns the ids of expired exceptions that would have matched (FR-P2-18)."""
    raise NotImplementedError("lane B: exceptions.apply_exceptions")
