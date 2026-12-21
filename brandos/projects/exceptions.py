"""Applying exceptions in a review (FR-P2-17, FR-P2-18, ADR-020). Adding one is checked by policy.check_exception.

Lane B. Pure: review.py calls apply_exceptions on a review's code findings. No file, no store, no connector.
"""
from datetime import date

from ..models import ExceptedFinding, ExceptionEnd, Finding, Rule, RuleException
from .contracts import Applied, SourcedPattern
from .policy import exception_problem


def first_entries(entries: list[RuleException | ExceptionEnd]) -> list[RuleException]:
    """The exceptions that count, in log order: the first entry for each id (ADR-015). A later entry with the same id
    comes from a clone merge; validate reports it, nothing here uses it."""
    seen: set[str] = set()
    out = []
    for entry in entries:
        if isinstance(entry, RuleException) and entry.id not in seen:
            seen.add(entry.id)
            out.append(entry)
    return out


def active_exceptions(entries: list[RuleException | ExceptionEnd],
                      today: date) -> tuple[list[RuleException], list[RuleException]]:
    """(active, expired): exceptions not ended whose `until` is today or later, and those past it. The first entry
    for an id counts; a duplicate (a clone merge) is ignored here and reported by validate (ADR-015)."""
    ended = {e.exception for e in entries if isinstance(e, ExceptionEnd)}
    active, expired = [], []
    for exception in first_entries(entries):
        if exception.id in ended:
            continue
        (active if date.fromisoformat(exception.until) >= today else expired).append(exception)
    return active, expired


def _covers(exception: RuleException, finding: Finding, pattern: str | None) -> bool:
    """The exception names this finding's rule and either no pattern or the reviewed one."""
    return exception.rule == finding.rule and exception.pattern in (None, pattern)


def _excepted(finding: Finding, exception: RuleException) -> ExceptedFinding:
    return ExceptedFinding(severity="excepted", rule=finding.rule, message=finding.message, was="warning",
                           exception=exception.id, owner=exception.owner, reason=exception.reason,
                           until=exception.until)


def apply_exceptions(findings: list[Finding], entries: list[RuleException | ExceptionEnd], pattern: str | None,
                     today: date, rules: list[Rule], patterns: list[SourcedPattern]) -> Applied:
    """Each warning whose rule an active exception covers (any pattern, or this pattern) becomes an ExceptedFinding
    with the exception's id, owner, reason and until; every other finding is returned unchanged, in order. Nothing is
    dropped. An exception for which policy.exception_problem(exception, rules, patterns, pattern) gives a reason is
    never applied, whatever the file says: its findings keep their severity and `not_applied` gets "exception e<n> not
    applied: <why>". `expired` lists expired exceptions that would have matched (FR-P2-18)."""
    active, expired = active_exceptions(entries, today)
    # ADR-020: re-checked at every use with the reviewed pattern, so a rule made must_pass or a pattern locked after
    # the exception was added stops it, and an any-pattern exception never loosens a locked reviewed pattern.
    problems = {e.id: why for e in active if (why := exception_problem(e, rules, patterns, pattern)) is not None}
    usable = [e for e in active if e.id not in problems]
    out: list = []
    for finding in findings:
        cover = next((e for e in usable if _covers(e, finding, pattern)), None)
        # Only a warning is excepted: an error comes from a must_pass rule, which no exception may cover (FR-P2-19).
        if cover is not None and isinstance(finding, Finding) and finding.severity == "warning":
            out.append(_excepted(finding, cover))
        else:
            out.append(finding)
    plain = [f for f in findings if isinstance(f, Finding)]
    return Applied(
        findings=out,
        expired=[e.id for e in expired if any(_covers(e, f, pattern) for f in plain)],
        not_applied=[f"exception {e.id} not applied: {problems[e.id]}" for e in active
                     if e.id in problems and any(_covers(e, f, pattern) for f in plain)],
    )
