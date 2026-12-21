"""brandos.projects.workflow against the contract tables (FR-P2-06, FR-P2-09, FR-P2-12, FR-P2-13, ADR-015, ADR-017,
ADR-018). Lane A. Pure: no file, no store.

Each test names the break it catches; the kernel mutants of spec Part 2 (m01, m02, m07, m09, m12, m16, m26, m30) fail
here or in tests/test_projects_store.py.
"""
import ast
import random
from pathlib import Path
from typing import get_args

import pytest

from brandos.errors import BrandError
from brandos.models import Basis, BrandRef, Company, PatternsRef, Project, Revision, Role, StoredReview, Submission, SubmissionDecision
from brandos.projects import contracts, workflow

COMPANY = Company.model_validate({"schema_version": 1, "name": "Acme", "people": [
    {"id": "chirag", "name": "Chirag", "role": "founder"},
    {"id": "maya", "name": "Maya", "role": "brand-manager"},
    {"id": "cora", "name": "Cora", "role": "creative-director"},
    {"id": "priya", "name": "Priya", "role": "designer"},
    {"id": "sam", "name": "Sam", "role": "designer", "type": "freelance"},
    {"id": "dana", "name": "Dana", "role": "designer"},
]})
SPRING = Project(schema_version=1, id="spring", name="Spring", lead="chirag", team=["priya", "sam"], version=1)
BASIS = Basis(brand="acme", lineage=[BrandRef(id="acme", version="1.0")], project="spring", project_version=1,
              brandos_version="0.5.0", rules_sha256="0" * 64)
SHA = "a" * 64


def submission(by: str = "priya") -> Submission:
    return Submission(schema_version=1, id="s1", brand="acme", project="spring", pattern="social-post", submitted_by=by,
                      created="2026-12-21T10:00:00+00:00")


def revision(rid: str, by: str) -> Revision:
    return Revision(schema_version=1, id=rid, submission="s1", submitted_by=by, created="2026-12-21T10:00:00+00:00",
                    files=[{"name": "poster.svg", "sha256": SHA, "bytes": 10}],
                    review=StoredReview(basis=BASIS, pattern="social-post", passed_code_checks=True))


def decision(rid: str, outcome: str, by: str = "chirag") -> SubmissionDecision:
    return SubmissionDecision(submission="s1", revision=rid, outcome=outcome, decided_by=by, decider_role="founder",
                              login=by, reason="Because", date="2026-12-21T10:00:00+00:00", reviewed=BASIS)


# --- after: the transition table and its generated complement (FR-P2-09) ----------------------------------------

@pytest.mark.parametrize(("state", "action"), list(contracts.TRANSITIONS))
def test_after_follows_every_pair_in_the_table(state, action):
    assert workflow.after(state, action) == contracts.TRANSITIONS[(state, action)]


@pytest.mark.parametrize(("state", "action"), [(s, a) for s in contracts.STATES for a in contracts.ACTIONS
                                               if (s, a) not in contracts.TRANSITIONS])
def test_after_refuses_every_pair_outside_the_table_naming_what_is_allowed(state, action):
    allowed = [a for (s, a) in contracts.TRANSITIONS if s == state]
    with pytest.raises(BrandError) as e:
        workflow.after(state, action)
    message = str(e.value)
    assert state in message and action in message
    assert all(a in message for a in allowed) and (allowed or "final" in message)


def test_after_refuses_an_unknown_action():
    with pytest.raises(BrandError, match="not an action"):
        workflow.after("open", "approve-all")


# --- state_of: the state folded from the records (ADR-014) ------------------------------------------------------

def test_a_new_submission_is_open():
    assert workflow.state_of(["r1"], []) == contracts.START_STATE == "open"


def test_a_revision_after_request_changes_reopens_it():
    asked = [decision("r1", "changes-requested")]
    assert workflow.state_of(["r1"], asked) == "changes-requested"
    assert workflow.state_of(["r1", "r2"], asked) == "open"
    assert workflow.state_of(["r1", "r2"], [*asked, decision("r2", "approved")]) == "approved"


def _walk(rng: random.Random) -> tuple[list[str], list[SubmissionDecision], str]:
    """A random history the table allows: revision ids, decisions and the state the table says it ends in."""
    state, revisions, decisions = contracts.START_STATE, ["r1"], []
    for _ in range(rng.randint(0, 8)):
        allowed = [a for (s, a) in contracts.TRANSITIONS if s == state]
        if not allowed:
            break
        action = rng.choice(allowed)
        if action == "revise":
            revisions.append(f"r{len(revisions) + 1}")
        else:
            decisions.append(decision(revisions[-1], contracts.OUTCOMES[action]))
        state = contracts.TRANSITIONS[(state, action)]
    return revisions, decisions, state


def test_state_of_agrees_with_the_table_on_200_random_histories():
    rng = random.Random(20261221)
    for _ in range(200):
        revisions, decisions, state = _walk(rng)
        assert workflow.state_of(revisions, decisions) == state, (revisions, [d.outcome for d in decisions])


@pytest.mark.parametrize(("revisions", "decisions", "match"), [
    (["r1"], [decision("r2", "approved")], "r2"),                                         # a decision on no revision
    (["r1", "r2"], [decision("r2", "changes-requested"), decision("r1", "approved")], "after"),  # out of order
    (["r1", "r2"], [decision("r1", "approved")], "approved"),                             # a revision after a final one
    (["r1"], [decision("r1", "approved"), decision("r1", "rejected")], "approved"),       # two final decisions (a merge)
    ([], [], "r1"),
], ids=["unknown revision", "out of order", "revised after approval", "two final decisions", "no revision"])
def test_state_of_refuses_records_that_break_the_table(revisions, decisions, match):
    with pytest.raises(BrandError, match=match):
        workflow.state_of(revisions, decisions)


# --- may_submit (FR-P2-06, OQ-P2-10) ----------------------------------------------------------------------------

@pytest.mark.parametrize("person", ["chirag", "priya", "sam"])
def test_the_lead_and_the_team_may_submit(person):
    workflow.may_submit(COMPANY, person, SPRING)


@pytest.mark.parametrize(("person", "company", "match"), [
    ("maya", COMPANY, "maya"),        # a decider who is not on the project (kills m16)
    ("dana", COMPANY, "dana"),        # a designer who is not on the project
    ("nobody", COMPANY, "nobody"),    # not in company.yaml
    ("priya", None, "company.yaml"),  # no company.yaml: nobody may act
])
def test_anyone_else_may_not_submit(person, company, match):
    with pytest.raises(BrandError, match=match):
        workflow.may_submit(company, person, SPRING)


@pytest.mark.parametrize("status", ["paused", "done"])
def test_only_an_active_project_takes_work(status):
    """Kills m09 (a paused project accepts work). // OQ-P2-10 assumption"""
    with pytest.raises(BrandError, match=status):
        workflow.may_submit(COMPANY, "priya", SPRING.model_copy(update={"status": status}))


# --- may_act (FR-P2-12, ADR-017) --------------------------------------------------------------------------------

def test_revise_follows_may_submit():
    revisions = [revision("r1", "priya")]
    workflow.may_act(COMPANY, "sam", "revise", submission(), SPRING, revisions)
    with pytest.raises(BrandError, match="maya"):
        workflow.may_act(COMPANY, "maya", "revise", submission(), SPRING, revisions)
    with pytest.raises(BrandError, match="paused"):
        workflow.may_act(COMPANY, "priya", "revise", submission(), SPRING.model_copy(update={"status": "paused"}), revisions)


@pytest.mark.parametrize("person", ["priya", "chirag"])
def test_the_submitter_or_the_lead_may_withdraw(person):
    workflow.may_act(COMPANY, person, "withdraw", submission("priya"), SPRING, [revision("r1", "priya")])


@pytest.mark.parametrize("person", ["sam", "maya", "cora"])
def test_nobody_else_may_withdraw(person):
    """Kills m01 (any team member: sam) and m30 (any decider: maya, cora)."""
    with pytest.raises(BrandError, match="withdraw"):
        workflow.may_act(COMPANY, person, "withdraw", submission("priya"), SPRING, [revision("r1", "priya")])


@pytest.mark.parametrize("action", contracts.DECIDING_ACTIONS)
@pytest.mark.parametrize("person", ["chirag", "maya", "cora"])
def test_each_decider_role_may_decide_someone_elses_work(person, action):
    workflow.may_act(COMPANY, person, action, submission("priya"), SPRING, [revision("r1", "priya")])


@pytest.mark.parametrize("action", contracts.DECIDING_ACTIONS)
@pytest.mark.parametrize("person", ["priya", "sam", "dana"])
def test_a_person_without_a_decider_role_may_not_decide(person, action):
    with pytest.raises(BrandError, match="deciders"):
        workflow.may_act(COMPANY, person, action, submission("chirag"), SPRING, [revision("r1", "chirag")])


@pytest.mark.parametrize("action", contracts.DECIDING_ACTIONS)
@pytest.mark.parametrize(("makers", "decider"), [
    (["chirag"], "chirag"),                     # the submitter, whatever the role (// OQ-P2-01 assumption)
    (["priya", "maya"], "maya"),                # made the latest revision (kills m12: submitter only)
    (["priya", "chirag", "priya"], "chirag"),   # made a middle revision (kills m26: latest only)
], ids=["submitter", "latest revision", "middle revision"])
def test_a_decider_who_made_any_revision_may_not_decide_it(makers, decider, action):
    revisions = [revision(f"r{i}", by) for i, by in enumerate(makers, 1)]
    with pytest.raises(BrandError, match="own work"):
        workflow.may_act(COMPANY, decider, action, submission(makers[0]), SPRING, revisions)
    workflow.may_act(COMPANY, "cora", action, submission(makers[0]), SPRING, revisions)  # a decider who made none


def test_without_company_yaml_nobody_may_act():
    for action in contracts.ACTIONS:
        with pytest.raises(BrandError, match="company.yaml"):
            workflow.may_act(None, "chirag", action, submission(), SPRING, [revision("r1", "priya")])


# --- stale (FR-P2-13, ADR-018, OQ-P2-06) ------------------------------------------------------------------------

CHANGED = {
    "lineage": {"lineage": [BrandRef(id="acme", version="1.1")]},
    "patterns": {"patterns": [PatternsRef(holder="acme", version="0.1", sha256=SHA)]},
    "project_version": {"project_version": 2},
    "project_patterns": {"project_patterns": PatternsRef(holder="spring", version="0.1", sha256=SHA)},
}


@pytest.mark.parametrize("field", contracts.STALE_FIELDS)
def test_each_staleness_field_alone_makes_a_basis_stale(field):
    """Kills m02 (only project_version compared): every contracts.STALE_FIELDS field counts on its own."""
    now = BASIS.model_copy(update=CHANGED[field])
    found = workflow.stale(BASIS, now)
    assert found.fields == [field] and found.reviewed == BASIS and found.current == now


def test_the_brandos_version_and_rules_are_recorded_not_compared():
    now = BASIS.model_copy(update={"brandos_version": "0.6.0", "rules_sha256": "1" * 64})
    assert workflow.stale(BASIS, now).fields == []


def test_an_unchanged_basis_is_not_stale():
    assert workflow.stale(BASIS, BASIS.model_copy()).fields == []


# --- next_id (ADR-015) ------------------------------------------------------------------------------------------

@pytest.mark.parametrize(("taken", "prefix", "expected"), [
    ([], "s", "s1"),
    (["s1", "s2"], "s", "s3"),
    ([f"s{n}" for n in range(1, 11)], "s", "s11"),   # kills m07: lexically "s9" is the largest
    (["s2", "s10", "s9"], "s", "s11"),
    (["s1", ".stage-x", "s01", "s0", "notes", "r7", "s3a"], "s", "s2"),
    (["r1", "r2", "s5"], "r", "r3"),
    (["e1", "e1", "e4"], "e", "e5"),
])
def test_next_id_is_one_past_the_largest_number(taken, prefix, expected):
    assert workflow.next_id(taken, prefix) == expected


def test_workflow_names_no_role():
    """ADR-024: who may act is contracts data; workflow.py writes no role word of its own."""
    words = set(get_args(Role))
    tree = ast.parse((Path(workflow.__file__)).read_text(encoding="utf-8"))
    assert sorted({n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and n.value in words}) == []
