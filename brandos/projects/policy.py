"""Who may do what, which exceptions may apply, and what a freelancer may see (FR-P2-12, FR-P2-17 to FR-P2-19,
BR-P2-07, ADR-017, ADR-020). Built in the waist so no lane waits for another (CEO ruling 9). Integrator-owned.

Pure: no file, no store, no connector. Every refusal is a BrandError a person can read.
"""
from datetime import date, timedelta

from ..errors import BrandError
from ..models import MAX_EXCEPTION_DAYS, Company, Person, Project, Rule, RuleException
from .contracts import MANAGE_BY, SourcedPattern


def person_of(company: Company | None, person: str) -> Person:
    """The person with this id in company.yaml. BrandError when there is no company.yaml or no such person."""
    if company is None:
        raise BrandError("projects need company.yaml with the people in them; there is none")
    found = next((p for p in company.people if p.id == person), None)
    if found is None:
        raise BrandError(f"'{person}' is not a person in company.yaml; people: {', '.join(p.id for p in company.people) or 'none'}")
    return found


def may_manage(company: Company | None, person: str, act: str, project: Project | None = None) -> None:
    """BrandError unless `person` may take `act` (a MANAGE_BY key): "lead" in its entry means the project's lead,
    any other entry a role in company.yaml."""
    if act not in MANAGE_BY:
        raise BrandError(f"unknown act '{act}'; acts: {', '.join(MANAGE_BY)}")
    who, allowed = person_of(company, person), MANAGE_BY[act]
    if who.role in allowed or ("lead" in allowed and project is not None and project.lead == person):
        return
    named = ", ".join("the project's lead" if a == "lead" else a for a in allowed)
    raise BrandError(f"'{person}' ({who.role}) may not {act.replace('-', ' ')}; it is for: {named}")


def exception_problem(exception: RuleException, rules: list[Rule], patterns: list[SourcedPattern],
                      pattern: str | None = None) -> str | None:
    """Why the exception may not apply, or None (FR-P2-19, ADR-020): an unknown or must_pass rule; a pattern it names
    that is unknown or locked; or, when `pattern` (the reviewed pattern) is given, that pattern being locked. Read at
    add time and again at every use, so a rule or pattern that changed later stops the exception."""
    rule = next((r for r in rules if r.id == exception.rule), None)
    if rule is None:
        return f"rule '{exception.rule}' is not a loaded rule"
    if rule.level == "must_pass":
        return f"rule '{rule.id}' is must_pass; no exception may cover it"
    by_id = {s.pattern.id: s.pattern for s in patterns}
    for named in dict.fromkeys(p for p in (exception.pattern, pattern) if p is not None):
        if named not in by_id:
            return f"pattern '{named}' is not a pattern this project sees"
        if by_id[named].status == "locked":
            return f"pattern '{named}' is locked; no exception may loosen it"
    return None


def check_exception(exception: RuleException, rules: list[Rule], patterns: list[SourcedPattern],
                    company: Company | None, today: date) -> None:
    """BrandError with the reason when the exception may not be added (FR-P2-17, FR-P2-19): exception_problem; an
    owner not in company.yaml; an adder outside MANAGE_BY["add-exception"]; an `until` before today or more than
    MAX_EXCEPTION_DAYS after it. // OQ-P2-02, OQ-P2-04 assumption"""
    if problem := exception_problem(exception, rules, patterns):
        raise BrandError(problem)
    person_of(company, exception.owner)
    may_manage(company, exception.added_by, "add-exception")
    until = date.fromisoformat(exception.until)
    if until < today:
        raise BrandError(f"until {exception.until} is before today ({today.isoformat()})")
    if until > today + timedelta(days=MAX_EXCEPTION_DAYS):
        raise BrandError(f"until {exception.until} is more than {MAX_EXCEPTION_DAYS} days after today ({today.isoformat()})")


def visible_projects(company: Company | None, person: str | None, projects: list[str]) -> list[str]:
    """The project ids `person` may see (BR-P2-07): all of them when person is None or not freelance or agency;
    only those in their `projects:` list when freelance or agency. BrandError for a person not in company.yaml.
    Recorded limits, not access control (Phase 10)."""
    if person is None:
        return list(projects)
    who = person_of(company, person)
    if who.type in ("freelance", "agency"):
        return [p for p in projects if p in who.projects]
    return list(projects)
