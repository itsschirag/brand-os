"""Applying exceptions in a review (FR-P2-17, FR-P2-18, ADR-020). Adding one is checked by policy.check_exception.

Lane B. Pure: review.py calls apply_exceptions on a review's code findings. No file, no store, no connector.
"""
from datetime import date

from ..models import ExceptionEnd, Finding, Rule, RuleException
from .contracts import Applied, SourcedPattern


def active_exceptions(entries: list[RuleException | ExceptionEnd],
                      today: date) -> tuple[list[RuleException], list[RuleException]]:
    """(active, expired): exceptions not ended whose `until` is today or later, and those past it. The first entry
    for an id counts; a duplicate (a clone merge) is ignored here and reported by validate (ADR-015)."""
    raise NotImplementedError("lane B: exceptions.active_exceptions")


def apply_exceptions(findings: list[Finding], entries: list[RuleException | ExceptionEnd], pattern: str | None,
                     today: date, rules: list[Rule], patterns: list[SourcedPattern]) -> Applied:
    """Each warning whose rule an active exception covers (any pattern, or this pattern) becomes an ExceptedFinding
    with the exception's id, owner, reason and until; every other finding is returned unchanged, in order. Nothing is
    dropped. An exception for which policy.exception_problem(exception, rules, patterns, pattern) gives a reason is
    never applied, whatever the file says: its findings keep their severity and `not_applied` gets "exception e<n> not
    applied: <why>". `expired` lists expired exceptions that would have matched (FR-P2-18)."""
    raise NotImplementedError("lane B: exceptions.apply_exceptions")
