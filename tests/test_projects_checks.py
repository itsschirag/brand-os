"""`brandos validate` for Phase 2 records (FR-P2-20, ADR-014, ADR-015, ADR-017, ADR-020): brandos/projects/checks.py,
lane B. Each test plants one bad record into an otherwise clean set and expects exactly the finding it should give,
named by file and record id; the clean set gives none, so a check that fires on everything fails too.
"""
import ast
from datetime import date
from pathlib import Path

import pytest

from brandos.models import (
    Basis,
    Company,
    ExceptionEnd,
    MemoryEntry,
    Pattern,
    Person,
    Project,
    ProjectChange,
    Revision,
    Rule,
    RuleException,
    StoredReview,
    Submission,
    SubmissionDecision,
    SubmittedFile,
)
from brandos.projects import checks
from brandos.projects.contracts import SourcedPattern

TODAY = date(2027, 1, 10)
SHA = "a" * 64
OTHER = "c" * 64


def when(day: int, hour: int = 10) -> str:
    return f"2026-12-{day:02d}T{hour:02d}:00:00.000000+00:00"


COMPANY = Company(schema_version=1, name="Acme", people=[
    Person(id="chirag", name="Chirag", role="founder"),
    Person(id="maya", name="Maya", role="brand-manager"),
    Person(id="priya", name="Priya", role="designer"),
    Person(id="dev", name="Dev", role="designer"),
])
RULES = [Rule(id=i, level=level, judge="code", stages=["express"], engines=["brand"], rule="A rule.", check="A check.",
              evidence="house_rule", informed_by="Test")
         for i, level in (("follow-the-pattern", "scored"), ("readable-contrast", "must_pass"))]
PATTERNS = [SourcedPattern(pattern=Pattern(id=i, name=i.title(), engine="brand", tasks=["post"], channels=["instagram"],
                                           status=status, reason="Because.", colors=["primary"], fonts=["body"]),
                           source="brand", holder="acme")
            for i, status in (("social-post", "flexible"), ("hero", "locked"))]
BASIS = Basis(brand="acme", lineage=[{"id": "acme", "version": "1.0"}], patterns=[], project="spring",
              project_version=1, brandos_version="0.5.0", rules_sha256="b" * 64)
REVIEW = StoredReview(basis=BASIS, pattern="social-post", passed_code_checks=True)


def project(**kw) -> Project:
    return Project(**{"schema_version": 1, "id": "spring", "name": "Spring", "lead": "chirag", "team": ["priya", "dev"],
                      "version": 1, **kw})


def history(p: Project | None = None) -> list[ProjectChange]:
    return [ProjectChange(version=1, action="created", changed_by="chirag", login="chirag", reason="Launch",
                          date=when(1), project=p or project())]


def exc(id="e1", rule="follow-the-pattern", pattern="social-post", until="2027-01-31", owner="chirag",
        added_by="chirag") -> RuleException:
    return RuleException(kind="exception", id=id, rule=rule, pattern=pattern, owner=owner, reason="Square test",
                         until=until, added_by=added_by, login=added_by, added=when(2))


def end(id="e1", by="chirag") -> ExceptionEnd:
    return ExceptionEnd(kind="end", exception=id, ended_by=by, login=by, reason="Done", date=when(3))


def check_project(p=None, hist=None, entries=(), company=COMPANY):
    p = p or project()
    return checks.check_project(p, history(p) if hist is None else hist, list(entries), company, TODAY, RULES, PATTERNS)


SUB = Submission(schema_version=1, id="s1", brand="acme", project="spring", pattern="social-post",
                 submitted_by="priya", created=when(4))
FILE = SubmittedFile(name="poster.svg", sha256=SHA, bytes=1200)


def revision(id="r1", by="priya", day=4, files=(FILE,), submission="s1") -> Revision:
    return Revision(schema_version=1, id=id, submission=submission, submitted_by=by, created=when(day),
                    files=list(files), review=REVIEW)


def decision(outcome="approved", revision="r1", by="maya", role="brand-manager", day=5, reason="On brand",
             submission="s1") -> SubmissionDecision:
    return SubmissionDecision(submission=submission, revision=revision, outcome=outcome, decided_by=by,
                              decider_role=role, login=by, reason=reason, date=when(day), reviewed=BASIS)


def hashes(revisions) -> dict[str, dict[str, str | None]]:
    return {r.id: {f.name: f.sha256 for f in r.files} for r in revisions}


def check_submission(revisions=None, decisions=(), on_disk=None, company=COMPANY, sub=SUB, p=None):
    revisions = [revision()] if revisions is None else revisions
    return checks.check_submission(sub, revisions, list(decisions), hashes(revisions) if on_disk is None else on_disk,
                                   company, p or project())


def memory(submission="s1", outcome="approved", revision="r1", by="maya", reason="On brand", project="spring"):
    return MemoryEntry(project=project, submission=submission, revision=revision, pattern="social-post",
                       pattern_source="brand", submitted_by="priya", decided_by=by, outcome=outcome, reason=reason,
                       date=when(5), basis=BASIS, files=[FILE])


def found(findings, severity=None):
    return [(f.severity, f.rule) for f in findings if severity in (None, f.severity)]


def only(findings):
    """The single finding a planted record gives; fails when there are none or more."""
    assert len(findings) == 1, [f.message for f in findings]
    return findings[0]


# --- clean records give nothing -----------------------------------------------------------------------------------

def test_clean_records_give_no_finding():
    assert check_project(entries=[exc(), exc("e2", until="2027-01-10"), exc("e3"), end("e3")]) == []
    revisions = [revision(), revision("r2", day=6)]
    decisions = [decision("changes-requested", day=5), decision("approved", "r2", day=7)]
    assert check_submission(revisions, decisions) == []
    assert checks.check_memory([memory(revision="r2")], {("spring", "s1"): decisions}) == []


def test_a_withdrawal_by_the_submitter_and_an_open_submission_give_nothing():
    assert check_submission(decisions=[decision("withdrawn", by="priya", role="designer")]) == []
    assert check_submission() == []
    assert checks.check_memory([], {("spring", "s1"): [decision("withdrawn", by="priya", role="designer")]}) == []


# --- projects: unknown people, hand edits -------------------------------------------------------------------------

@pytest.mark.parametrize(("p", "who"), [(project(lead="zed"), "lead 'zed'"),
                                        (project(team=["priya", "zed"]), "team member 'zed'")])
def test_an_unknown_lead_or_team_member_is_an_error(p, who):
    f = only(check_project(p))
    assert (f.severity, f.rule) == ("error", "unknown-person")
    assert f.message.startswith("projects/spring/project.yaml spring:") and who in f.message


def test_no_company_yaml_is_an_error_for_every_person_named():
    findings = check_project(company=None)
    assert found(findings) == [("error", "unknown-person")] * 3 and all("company.yaml" in f.message for f in findings)


def test_project_yaml_differing_from_its_history_is_an_error():
    f = only(check_project(project(goal="Edited by hand"), hist=history()))
    assert (f.severity, f.rule) == ("error", "project-record")
    assert "projects/spring/project.yaml spring" in f.message and "version 1" in f.message


def test_a_project_with_no_history_is_an_error():
    f = only(check_project(hist=[]))
    assert f.rule == "project-record" and f.message.startswith("projects/spring/history.yaml")


# --- exceptions ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize(("e", "who"), [(exc(owner="zed"), "owner 'zed'"), (exc(added_by="zed"), "added by 'zed'")])
def test_an_unknown_exception_owner_or_adder_is_an_error(e, who):
    f = only(check_project(entries=[e]))
    assert (f.severity, f.rule) == ("error", "unknown-person")
    assert f.message.startswith("projects/spring/exceptions.yaml e1:") and who in f.message


def test_an_unknown_person_ending_an_exception_is_an_error():
    f = only(check_project(entries=[exc(), end(by="zed")]))
    assert f.rule == "unknown-person" and "end of e1" in f.message


def test_an_expired_exception_never_ended_is_a_warning():
    f = only(check_project(entries=[exc("e2", until="2027-01-09")]))
    assert (f.severity, f.rule) == ("warning", "expired-exception")
    assert f.message.startswith("projects/spring/exceptions.yaml e2:") and "2027-01-09" in f.message
    assert check_project(entries=[exc("e2", until="2027-01-09"), end("e2")]) == []


@pytest.mark.parametrize(("e", "why"), [
    (exc(rule="readable-contrast", pattern=None), "must_pass"),
    (exc(pattern="hero"), "locked"),                # hand-written, or the pattern was locked later
    (exc(pattern="gone"), "not a pattern"),
    (exc(rule="no-such-rule"), "not a loaded rule"),
])
def test_an_exception_that_may_not_apply_is_an_error(e, why):
    f = only(check_project(entries=[e]))
    assert (f.severity, f.rule) == ("error", "exception-record")
    assert f.message.startswith("projects/spring/exceptions.yaml e1:") and why in f.message and "end it" in f.message


def test_an_ended_exception_that_may_not_apply_is_not_reported():
    assert check_project(entries=[exc(rule="readable-contrast"), end()]) == []


def test_a_duplicate_exception_id_is_an_error_with_the_fix():
    f = only(check_project(entries=[exc(), exc(until="2027-01-20")]))
    assert (f.severity, f.rule) == ("error", "exception-record")
    assert "projects/spring/exceptions.yaml" in f.message and "e1" in f.message and "entry 2" in f.message
    assert "only the first e1 counts" in f.message and "Fix:" in f.message and "commit" in f.message


def test_an_end_without_its_exception_is_an_error_with_the_fix():
    f = only(check_project(entries=[exc(), end("e7")]))
    assert (f.severity, f.rule) == ("error", "exception-record")
    assert "projects/spring/exceptions.yaml" in f.message and "e7" in f.message and "Fix:" in f.message


# --- submissions: files ------------------------------------------------------------------------------------------

def test_a_missing_file_is_an_error():
    f = only(check_submission(on_disk={"r1": {"poster.svg": None}}))
    assert (f.severity, f.rule) == ("error", "submission-files")
    assert f.message.startswith("projects/spring/submissions/s1/r1/poster.svg s1/r1:") and "missing" in f.message


def test_a_revision_with_no_files_on_disk_reports_each_file_missing():
    second = SubmittedFile(name="back.png", sha256=SHA, bytes=10)
    findings = check_submission([revision(files=(FILE, second))], on_disk={})
    assert found(findings) == [("error", "submission-files")] * 2


def test_an_edited_file_is_an_error_naming_both_hashes():
    f = only(check_submission(on_disk={"r1": {"poster.svg": OTHER}}))
    assert (f.severity, f.rule) == ("error", "submission-files")
    assert "projects/spring/submissions/s1/r1/poster.svg" in f.message and OTHER in f.message and SHA in f.message


# --- submissions: people and the transition table ----------------------------------------------------------------

def test_an_unknown_submitter_is_an_error_on_the_submission_and_the_revision():
    sub = SUB.model_copy(update={"submitted_by": "zed"})
    findings = check_submission([revision(by="zed")], sub=sub)
    assert found(findings) == [("error", "unknown-person")] * 2
    assert findings[0].message.startswith("projects/spring/submissions/s1/submission.yaml s1:")
    assert findings[1].message.startswith("projects/spring/submissions/s1/r1/revision.yaml s1/r1:")


def test_an_unknown_decider_is_an_error():
    f = only(check_submission(decisions=[decision(by="zed")]))
    assert (f.severity, f.rule) == ("error", "decision-record")
    assert f.message.startswith("projects/spring/submissions/s1/decisions.yaml decision 1") and "zed" in f.message


def test_revisions_with_a_gap_are_an_error():
    f = only(check_submission([revision(), revision("r3", day=6)]))
    assert f.rule == "submission-record" and "r1, r3" in f.message


def test_a_second_final_decision_breaks_the_transition_table():
    """A clone merge: X approved s1, Y rejected it. The second is an error; the first stands."""
    decisions = [decision("approved", day=5), decision("rejected", by="chirag", role="founder", day=6)]
    f = only(check_submission(decisions=decisions))
    assert (f.severity, f.rule) == ("error", "submission-record")
    assert "decisions.yaml decision 2 (rejected of s1/r1 by chirag)" in f.message and "approved" in f.message


def test_a_revision_after_approval_breaks_the_transition_table():
    f = only(check_submission([revision(), revision("r2", day=6)], decisions=[decision(day=5)]))
    assert f.rule == "submission-record" and "r2/revision.yaml s1/r2:" in f.message and "'revise'" in f.message


def test_an_approval_from_changes_requested_breaks_the_transition_table():
    """OQ-P2-08: a decision is made only on an open submission."""
    decisions = [decision("changes-requested", day=5), decision("approved", day=6)]
    f = only(check_submission(decisions=decisions))
    assert f.rule == "submission-record" and "decision 2" in f.message and "changes-requested" in f.message


def test_checks_read_the_transition_table_from_contracts_not_workflow():
    tree = ast.parse(Path(checks.__file__).read_text(encoding="utf-8"))
    imported = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    named = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
    assert "contracts" in imported and "workflow" not in imported and "workflow" not in named
    assert not any(isinstance(n, ast.Name) and n.id == "workflow" for n in ast.walk(tree))


# --- submissions: who decided (ADR-014, ADR-017, OQ-P2-15) --------------------------------------------------------

def test_a_decision_by_the_submitter_is_an_error():
    f = only(check_submission(decisions=[decision(by="priya", role="founder")]))
    assert (f.severity, f.rule) == ("error", "decision-record") and "own work" in f.message


def test_a_decision_by_any_revisions_submitter_is_an_error():
    """r1 priya, r2 maya, r3 priya: maya made a middle revision and may not decide."""
    revisions = [revision(), revision("r2", by="maya", day=6), revision("r3", day=8)]
    decisions = [decision("changes-requested", by="chirag", role="founder", day=5),
                 decision("changes-requested", "r2", by="chirag", role="founder", day=7),
                 decision("approved", "r3", by="maya", day=9)]
    f = only(check_submission(revisions, decisions, p=project(team=["priya", "maya"])))
    assert f.rule == "decision-record" and "decision 3" in f.message and "own work" in f.message


@pytest.mark.parametrize(("role", "why"), [(None, "no decider_role"), ("designer", "not a decider role")])
def test_a_decision_with_no_role_or_a_non_decider_role_is_an_error(role, why):
    f = only(check_submission(decisions=[decision(role=role)]))
    assert (f.severity, f.rule) == ("error", "decision-record") and why in f.message and "maya" in f.message


def test_a_valid_deciders_role_changed_since_is_only_a_warning():
    company = COMPANY.model_copy(update={"people": [p.model_copy(update={"role": "designer"}) if p.id == "maya" else p
                                                    for p in COMPANY.people]})
    f = only(check_submission(decisions=[decision()], company=company))
    assert (f.severity, f.rule) == ("warning", "decision-record")
    assert "maya" in f.message and "brand-manager" in f.message and "designer" in f.message


def test_a_role_changed_between_decider_roles_gives_nothing():
    company = COMPANY.model_copy(update={"people": [p.model_copy(update={"role": "creative-director"})
                                                    if p.id == "maya" else p for p in COMPANY.people]})
    assert check_submission(decisions=[decision()], company=company) == []


def test_a_withdrawal_by_an_unknown_person_is_an_error():
    f = only(check_submission(decisions=[decision("withdrawn", by="zed", role=None)]))
    assert f.rule == "decision-record" and "zed" in f.message


# --- submissions: the decided revision ---------------------------------------------------------------------------

def test_a_decision_on_a_revision_that_does_not_exist_is_an_error():
    f = only(check_submission(decisions=[decision(revision="r4")]))
    assert f.rule == "decision-record" and "r4 does not exist" in f.message


def test_a_decision_on_a_revision_that_was_not_the_latest_at_its_date_is_an_error():
    """r2 came in on day 6; a decision on r1 dated day 7 was made on work that was no longer the latest."""
    revisions = [revision(), revision("r2", day=6)]
    decisions = [decision("changes-requested", by="chirag", role="founder", day=5),
                 decision("approved", "r1", day=7)]
    f = only(check_submission(revisions, decisions))
    assert (f.severity, f.rule) == ("error", "decision-record")
    assert "decision 2" in f.message and "r2 was added" in f.message and "not the latest" in f.message


def test_a_decision_dated_before_its_revision_existed_is_an_error():
    f = only(check_submission([revision(day=6)], decisions=[decision(day=5)]))
    assert f.rule == "decision-record" and "before r1 existed" in f.message


# --- memory ------------------------------------------------------------------------------------------------------

def test_a_memory_entry_with_no_submission_is_an_error():
    f = only(checks.check_memory([memory(submission="s9")], {("spring", "s1"): []}))
    assert (f.severity, f.rule) == ("error", "memory-record")
    assert f.message.startswith("memory/index.yaml entry 1 (spring/s9 approved)") and "no submission" in f.message


@pytest.mark.parametrize(("entry", "what"), [(memory(outcome="rejected"), "outcome"), (memory(by="chirag"), "decided_by"),
                                             (memory(reason="Other"), "reason"), (memory(revision="r2"), "revision")])
def test_a_memory_entry_disagreeing_with_the_final_decision_is_an_error(entry, what):
    f = only(checks.check_memory([entry], {("spring", "s1"): [decision()]}))
    assert (f.severity, f.rule) == ("error", "memory-record") and what in f.message


def test_memory_is_compared_with_the_first_final_decision():
    """The first approval or rejection made the submission final; a later one (a clone merge) breaks the table and
    check_submission reports it. The memory entry of the first agrees."""
    decisions = [decision("approved"), decision("rejected", by="chirag", role="founder", day=6, reason="Off")]
    assert checks.check_memory([memory()], {("spring", "s1"): decisions}) == []
    f = only(checks.check_memory([memory(outcome="rejected", by="chirag", reason="Off")], {("spring", "s1"): decisions}))
    assert "outcome" in f.message


def test_a_memory_entry_for_a_submission_with_no_final_decision_is_an_error():
    f = only(checks.check_memory([memory()], {("spring", "s1"): [decision("changes-requested")]}))
    assert f.rule == "memory-record" and "no approval or rejection" in f.message


def test_a_final_decision_without_a_memory_entry_is_a_warning():
    f = only(checks.check_memory([], {("spring", "s1"): [decision("rejected")]}))
    assert (f.severity, f.rule) == ("warning", "memory-record")
    assert f.message.startswith("memory/index.yaml spring/s1: was rejected") and "interrupted" in f.message


def test_a_doubled_memory_entry_is_an_error_naming_every_entry_and_the_fix():
    """ADR-015: two clones merged. Both entries named, references withheld, the spec's fix word for word."""
    entries = [memory(), memory(submission="s2"), memory(reason="Other clone")]
    decisions = {("spring", "s1"): [decision()], ("spring", "s2"): [decision(submission="s2")]}
    findings = checks.check_memory(entries, decisions)
    dup = [f for f in findings if "clone merge" in f.message]
    assert len(dup) == 1 and dup[0].severity == "error"
    assert "entries 1, 3" in dup[0].message and "spring/s1" in dup[0].message and "withheld" in dup[0].message
    assert ("keep the entry that matches the submission's final decision, remove the others by hand and commit"
            in dup[0].message)
    # the entry that disagrees is named too, so the person knows which to remove
    assert [f.message.split(":")[0] for f in findings if f not in dup] == ["memory/index.yaml entry 3 (spring/s1 approved)"]


def test_identical_doubled_entries_give_only_the_duplicate_error():
    f = only(checks.check_memory([memory(), memory()], {("spring", "s1"): [decision()]}))
    assert "entries 1, 2" in f.message


# --- dates: hand-written dates are reported, never raised on (audit F1, F6) --------------------------------------

NO_ZONE = "has no timezone; Brand OS writes UTC with an offset"


@pytest.mark.parametrize("value", ["2026-12-05T10:00:00", "2026-12-05"], ids=["naive time", "date only"])
def test_a_decision_date_with_no_timezone_beside_kernel_dates_is_an_error_not_a_crash(value):
    d = decision().model_copy(update={"date": value})
    findings = check_submission(decisions=[d])
    dated = [f for f in findings if f.rule == "record-date"]
    assert len(dated) == 1 and NO_ZONE in dated[0].message
    assert dated[0].message.startswith("projects/spring/submissions/s1/decisions.yaml decision 1 (approved of s1/r1")
    assert [f for f in findings if "not checked against the transition table" in f.message]
    assert checks.check_memory([memory()], {("spring", "s1"): [d]}) == []   # final unknown: the submission says why


@pytest.mark.parametrize("value", ["2026-12-04T10:00:00", "2026-12-04"], ids=["naive time", "date only"])
def test_a_revision_date_with_no_timezone_beside_kernel_dates_is_an_error_not_a_crash(value):
    r2 = revision("r2", day=6).model_copy(update={"created": value})
    findings = check_submission([revision(), r2], decisions=[decision("changes-requested", day=5),
                                                             decision("approved", "r2", day=7)])
    dated = [f for f in findings if f.rule == "record-date"]
    assert len(dated) == 1 and NO_ZONE in dated[0].message
    assert dated[0].message.startswith("projects/spring/submissions/s1/r2/revision.yaml s1/r2:")


def test_a_revision_with_a_malformed_date_is_reported_on_that_revision_without_any_decision():
    r1 = revision().model_copy(update={"created": "last week"})
    findings = check_submission([r1])
    assert [f.message.split(":")[0] for f in findings if f.rule == "record-date"] == [
        "projects/spring/submissions/s1/r1/revision.yaml s1/r1"]
    assert any("not checked against the transition table" in f.message for f in findings)


def test_a_malformed_decision_date_is_reported_not_skipped():
    d = decision().model_copy(update={"date": "yesterday"})
    findings = check_submission(decisions=[d])
    assert any(f.rule == "record-date" and "'yesterday' is not an ISO date" in f.message for f in findings)
    assert any("not checked against the transition table" in f.message for f in findings)


def test_revision_dates_running_backwards_are_an_error():
    f = only(check_submission([revision(day=6), revision("r2", day=4)]))
    assert (f.severity, f.rule) == ("error", "submission-record")
    assert f.message.startswith("projects/spring/submissions/s1/r2/revision.yaml s1/r2:") and "backwards" in f.message


def test_an_exception_added_date_with_no_timezone_is_an_error():
    e = exc().model_copy(update={"added": "2026-12-02"})
    f = only(check_project(entries=[e]))
    assert f.rule == "record-date" and f.message.startswith("projects/spring/exceptions.yaml e1:") and NO_ZONE in f.message


# --- structure: no revision, records naming another submission, history (audit F2, F3) ---------------------------

def test_a_submission_with_no_revision_is_an_error():
    f = only(check_submission([], on_disk={}))
    assert (f.severity, f.rule) == ("error", "submission-record")
    assert f.message.startswith("projects/spring/submissions/s1/submission.yaml s1:") and "no revision" in f.message


def test_a_revision_naming_another_submission_is_an_error():
    f = only(check_submission([revision(submission="s2")]))
    assert f.rule == "submission-record" and f.message.endswith("names submission s2")


def test_a_decision_naming_another_submission_is_an_error():
    f = only(check_submission(decisions=[decision(submission="s2")]))
    assert f.rule == "decision-record" and f.message.endswith("names submission s2")


def test_project_yaml_is_compared_with_the_last_of_several_history_entries():
    v1 = project()
    v2 = project(goal="Launch the lamp", version=2)
    hist = [*history(v1), ProjectChange(version=2, action="changed", changed=["goal"], changed_by="chirag",
                                        login="chirag", reason="Clearer goal", date=when(2), project=v2)]
    assert check_project(v2, hist=hist) == []
    f = only(check_project(v1, hist=hist))          # a hand edit that put version 1 back
    assert f.rule == "project-record" and "version 2" in f.message


def test_a_decision_at_the_same_time_as_a_later_revision_was_not_on_the_latest():
    """The kernel writes r2 and then any decision; equal times mean r2 already existed."""
    revisions = [revision(), revision("r2", day=6)]
    decisions = [decision("changes-requested", by="chirag", role="founder", day=5), decision("approved", "r1", day=6)]
    f = only(check_submission(revisions, decisions))
    assert f.rule == "decision-record" and "decision 2" in f.message and "not the latest" in f.message


def test_the_role_changed_warning_never_fires_on_a_withdrawal():
    """The lead withdrew as founder and is a designer today: a withdrawal needs no decider role, so nothing."""
    company = COMPANY.model_copy(update={"people": [p.model_copy(update={"role": "designer"}) if p.id == "chirag" else p
                                                    for p in COMPANY.people]})
    assert check_submission(decisions=[decision("withdrawn", by="chirag", role="founder")], company=company) == []


def test_a_hash_differing_only_after_the_eighth_character_is_an_error():
    f = only(check_submission(on_disk={"r1": {"poster.svg": SHA[:8] + "d" * 56}}))
    assert f.rule == "submission-files"


# --- withdrawals (CR-14, audit F4) -------------------------------------------------------------------------------

@pytest.mark.parametrize(("by", "role"), [("dev", "designer"), ("maya", "brand-manager")],
                         ids=["team designer not the submitter", "brand manager not the lead"])
def test_a_withdrawal_by_neither_the_submitter_nor_the_lead_is_an_error(by, role):
    f = only(check_submission(decisions=[decision("withdrawn", by=by, role=role)]))
    assert (f.severity, f.rule) == ("error", "decision-record") and "neither the submitter nor the project's lead" in f.message


def test_a_withdrawal_by_the_lead_gives_nothing():
    assert check_submission(decisions=[decision("withdrawn", by="chirag", role="founder")]) == []


# --- the final decision is chosen by date, not file order (audit F5) ---------------------------------------------

def test_memory_and_the_transition_check_agree_on_the_final_decision_out_of_file_order():
    """decisions.yaml lists a day-7 rejection before a day-6 approval (a clone merge). By date the approval made it
    final: the replay refuses the rejection, and memory is compared with the approval."""
    decisions = [decision("rejected", by="chirag", role="founder", day=7, reason="Off"), decision("approved", day=6)]
    f = only(check_submission(decisions=decisions))
    assert "decision 1 (rejected" in f.message and "approved" in f.message
    assert checks.final_decision(decisions) is decisions[1]
    assert checks.check_memory([memory()], {("spring", "s1"): decisions}) == []
    assert "outcome" in only(checks.check_memory([memory(outcome="rejected", by="chirag", reason="Off")],
                                                 {("spring", "s1"): decisions})).message


def test_a_memory_entry_for_a_withdrawn_submission_is_an_error():
    decisions = [decision("withdrawn", by="priya", role="designer", day=5), decision("approved", day=6)]
    f = only(checks.check_memory([memory()], {("spring", "s1"): decisions}))
    assert "withdrawn" in f.message


# --- hand-written records re-checked against who may (audit F8) --------------------------------------------------

def test_an_exception_until_more_than_365_days_after_it_was_added_is_an_error():
    assert check_project(entries=[exc(until="2027-12-02")]) == []       # added 2026-12-02: exactly 365 days
    f = only(check_project(entries=[exc(until="2027-12-03")]))
    assert (f.severity, f.rule) == ("error", "exception-record") and "365 days" in f.message


def test_an_exception_until_before_it_was_added_is_an_error():
    f = only([f for f in check_project(entries=[exc(until="2026-12-01")]) if f.rule == "exception-record"])
    assert "before the day it was added" in f.message


def test_an_exception_added_or_ended_by_someone_manage_by_does_not_allow_is_an_error():
    f = only(check_project(entries=[exc(added_by="priya")]))
    assert (f.severity, f.rule) == ("error", "not-allowed") and f.message.startswith("projects/spring/exceptions.yaml e1:")
    f = only(check_project(entries=[exc(), end(by="priya")]))
    assert f.rule == "not-allowed" and f.message.startswith("projects/spring/exceptions.yaml end of e1:")


def test_a_revision_by_someone_not_on_the_team_today_is_only_a_warning():
    """Team membership has no history: maya may have been on the team when r1 was made."""
    f = only(check_submission([revision(by="maya")], sub=SUB.model_copy(update={"submitted_by": "maya"})))
    assert (f.severity, f.rule) == ("warning", "not-allowed")
    assert f.message.endswith("'maya' is not on the team today; they may have been when r1 was made")
    f = only(check_submission([revision(by="zed")], sub=SUB.model_copy(update={"submitted_by": "zed"}))[1:])
    assert (f.severity, f.rule) == ("error", "unknown-person")      # not in company.yaml at all stays an error
    assert check_submission([revision(by="chirag")], sub=SUB.model_copy(update={"submitted_by": "chirag"})) == []


# --- every finding names its file and record (audit F7) ----------------------------------------------------------

def test_every_finding_names_its_file_and_then_its_record_id():
    """Each message starts "<file> <record>:". The planted records use ids (e8, e3, s1/r3, decision 2, entry 3)
    and the expected pairs are listed, so a message that names only its folder fails."""
    findings = [
        *check_project(project(lead="zed", goal="By hand"), hist=history(),
                       entries=[exc("e3", rule="readable-contrast"), end("e8")]),
        *check_submission([revision(), revision("r3", day=6)],
                          decisions=[decision(), decision("rejected", revision="r9", by="chirag", role="founder", day=8)],
                          on_disk={"r1": {"poster.svg": OTHER}, "r3": {}}),
        *checks.check_memory([memory(), memory(reason="Other"), memory(submission="s9")],
                             {("spring", "s1"): [decision()]}),
    ]
    heads = sorted({f.message.split(": ")[0] for f in findings})
    assert heads == sorted({
        "projects/spring/project.yaml spring",
        "projects/spring/exceptions.yaml e3",
        "projects/spring/exceptions.yaml end of e8",
        "projects/spring/submissions/s1/submission.yaml s1",
        "projects/spring/submissions/s1/r3/revision.yaml s1/r3",
        "projects/spring/submissions/s1/r1/poster.svg s1/r1",
        "projects/spring/submissions/s1/r3/poster.svg s1/r3",
        "projects/spring/submissions/s1/decisions.yaml decision 2 (rejected of s1/r9 by chirag)",
        "memory/index.yaml entry 2 (spring/s1 approved)",
        "memory/index.yaml entry 3 (spring/s9 approved)",
        "memory/index.yaml spring/s1",
    })
