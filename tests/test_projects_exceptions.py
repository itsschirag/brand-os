"""Exceptions in a review (FR-P2-17 to FR-P2-19, ADR-015, ADR-020): brandos/projects/exceptions.py, lane B.

The claims about apply_exceptions take the module as `x`, so the same tests run against the real module and against
copies with mutants m20, m28 and m29 planted in its source (the architect's Wave 0 mutants, spec Part 2, Wave 1). A
mutant whose line is gone fails its test, so a refactor of exceptions.py updates the plant on purpose.
"""
import random
import types
from datetime import date
from pathlib import Path

import pytest

from brandos.models import ExceptedFinding, ExceptionEnd, Finding, Pattern, Rule, RuleException
from brandos.projects import exceptions
from brandos.projects.contracts import Applied, SourcedPattern

TODAY = date(2027, 1, 10)
WHEN = "2026-12-21T10:00:00.000000+00:00"


def rule(id: str, level: str) -> Rule:
    return Rule(id=id, level=level, judge="code", stages=["express"], engines=["brand"], rule="A rule.",
                check="A check.", evidence="house_rule", informed_by="Test")


RULES = [rule("follow-the-pattern", "scored"), rule("readable-contrast", "must_pass"),
         rule("open-color-space", "advisory"), rule("not-color-alone", "scored")]


def pattern(id: str, status: str = "flexible", source: str = "brand", holder: str = "acme") -> SourcedPattern:
    return SourcedPattern(pattern=Pattern(id=id, name=id.title(), engine="brand", tasks=["post"], channels=["instagram"],
                                          status=status, reason="Because.", colors=["primary"], fonts=["body"]),
                          source=source, holder=holder)


PATTERNS = [pattern("social-post"), pattern("hero", status="locked"),
            pattern("spring-post", source="project", holder="spring")]


def exc(id: str = "e1", rule: str = "follow-the-pattern", pattern: str | None = "social-post",
        until: str = "2027-01-31", owner: str = "chirag", reason: str = "Square test") -> RuleException:
    return RuleException(kind="exception", id=id, rule=rule, pattern=pattern, owner=owner, reason=reason, until=until,
                         added_by="chirag", login="chirag", added=WHEN)


def end(id: str = "e1") -> ExceptionEnd:
    return ExceptionEnd(kind="end", exception=id, ended_by="chirag", login="chirag", reason="Done", date=WHEN)


def warn(rule: str = "follow-the-pattern", message: str = "size 800x800 is not one of the sizes") -> Finding:
    return Finding(severity="warning", rule=rule, message=message)


def err(rule: str = "readable-contrast", message: str = "contrast 1.00:1, needs 4.5:1 for text") -> Finding:
    return Finding(severity="error", rule=rule, message=message)


def apply(x, findings, entries, pattern="social-post", today=TODAY, rules=RULES, patterns=PATTERNS) -> Applied:
    return x.apply_exceptions(findings, entries, pattern, today, rules, patterns)


def severities(applied: Applied) -> list[str]:
    return [f.severity for f in applied.findings]


@pytest.fixture
def x():
    return exceptions


# --- active_exceptions ---------------------------------------------------------------------------------------------

def test_active_exceptions_splits_on_today_and_the_last_day_still_counts():
    entries = [exc("e1", until="2027-01-10"), exc("e2", until="2027-01-09"), exc("e3", until="2027-12-31")]
    active, expired = exceptions.active_exceptions(entries, TODAY)
    assert [e.id for e in active] == ["e1", "e3"] and [e.id for e in expired] == ["e2"]


def test_active_exceptions_drops_ended_ones_whether_active_or_expired():
    entries = [exc("e1"), exc("e2", until="2027-01-01"), exc("e3"), end("e1"), end("e2")]
    active, expired = exceptions.active_exceptions(entries, TODAY)
    assert [e.id for e in active] == ["e3"] and expired == []


def test_active_exceptions_uses_the_first_entry_for_an_id():
    """ADR-015: a clone merge appends a second e1. The first counts: its date, its rule, its reason."""
    entries = [exc("e1", until="2027-01-01", reason="First"), exc("e1", until="2027-06-30", reason="Second")]
    active, expired = exceptions.active_exceptions(entries, TODAY)
    assert active == [] and [e.reason for e in expired] == ["First"]
    entries = [exc("e1", reason="First"), exc("e1", rule="not-color-alone", reason="Second")]
    active, _ = exceptions.active_exceptions(entries, TODAY)
    assert [(e.rule, e.reason) for e in active] == [("follow-the-pattern", "First")]


def test_an_end_entry_ends_the_exception_even_when_merged_before_it():
    active, expired = exceptions.active_exceptions([end("e1"), exc("e1")], TODAY)
    assert active == [] and expired == []


# --- apply_exceptions: what is re-labelled -------------------------------------------------------------------------

def test_a_covered_warning_becomes_excepted_with_the_exception_shown(x):
    e = exc("e4", owner="maya", reason="Print test", until="2027-02-01")
    applied = apply(x, [warn()], [e])
    assert applied.findings == [ExceptedFinding(severity="excepted", rule="follow-the-pattern",
                                                message="size 800x800 is not one of the sizes", was="warning",
                                                exception="e4", owner="maya", reason="Print test", until="2027-02-01")]
    assert applied.expired == [] and applied.not_applied == []


def test_only_findings_of_the_excepted_rule_change(x):
    findings = [warn("not-color-alone", "red and green only"), warn(), warn("open-color-space", "wide gamut")]
    assert severities(apply(x, findings, [exc()])) == ["warning", "excepted", "warning"]


def test_an_error_is_never_excepted(x):
    """Even when the file names its rule and the rule is not must_pass (a rule set changed under it)."""
    findings = [Finding(severity="error", rule="follow-the-pattern", message="hand-made error"), warn()]
    assert severities(apply(x, findings, [exc()])) == ["error", "excepted"]


def test_a_pattern_exception_covers_only_its_pattern(x):
    e = exc(pattern="social-post")
    assert severities(apply(x, [warn()], [e], pattern="social-post")) == ["excepted"]
    assert severities(apply(x, [warn()], [e], pattern="spring-post")) == ["warning"]
    assert severities(apply(x, [warn()], [e], pattern=None)) == ["warning"]


def test_an_any_pattern_exception_covers_every_unlocked_pattern(x):
    e = exc(pattern=None)
    for reviewed in ("social-post", "spring-post", None):
        assert severities(apply(x, [warn()], [e], pattern=reviewed)) == ["excepted"]


def test_the_first_of_two_covering_exceptions_is_the_one_shown(x):
    entries = [exc("e1", pattern=None, owner="chirag"), exc("e2", owner="maya")]
    [f] = apply(x, [warn()], entries).findings
    assert (f.exception, f.owner) == ("e1", "chirag")


def test_an_ended_exception_changes_nothing(x):
    applied = apply(x, [warn()], [exc(), end()])
    assert severities(applied) == ["warning"] and applied.expired == [] and applied.not_applied == []


def test_an_expired_exception_is_ignored_and_reported_once_when_it_would_have_matched(x):
    applied = apply(x, [warn(), warn(message="second size")], [exc("e2", until="2027-01-09")])
    assert severities(applied) == ["warning", "warning"] and applied.expired == ["e2"]
    unmatched = apply(x, [warn("not-color-alone", "x")], [exc("e2", until="2027-01-09")])
    assert unmatched.expired == []
    other_pattern = apply(x, [warn()], [exc("e2", until="2027-01-09")], pattern="spring-post")
    assert other_pattern.expired == []


def test_the_first_entry_for_an_exception_id_counts(x):
    """Kills m28: a merged second e1 with a later `until` never keeps an expired e1 alive."""
    entries = [exc("e1", until="2027-01-01"), exc("e1", until="2027-06-30", reason="Other clone")]
    applied = apply(x, [warn()], entries)
    assert severities(applied) == ["warning"] and applied.expired == ["e1"]


# --- apply_exceptions: never applied (FR-P2-19, ADR-020) -----------------------------------------------------------

def test_an_exception_on_a_must_pass_rule_is_never_applied(x):
    """Kills m20. Written by hand past add_exception: the error stays and the review says why."""
    applied = apply(x, [err(), warn()], [exc("e1", rule="readable-contrast", pattern=None)])
    assert severities(applied) == ["error", "warning"]
    assert applied.not_applied == ["exception e1 not applied: rule 'readable-contrast' is must_pass; "
                                   "no exception may cover it"]


def test_an_exception_on_an_unknown_rule_is_never_applied(x):
    """The rule set no longer holds the rule (switched off or renamed): the warning stays a warning."""
    rules = [r for r in RULES if r.id != "follow-the-pattern"]
    applied = apply(x, [warn()], [exc()], rules=rules)
    assert severities(applied) == ["warning"]
    assert [line.split(":")[0] for line in applied.not_applied] == ["exception e1 not applied"]


def test_an_exception_naming_a_locked_pattern_is_never_applied(x):
    """Kills m20: the lock is read at every review, so a pattern locked after the exception was added stops it."""
    applied = apply(x, [warn()], [exc(pattern="hero")], pattern="hero")
    assert severities(applied) == ["warning"]
    assert applied.not_applied == ["exception e1 not applied: pattern 'hero' is locked; no exception may loosen it"]


def test_an_exception_naming_an_unknown_pattern_is_never_applied(x):
    applied = apply(x, [warn()], [exc(pattern="gone")], pattern="gone")
    assert severities(applied) == ["warning"]
    assert applied.not_applied == ["exception e1 not applied: pattern 'gone' is not a pattern this project sees"]


def test_an_any_pattern_exception_never_loosens_a_locked_reviewed_pattern(x):
    """Kills m29: exception_problem must see the reviewed pattern, not only the one the exception names."""
    applied = apply(x, [warn()], [exc(pattern=None)], pattern="hero")
    assert severities(applied) == ["warning"]
    assert applied.not_applied == ["exception e1 not applied: pattern 'hero' is locked; no exception may loosen it"]


def test_an_any_pattern_exception_on_an_unknown_reviewed_pattern_is_never_applied(x):
    applied = apply(x, [warn()], [exc(pattern=None)], pattern="gone")
    assert severities(applied) == ["warning"] and len(applied.not_applied) == 1


def test_a_refused_exception_is_reported_only_when_it_matched_a_finding(x):
    entries = [exc("e1", rule="readable-contrast", pattern=None), exc("e2", pattern="hero")]
    applied = apply(x, [warn("open-color-space", "wide gamut")], entries)
    assert applied.not_applied == [] and severities(applied) == ["warning"]


def test_a_refused_exception_does_not_block_a_valid_one_for_another_rule(x):
    entries = [exc("e1", rule="readable-contrast", pattern=None), exc("e2", pattern=None)]
    applied = apply(x, [err(), warn()], entries)
    assert severities(applied) == ["error", "excepted"] and applied.findings[1].exception == "e2"
    assert [line.split(":")[0] for line in applied.not_applied] == ["exception e1 not applied"]


# --- apply_exceptions: nothing dropped -----------------------------------------------------------------------------

def test_order_and_count_are_kept_on_200_generated_finding_lists(x):
    """B guarantees: as many findings out as in, in order, rules and messages unchanged; only covered warnings are
    re-labelled, every error stays an error."""
    rng = random.Random(20261221)
    rule_ids = [r.id for r in RULES] + ["unknown-rule"]
    pattern_ids = ["social-post", "hero", "spring-post", "gone", None]
    for _ in range(200):
        findings = [Finding(severity=rng.choice(["error", "warning"]), rule=rng.choice(rule_ids),
                            message=f"message {rng.randrange(10_000)}") for _ in range(rng.randrange(0, 12))]
        entries = []
        for n in range(1, rng.randrange(0, 6) + 1):
            entries.append(exc(f"e{rng.randrange(1, n + 1)}", rule=rng.choice(rule_ids),
                               pattern=rng.choice(pattern_ids), until=rng.choice(["2027-01-09", "2027-01-10", "2027-03-01"])))
            if rng.random() < 0.2:
                entries.append(end(f"e{rng.randrange(1, n + 1)}"))
        reviewed = rng.choice(pattern_ids)
        applied = apply(x, findings, entries, pattern=reviewed)
        assert [(f.rule, f.message) for f in applied.findings] == [(f.rule, f.message) for f in findings]
        for before, after in zip(findings, applied.findings):
            assert after == before or (before.severity == "warning" and after.severity == "excepted"
                                       and after.was == "warning")
        active, _ = exceptions.active_exceptions(entries, TODAY)
        for after in applied.findings:
            if after.severity == "excepted":
                [cover] = [e for e in active if e.id == after.exception]
                assert cover.rule == after.rule and cover.pattern in (None, reviewed)
                assert cover.rule != "readable-contrast" and reviewed not in ("hero", "gone")


def test_no_findings_give_an_empty_result(x):
    assert apply(x, [], [exc(), exc("e2", until="2027-01-01")]) == Applied(findings=[], expired=[], not_applied=[])


# --- mutants m20, m28, m29 planted into the real exceptions.py -----------------------------------------------------

SOURCE = Path(exceptions.__file__)
MUTANTS = {
    # m20: exception_problem is never asked, so a must_pass or locked-pattern exception applies.
    "m20_exception_ignores_lock": (
        "    problems = {e.id: why for e in active if (why := exception_problem(e, rules, patterns, pattern)) is not None}",
        "    problems = {}",
        [test_an_exception_on_a_must_pass_rule_is_never_applied, test_an_exception_naming_a_locked_pattern_is_never_applied]),
    # m28: every entry for an id counts, not only the first.
    "m28_exc_last_dup": (
        "        if isinstance(entry, RuleException) and entry.id not in seen:",
        "        if isinstance(entry, RuleException):",
        [test_the_first_entry_for_an_exception_id_counts]),
    # m29: exception_problem is asked without the reviewed pattern.
    "m29_exc_reviewed_pattern_unchecked": (
        "exception_problem(e, rules, patterns, pattern)",
        "exception_problem(e, rules, patterns)",
        [test_an_any_pattern_exception_never_loosens_a_locked_reviewed_pattern]),
}


def _mutant(name: str, old: str, new: str) -> types.ModuleType:
    text = SOURCE.read_text(encoding="utf-8")
    assert text.count(old) == 1, f"exceptions.py no longer holds the line {name} changes"
    module = types.ModuleType(f"brandos.projects._mutant_{name}")
    module.__package__ = "brandos.projects"
    exec(compile(text.replace(old, new), f"<{name}>", "exec"), module.__dict__)
    return module


@pytest.mark.parametrize("name", list(MUTANTS))
def test_each_planted_mutant_fails_its_test(name):
    old, new, tests = MUTANTS[name]
    mutant = _mutant(name, old, new)
    failed = []
    for test in tests:
        try:
            test(mutant)
        except AssertionError:
            failed.append(test.__name__)
    assert failed == [t.__name__ for t in tests], f"{name} survived {sorted({t.__name__ for t in tests} - set(failed))}"


@pytest.mark.parametrize("name", list(MUTANTS))
def test_the_unmutated_copy_passes_the_same_tests(name):
    """The plant machinery itself is sound: a copy with no change passes what the mutant fails."""
    old, _, tests = MUTANTS[name]
    copy = _mutant(name, old, old)
    for test in tests:
        test(copy)
