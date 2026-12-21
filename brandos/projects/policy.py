"""Who may do what, which exceptions may apply, and what a freelancer may see (FR-P2-12, FR-P2-17 to FR-P2-19,
BR-P2-07, ADR-017, ADR-020). Built in the waist so no lane waits for another (CEO ruling 9). Integrator-owned.

Pure: no file, no store, no connector. Every refusal is a BrandError a person can read.
"""
from datetime import date, timedelta

from ..errors import BrandError
from ..models import MAX_EXCEPTION_DAYS, Company, Person, Project, Revision, Rule, RuleException, Submission, SubmissionDecision
from .contracts import DECIDER_ROLES, MANAGE_BY, SourcedPattern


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
    by_id = {}
    for s in patterns:  # fail closed (CR-15): a locked pattern wins over any other with the same id
        if s.pattern.id not in by_id or s.pattern.status == "locked":
            by_id[s.pattern.id] = s.pattern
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


def visible_projects(company: Company | None, person: str | None, brand: str, projects: list[str]) -> list[str]:
    """The ids of `brand`'s projects `person` may see (BR-P2-07): all of them when person is None or not freelance or
    agency; for freelance and agency, none unless `brand` is in their `brands:` list, and then only those in their
    `projects:` list (a project id is per brand: acme/spring is not beta/spring). BrandError for a person not in
    company.yaml. Recorded limits, not access control (Phase 10)."""
    if person is None:
        return list(projects)
    who = person_of(company, person)
    if who.type in ("freelance", "agency"):
        return [p for p in projects if p in who.projects] if brand in who.brands else []
    return list(projects)


def decision_problem(company: Company | None, decision: SubmissionDecision, submission: Submission,
                     revisions: list[Revision], project: Project) -> str | None:
    """Why a recorded decision may not count, or None (ADR-014, ADR-017): the decider is not in company.yaml; for a
    withdrawal, the decider is neither the submitter nor the project's lead; for any other outcome, the decider
    submitted the submission or any revision of it, no `decider_role` is recorded, or the recorded role is not in
    DECIDER_ROLES. Read by the kernel before it repairs a missing memory entry (it repairs nothing this refuses)
    and by validate (an error). A valid recorded role that differs from today's is not a problem here: validate
    warns about it (// OQ-P2-15 assumption)."""
    if company is None or not any(p.id == decision.decided_by for p in company.people):
        return f"{decision.decided_by} is not a person in company.yaml"
    if decision.outcome == "withdrawn":
        if decision.decided_by not in (submission.submitted_by, project.lead):
            return f"{decision.decided_by} withdrew it but is neither the submitter nor the project's lead"
        return None
    makers = {submission.submitted_by, *(r.submitted_by for r in revisions)}
    if decision.decided_by in makers:
        return f"{decision.decided_by} decided on their own work"
    if decision.decider_role is None:
        return f"{decision.decided_by}'s decision records no decider_role (written by hand?)"
    if decision.decider_role not in DECIDER_ROLES:
        return f"{decision.decided_by} decided as {decision.decider_role}, which is not a decider role"
    return None
