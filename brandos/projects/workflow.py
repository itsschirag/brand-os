"""The submission state machine and who may act (FR-P2-06, FR-P2-09, FR-P2-12, FR-P2-13, ADR-017, ADR-018).

Lane A (the kernel's lane) owns this module: Store.submit, Store.revise and Store.decide_submission call it under
the brand lock, so the rules are enforced below every connector. Pure: no file, no store, no connector.
"""
from collections.abc import Iterable

from ..models import Basis, Company, Project, Revision, Submission, SubmissionDecision
from .contracts import Staleness


def state_of(revisions: list[str], decisions: list[SubmissionDecision]) -> str:
    """The submission's state, folded from its revision ids (oldest first) and decisions (oldest first) with
    contracts.TRANSITIONS from contracts.START_STATE. A changes-requested decision followed by a newer revision is
    open again. Raises BrandError when the records break the table (a hand edit)."""
    raise NotImplementedError("lane A: workflow.state_of")


def after(state: str, action: str) -> str:
    """The state after `action`, from contracts.TRANSITIONS. BrandError naming the actions allowed in `state` when
    the pair is not in the table (FR-P2-09)."""
    raise NotImplementedError("lane A: workflow.after")


def may_submit(company: Company | None, person: str, project: Project) -> None:
    """BrandError unless `person` is in company.yaml and is the project's lead or on its team (FR-P2-06), and the
    project is active (// OQ-P2-10 assumption)."""
    raise NotImplementedError("lane A: workflow.may_submit")


def may_act(company: Company | None, person: str, action: str, submission: Submission, project: Project,
            revisions: list[Revision]) -> None:
    """BrandError naming the reason unless `person` may take `action` (FR-P2-12, ADR-017): revise - the lead or a
    team member (contracts.SUBMIT_BY); approve, request-changes, reject - a person whose role is in
    contracts.DECIDER_ROLES who is not the submitter and submitted no revision in `revisions` (any revision, CEO ruling
    2; // OQ-P2-01 assumption); withdraw - the submitter or the project lead (contracts.WITHDRAW_BY). No company.yaml
    means nobody may act. Uses policy.person_of; names no role itself."""
    raise NotImplementedError("lane A: workflow.may_act")


def stale(reviewed: Basis, current: Basis) -> Staleness:
    """The contracts.STALE_FIELDS that differ between a review's basis and now (FR-P2-13, ADR-018)."""
    raise NotImplementedError("lane A: workflow.stale")


def next_id(taken: Iterable[str], prefix: str) -> str:
    """The next id in a per-scope sequence: prefix + (largest number taken + 1), from 1 (ADR-015). `taken` holds ids
    such as s1, s7; anything else in it is ignored."""
    raise NotImplementedError("lane A: workflow.next_id")
