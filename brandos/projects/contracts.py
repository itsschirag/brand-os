"""The Phase 2 contract: the submission transition table, who may act, the staleness fields, and the shapes the pure
modules return (ADR-017, ADR-018, ADR-021). Integrator-owned and frozen; a lane that needs a change files a CR.

Persisted shapes live in brandos/models.py (ADR-002). This module holds tables as data and result shapes that are
never written to a file.
"""
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict

from ..models import Basis, CodeFinding, Pattern, PatternSource, ReferenceRef, Role, SubmissionOutcome, SubmissionState

Action = Literal["revise", "approve", "request-changes", "reject", "withdraw"]
ACTIONS: tuple[str, ...] = get_args(Action)
STATES: tuple[str, ...] = get_args(SubmissionState)

# (state, action) -> the state after it. Anything not listed is refused by the kernel (FR-P2-09). A decision is made
# on the latest revision of an open submission; a revision reopens a submission waiting for one or asked to change.
# // OQ-P2-08 assumption: approve, request-changes and reject only from open.
TRANSITIONS: dict[tuple[str, str], str] = {
    ("open", "revise"): "open",
    ("changes-requested", "revise"): "open",
    ("open", "approve"): "approved",
    ("open", "request-changes"): "changes-requested",
    ("open", "reject"): "rejected",
    ("open", "withdraw"): "withdrawn",
    ("changes-requested", "withdraw"): "withdrawn",
}
START_STATE = "open"  # a new submission (its r1) is open

# The decision an action records, for every action but revise (a revision records a Revision, not a decision).
OUTCOMES: dict[str, SubmissionOutcome] = {
    "approve": "approved", "request-changes": "changes-requested", "reject": "rejected", "withdraw": "withdrawn",
}
DECIDING_ACTIONS: tuple[str, ...] = ("approve", "request-changes", "reject")
PERSON_ACTIONS: tuple[str, ...] = (*DECIDING_ACTIONS, "withdraw")  # a terminal and the typed path; never MCP

# Who may act (FR-P2-12, ADR-017). Deciders hold one of these roles in company.yaml and submitted no revision of the
# submission (any revision, not only the first or the latest). // OQ-P2-01 assumption: whatever the role.
DECIDER_ROLES: tuple[Role, ...] = ("founder", "creative-director", "brand-manager")
WITHDRAW_BY: tuple[str, ...] = ("submitter", "lead")   # the submission's submitter or the project's lead
SUBMIT_BY: tuple[str, ...] = ("lead", "team")           # submit and revise: the project's lead or a team member

# Who may manage projects and exceptions (ADR-017): "lead" is the project's lead, any other entry a Role in
# company.yaml. Read by policy.may_manage; store.py names no role (tests/test_p2_waist.py).
# // OQ-P2-09 assumption (change), // OQ-P2-14 assumption (create, exceptions).
MANAGE_BY: dict[str, tuple[str, ...]] = {
    "create-project": DECIDER_ROLES,
    "change-project": ("lead", *DECIDER_ROLES),
    "add-exception": DECIDER_ROLES,
    "end-exception": DECIDER_ROLES,
}

# A decision is stale when any of these Basis fields differs from the current basis (FR-P2-13, ADR-018).
STALE_FIELDS: tuple[str, ...] = ("lineage", "patterns", "project_version", "project_patterns")

# Memory and references (FR-P2-15, FR-P2-16, ADR-019).
MEMORY_OUTCOMES: tuple[str, ...] = ("approved", "rejected")
MOST_REFERENCES = 5     # approved work listed with a review
MOST_DISCOURAGED = 3    # rejected work of the same pattern

SOURCES: tuple[str, ...] = get_args(PatternSource)   # where a pattern comes from (ADR-019)


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SourcedPattern(Contract):
    """A pattern as a project sees it: the brand's (or a parent brand's) or the project's own (FR-P2-03)."""
    pattern: Pattern
    source: PatternSource
    holder: str   # the brand id whose patterns.yaml holds it, or the project id


class Applied(Contract):
    """What exceptions.apply_exceptions returns (FR-P2-18, ADR-020): every finding it was given, in order, covered
    warnings re-labelled; ids of expired exceptions that would have matched; one line per exception that matched but
    may not apply, "exception e<n> not applied: <why>"."""
    findings: list[CodeFinding]
    expired: list[str]
    not_applied: list[str]


class Picked(Contract):
    """What references.pick_references returns (FR-P2-16, ADR-019): approved and rejected work to show, and one line
    per submission withheld, "<project>/s<n> withheld: <why>" (two memory entries from a clone merge, ADR-015)."""
    approved: list[ReferenceRef]
    discouraged: list[ReferenceRef]
    withheld: list[str]


class SubmissionSummary(Contract):
    """One line of `brandos submissions` and list_submissions (FR-P2-10)."""
    project: str
    id: str
    pattern: str
    submitted_by: str
    state: SubmissionState
    revisions: int
    created: str
    passed_code_checks: bool  # of the latest revision's stored review


class Staleness(Contract):
    """What changed between a review's basis and now: empty `fields` means not stale (FR-P2-13)."""
    fields: list[str]
    reviewed: Basis
    current: Basis

