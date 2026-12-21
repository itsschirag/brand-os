"""The submission state machine and who may act (FR-P2-06, FR-P2-09, FR-P2-12, FR-P2-13, ADR-017, ADR-018).

Lane A (the kernel's lane) owns this module: Store.submit, Store.revise and Store.decide_submission call it under
the brand lock, so the rules are enforced below every connector. Pure: no file, no store, no connector.

Every table it reads lives in contracts.py: the transitions, who may submit, withdraw and decide, and the fields a
staleness check compares. A who-may entry is "lead" (the project's lead), "team" (a project team member) or
"submitter" (the person who made the submission); deciders are read from the role table.
"""
import re
from collections.abc import Iterable

from ..errors import BrandError
from ..models import Basis, Company, Project, Revision, Submission, SubmissionDecision
from .contracts import (
    ACTIONS,
    DECIDER_ROLES,
    DECIDING_ACTIONS,
    OUTCOMES,
    STALE_FIELDS,
    START_STATE,
    SUBMIT_BY,
    TRANSITIONS,
    WITHDRAW_BY,
    Staleness,
)
from .policy import person_of

ACTION_OF = {outcome: action for action, outcome in OUTCOMES.items()}  # the action a recorded outcome came from
WHO = {"lead": "the project's lead", "team": "a project team member", "submitter": "the submitter"}


def state_of(revisions: list[str], decisions: list[SubmissionDecision]) -> str:
    """The submission's state, folded from its revision ids (oldest first) and decisions (oldest first) with
    contracts.TRANSITIONS from contracts.START_STATE. A changes-requested decision followed by a newer revision is
    open again. Raises BrandError when the records break the table (a hand edit)."""
    if not revisions:
        raise BrandError("a submission has no revision; its r1 is missing")
    position = {rid: i for i, rid in enumerate(revisions)}
    state, at = START_STATE, 0
    for d in decisions:
        if d.revision not in position:
            raise BrandError(f"a decision names {d.revision}, which is not a revision of {d.submission}")
        if position[d.revision] < at:
            raise BrandError(f"a decision on {d.revision} is recorded after one on {revisions[at]}; the records were "
                             "edited by hand")
        while at < position[d.revision]:  # each later revision was a revise action
            at += 1
            state = after(state, "revise")
        state = after(state, ACTION_OF[d.outcome])
    for _ in revisions[at + 1:]:
        state = after(state, "revise")
    return state


def after(state: str, action: str) -> str:
    """The state after `action`, from contracts.TRANSITIONS. BrandError naming the actions allowed in `state` when
    the pair is not in the table (FR-P2-09)."""
    if action not in ACTIONS:
        raise BrandError(f"'{action}' is not an action; actions: {', '.join(ACTIONS)}")
    if (state, action) in TRANSITIONS:
        return TRANSITIONS[(state, action)]
    allowed = [a for (s, a) in TRANSITIONS if s == state]
    if not allowed:
        raise BrandError(f"cannot {action} a submission that is {state}: {state} is final")
    raise BrandError(f"cannot {action} a submission that is {state}; allowed now: {', '.join(allowed)}")


def _holds(person: str, entry: str, project: Project, submission: Submission | None) -> bool:
    """Whether the person fills one who-may entry of contracts (lead, team or submitter)."""
    if entry == "lead":
        return person == project.lead
    if entry == "team":
        return person in project.team
    if entry == "submitter":
        return submission is not None and person == submission.submitted_by
    raise BrandError(f"unknown who-may entry '{entry}' in contracts")


def _one_of(person: str, entries: tuple[str, ...], project: Project, submission: Submission | None, act: str) -> None:
    if not any(_holds(person, e, project, submission) for e in entries):
        named = " or ".join(WHO.get(e, e) for e in entries)
        raise BrandError(f"'{person}' may not {act} on project {project.id}: only {named} may")


def may_submit(company: Company | None, person: str, project: Project) -> None:
    """BrandError unless `person` is in company.yaml and is the project's lead or on its team (FR-P2-06), and the
    project is active (// OQ-P2-10 assumption)."""
    person_of(company, person)
    _one_of(person, SUBMIT_BY, project, None, "submit work")
    if project.status != "active":  # // OQ-P2-10 assumption: only an active project takes work
        raise BrandError(f"project {project.id} is {project.status}; only an active project takes submissions")


def may_act(company: Company | None, person: str, action: str, submission: Submission, project: Project,
            revisions: list[Revision]) -> None:
    """BrandError naming the reason unless `person` may take `action` (FR-P2-12, ADR-017): revise - the lead or a
    team member (contracts.SUBMIT_BY); approve, request-changes, reject - a person whose role is in
    contracts.DECIDER_ROLES who is not the submitter and submitted no revision in `revisions` (any revision, CEO ruling
    2; // OQ-P2-01 assumption); withdraw - the submitter or the project lead (contracts.WITHDRAW_BY). No company.yaml
    means nobody may act. Uses policy.person_of; names no role itself."""
    who = person_of(company, person)
    if action == "revise":
        may_submit(company, person, project)
    elif action == "withdraw":
        _one_of(person, WITHDRAW_BY, project, submission, "withdraw it")
    elif action in DECIDING_ACTIONS:
        if who.role not in DECIDER_ROLES:
            raise BrandError(f"'{person}' is {who.role} in company.yaml and may not {action}; deciders: "
                             f"{', '.join(DECIDER_ROLES)}")
        made = [r.id for r in revisions if r.submitted_by == person]
        if person == submission.submitted_by or made:  # // OQ-P2-01 assumption: whatever the role
            which = f" (they made {', '.join(made)})" if made else ""
            raise BrandError(f"'{person}' may not {action} {submission.id}: it is their own work{which}; another "
                             "decider must")
    else:
        raise BrandError(f"'{action}' is not an action; actions: {', '.join(ACTIONS)}")


def stale(reviewed: Basis, current: Basis) -> Staleness:
    """The contracts.STALE_FIELDS that differ between a review's basis and now (FR-P2-13, ADR-018)."""
    fields = [f for f in STALE_FIELDS if getattr(reviewed, f) != getattr(current, f)]
    return Staleness(fields=fields, reviewed=reviewed, current=current)


def next_id(taken: Iterable[str], prefix: str) -> str:
    """The next id in a per-scope sequence: prefix + (largest number taken + 1), from 1 (ADR-015). `taken` holds ids
    such as s1, s7; anything else in it is ignored."""
    pattern = re.compile(re.escape(prefix) + r"([1-9][0-9]*)")
    numbers = [int(m.group(1)) for t in taken if (m := pattern.fullmatch(t))]
    return f"{prefix}{max(numbers, default=0) + 1}"
