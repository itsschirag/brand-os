"""`brandos validate` for Phase 2 records (FR-P2-20). Findings, never fixes.

Lane B. Pure: the store reads the records and hashes the files; these functions compare them.

Every finding's message starts "<file> <record>: ", the file relative to the brand folder and the record's id in it,
so a person can find it. Errors mean a record cannot be trusted; warnings mean something a person should look at.
Nothing here writes or repairs, and no record, however it was hand-edited, makes these functions raise.
"""
from collections import defaultdict
from datetime import date, datetime, timedelta

from ..errors import BrandError
from ..models import (
    FINAL_STATES,
    MAX_EXCEPTION_DAYS,
    Company,
    Rule,
    ExceptionEnd,
    Finding,
    MemoryEntry,
    Project,
    ProjectChange,
    Revision,
    RuleException,
    Submission,
    SubmissionDecision,
)
from .contracts import DECIDER_ROLES, MEMORY_OUTCOMES, OUTCOMES, START_STATE, SUBMIT_BY, TRANSITIONS, SourcedPattern
from .exceptions import active_exceptions
from .policy import decision_problem, exception_problem, may_manage

# Finding.rule for each kind of record problem.
UNKNOWN_PERSON = "unknown-person"
NOT_ALLOWED = "not-allowed"
PROJECT_RECORD = "project-record"
EXCEPTION_RECORD = "exception-record"
EXPIRED_EXCEPTION = "expired-exception"
SUBMISSION_FILES = "submission-files"
SUBMISSION_RECORD = "submission-record"
DECISION_RECORD = "decision-record"
MEMORY_RECORD = "memory-record"
RECORD_DATE = "record-date"
MEMORY_FILE = "memory/index.yaml"
ACTION_OF = {outcome: action for action, outcome in OUTCOMES.items()}  # the action a recorded outcome took


def _error(rule: str, message: str) -> Finding:
    return Finding(severity="error", rule=rule, message=message)


def _warning(rule: str, message: str) -> Finding:
    return Finding(severity="warning", rule=rule, message=message)


def _people(company: Company | None) -> dict[str, str]:
    """Person id to role in company.yaml; empty when there is none."""
    return {p.id: p.role for p in company.people} if company is not None else {}


def _unknown(company: Company | None, person: str, where: str, what: str) -> Finding | None:
    if company is None:
        return _error(UNKNOWN_PERSON, f"{where}: {what} '{person}' cannot be checked: there is no company.yaml")
    if person not in _people(company):
        return _error(UNKNOWN_PERSON, f"{where}: {what} '{person}' is not a person in company.yaml; "
                                      "add them there or correct the id")
    return None


def _when(text: str) -> tuple[datetime | None, str | None]:
    """(time, None) for an ISO date and time with an offset, as the kernel writes it; (None, why) otherwise. A
    hand-written date without an offset cannot be compared with the kernel's, so it is reported, never compared."""
    try:
        at = datetime.fromisoformat(text)
    except ValueError:
        return None, f"date '{text}' is not an ISO date and time"
    if at.tzinfo is None or at.utcoffset() is None:
        return None, f"date '{text}' has no timezone; Brand OS writes UTC with an offset"
    return at, None


# --- projects and exceptions ---------------------------------------------------------------------------------------

def check_project(project: Project, history: list[ProjectChange], exceptions: list[RuleException | ExceptionEnd],
                  company: Company | None, today: date, rules: list[Rule], patterns: list[SourcedPattern]) -> list[Finding]:
    """Errors: a lead, team member, exception owner or adder not in company.yaml; project.yaml differing from the last
    history entry's record; an exception policy.exception_problem refuses (a must_pass rule, a locked or unknown
    pattern: hand-written, or the pattern was locked later); a duplicate exception id or an end without its exception
    (a clone merge), each with a plain fix. Warnings: an expired exception that was never ended."""
    folder = f"projects/{project.id}"
    where = f"{folder}/project.yaml {project.id}"
    out = [f for f in (_unknown(company, project.lead, where, "lead"),
                       *(_unknown(company, p, where, "team member") for p in project.team)) if f]
    if not history:
        out.append(_error(PROJECT_RECORD, f"{folder}/history.yaml {project.id}: no history entry; project.yaml "
                                          "cannot be checked against it"))
    elif history[-1].project != project:
        out.append(_error(PROJECT_RECORD, f"{where}: project.yaml differs from the last entry of history.yaml "
                                          f"(version {history[-1].version}); it was edited by hand. Restore it from "
                                          "that entry, then make the change with brandos project change"))
    return out + _check_exceptions(folder, exceptions, company, today, rules, patterns)


def _manager_problem(company: Company | None, person: str, act: str, where: str, what: str) -> list[Finding]:
    """Unknown person, or one contracts.MANAGE_BY does not allow `act` (policy.may_manage), as findings."""
    if f := _unknown(company, person, where, what):
        return [f]
    try:
        may_manage(company, person, act)
    except BrandError as e:
        return [_error(NOT_ALLOWED, f"{where}: {e}")]
    return []


def _check_exceptions(folder: str, entries: list[RuleException | ExceptionEnd], company: Company | None, today: date,
                      rules: list[Rule], patterns: list[SourcedPattern]) -> list[Finding]:
    file = f"{folder}/exceptions.yaml"
    out: list[Finding] = []
    first: dict[str, RuleException] = {}
    for n, entry in enumerate(entries, start=1):
        if isinstance(entry, ExceptionEnd):
            out += _manager_problem(company, entry.ended_by, "end-exception", f"{file} end of {entry.exception}",
                                    "ended by")
            continue
        where = f"{file} {entry.id}"
        out += [f for f in [_unknown(company, entry.owner, where, "owner")] if f]
        out += _manager_problem(company, entry.added_by, "add-exception", where, "added by")
        out += _check_until(entry, where)
        if entry.id in first:
            # ADR-015: two clones each added an e<n>; the first entry counts, this one is never used.
            out.append(_error(EXCEPTION_RECORD, f"{where}: entry {n} repeats exception id {entry.id} (a clone merge); "
                                                f"only the first {entry.id} counts. Fix: give this one a new id or "
                                                "remove it by hand, then commit"))
        else:
            first[entry.id] = entry
    ended = {e.exception for e in entries if isinstance(e, ExceptionEnd)}
    for missing in sorted(ended - set(first)):
        out.append(_error(EXCEPTION_RECORD, f"{file} end of {missing}: names an exception that is not in the file "
                                            "(a clone merge?). Fix: restore the exception it ends or remove the end "
                                            "entry by hand, then commit"))
    for exception in first.values():
        if exception.id in ended:
            continue
        if (why := exception_problem(exception, rules, patterns)) is not None:
            out.append(_error(EXCEPTION_RECORD, f"{file} {exception.id}: may not apply and is never applied: {why}. "
                                                "Fix: end it with brandos exception end"))
    for exception in active_exceptions(entries, today)[1]:
        out.append(_warning(EXPIRED_EXCEPTION, f"{file} {exception.id}: expired on {exception.until} and is ignored; "
                                               "end it with brandos exception end, or add a new one"))
    return out


def _check_until(exception: RuleException, where: str) -> list[Finding]:
    """FR-P2-17 re-checked on the record: `until` no earlier than the day it was added and at most MAX_EXCEPTION_DAYS
    after it (policy.check_exception measures from today, which validate cannot use for an old record)."""
    added, why = _when(exception.added)
    if added is None:
        return [_error(RECORD_DATE, f"{where}: added {why}")]
    until, first_day = date.fromisoformat(exception.until), added.date()
    if until < first_day:
        return [_error(EXCEPTION_RECORD, f"{where}: until {exception.until} is before the day it was added ({first_day})")]
    if until > first_day + timedelta(days=MAX_EXCEPTION_DAYS):
        return [_error(EXCEPTION_RECORD, f"{where}: until {exception.until} is more than {MAX_EXCEPTION_DAYS} days after "
                                         f"it was added ({first_day}); written by hand. Fix: end it and add a new one")]
    return []


# --- submissions ---------------------------------------------------------------------------------------------------

def check_submission(submission: Submission, revisions: list[Revision], decisions: list[SubmissionDecision],
                     hashes: dict[str, dict[str, str | None]], company: Company | None, project: Project) -> list[Finding]:
    """Errors: a missing file (hash None), a file whose sha256 differs from its revision record, a submitter or
    decider not in company.yaml, a decision on a revision that does not exist or was not the latest when decided,
    records that break the transition table (read from contracts, not workflow), and every decision re-checked
    (ADR-014, ADR-017): an error for each decision policy.decision_problem refuses (decider unknown, own work in any
    revision, no recorded decider_role, a recorded role that is not a decider role, a withdrawal by someone other
    than the submitter or the lead); a warning when the recorded role was a decider role but the decider's role in
    today's company.yaml is not (// OQ-P2-15 assumption). `hashes` maps revision id to file name to the sha256 of the
    bytes on disk. `project` is the submission's project, for the lead in the withdrawal check (CR-14)."""
    folder = f"projects/{submission.project}/submissions/{submission.id}"
    out = [f for f in [_unknown(company, submission.submitted_by, f"{folder}/submission.yaml {submission.id}",
                                "submitter")] if f]
    times, date_findings = _times(folder, submission, revisions, decisions)
    out += _check_revisions(folder, submission, revisions, hashes, company, project, times)
    out += date_findings
    out += _check_decisions(folder, submission, revisions, decisions, company, project, times)
    out += _check_transitions(folder, submission, revisions, decisions, times)
    return out


def _rev_where(folder: str, submission: Submission, revision: Revision) -> str:
    return f"{folder}/{revision.id}/revision.yaml {submission.id}/{revision.id}"


def _dec_where(folder: str, submission: Submission, n: int, decision: SubmissionDecision) -> str:
    return (f"{folder}/decisions.yaml decision {n} ({decision.outcome} of {submission.id}/{decision.revision} "
            f"by {decision.decided_by})")


def _times(folder: str, submission: Submission, revisions: list[Revision], decisions: list[SubmissionDecision]
           ) -> tuple[dict[int, datetime], list[Finding]]:
    """The usable time of every record, keyed by id(); an error on each record whose date cannot be compared. Records
    left out here are left out of every order check below, which says so."""
    times: dict[int, datetime] = {}
    out: list[Finding] = []
    for revision in revisions:
        at, why = _when(revision.created)
        if at is None:
            out.append(_error(RECORD_DATE, f"{_rev_where(folder, submission, revision)}: created {why}; left out of "
                                           "the order checks"))
        else:
            times[id(revision)] = at
    for n, decision in enumerate(decisions, start=1):
        at, why = _when(decision.date)
        if at is None:
            out.append(_error(RECORD_DATE, f"{_dec_where(folder, submission, n, decision)}: {why}; left out of the "
                                           "order checks"))
        else:
            times[id(decision)] = at
    dated = [r for r in revisions if id(r) in times]
    for before, after in zip(dated, dated[1:]):
        if times[id(after)] < times[id(before)]:
            out.append(_error(SUBMISSION_RECORD, f"{_rev_where(folder, submission, after)}: created {after.created}, "
                                                 f"before {before.id} ({before.created}); revision dates must not run "
                                                 "backwards"))
    return times, out


def _check_revisions(folder: str, submission: Submission, revisions: list[Revision],
                     hashes: dict[str, dict[str, str | None]], company: Company | None, project: Project,
                     times: dict[int, datetime]) -> list[Finding]:
    out: list[Finding] = []
    if not revisions:
        out.append(_error(SUBMISSION_RECORD, f"{folder}/submission.yaml {submission.id}: has no revision; r1 is "
                                             "written with the submission. Restore r1 from git"))
    elif [r.id for r in revisions] != [f"r{k}" for k in range(1, len(revisions) + 1)]:
        out.append(_error(SUBMISSION_RECORD, f"{folder}/submission.yaml {submission.id}: has revisions "
                                             f"{', '.join(r.id for r in revisions)}; they must run r1, r2, ... with "
                                             "no gap"))
    for revision in revisions:
        where = _rev_where(folder, submission, revision)
        if revision.submission != submission.id:
            out.append(_error(SUBMISSION_RECORD, f"{where}: names submission {revision.submission}"))
        if f := _unknown(company, revision.submitted_by, where, "submitter"):
            out.append(f)
        elif not _may_submit(revision.submitted_by, project):
            # Team membership has no history (as OQ-P2-15 for roles): today's team is a hint, not proof.
            out.append(_warning(NOT_ALLOWED, f"{where}: '{revision.submitted_by}' is not on the team today; they may "
                                             f"have been when {revision.id} was made"))
        on_disk = hashes.get(revision.id, {})
        for file in revision.files:
            path = f"{folder}/{revision.id}/{file.name}"
            found = on_disk.get(file.name)
            if found is None:
                out.append(_error(SUBMISSION_FILES, f"{path} {submission.id}/{revision.id}: missing; the revision "
                                                    f"records it with sha256 {file.sha256}. Restore it from git"))
            elif found != file.sha256:
                out.append(_error(SUBMISSION_FILES, f"{path} {submission.id}/{revision.id}: changed since it was "
                                                    f"submitted (sha256 {found}, recorded {file.sha256}). Restore it "
                                                    "from git; new work is a new revision"))
    return out


def _may_submit(person: str, project: Project) -> bool:
    """contracts.SUBMIT_BY as data: "lead" is the project's lead, "team" its team. Read against today's project."""
    return ("lead" in SUBMIT_BY and person == project.lead) or ("team" in SUBMIT_BY and person in project.team)


def _check_decisions(folder: str, submission: Submission, revisions: list[Revision],
                     decisions: list[SubmissionDecision], company: Company | None, project: Project,
                     times: dict[int, datetime]) -> list[Finding]:
    by_id = {r.id: r for r in revisions}
    roles = _people(company)
    out: list[Finding] = []
    for n, decision in enumerate(decisions, start=1):
        where = _dec_where(folder, submission, n, decision)
        if decision.submission != submission.id:
            out.append(_error(DECISION_RECORD, f"{where}: names submission {decision.submission}"))
        if decision.revision not in by_id:
            out.append(_error(DECISION_RECORD, f"{where}: revision {decision.revision} does not exist"))
        elif problem := _not_latest(decision, revisions, times):
            out.append(_error(DECISION_RECORD, f"{where}: {problem}"))
        if (problem := decision_problem(company, decision, submission, revisions, project)) is not None:
            out.append(_error(DECISION_RECORD, f"{where}: {problem}"))
        elif (decision.outcome != "withdrawn" and decision.decider_role in DECIDER_ROLES
              and roles.get(decision.decided_by) not in DECIDER_ROLES):
            # // OQ-P2-15 assumption: valid when made; only a warning that the role has changed since.
            out.append(_warning(DECISION_RECORD, f"{where}: decided as {decision.decider_role}; company.yaml now "
                                                 f"gives {decision.decided_by} the role {roles.get(decision.decided_by)}, "
                                                 "which may not decide. The decision stands"))
    return out


def _not_latest(decision: SubmissionDecision, revisions: list[Revision], times: dict[int, datetime]) -> str | None:
    """Why the decided revision was not the latest when the decision was made (ADR-017), or None. Records whose
    dates cannot be compared were reported by _times and are left out here."""
    decided_at = times.get(id(decision))
    if decided_at is None:
        return None
    for revision in revisions:
        made_at = times.get(id(revision))
        if made_at is None:
            continue
        if revision.id == decision.revision and made_at > decided_at:
            return f"made at {decision.date}, before {revision.id} existed ({revision.created})"
        if _number(revision.id) > _number(decision.revision) and made_at <= decided_at:
            return (f"{revision.id} was added at {revision.created}, before this decision, so {decision.revision} "
                    "was not the latest revision when it was decided")
    return None


def _number(revision_id: str) -> int:
    return int(revision_id[1:])


def _check_transitions(folder: str, submission: Submission, revisions: list[Revision],
                       decisions: list[SubmissionDecision], times: dict[int, datetime]) -> list[Finding]:
    """Replay r2.. as revise and each decision as its action, in date order (a revision first on a tie), against
    contracts.TRANSITIONS. A pair the table does not hold is an error; the state stays as it was, as the kernel would
    have refused it. Not replayed when a record's date is unusable: the order is unknown, and the finding says so."""
    if any(id(r) not in times for r in revisions) or any(id(d) not in times for d in decisions):
        return [_error(SUBMISSION_RECORD, f"{folder}/decisions.yaml {submission.id}: the order of revisions and "
                                          "decisions was not checked against the transition table, because a date "
                                          "above cannot be compared; fix it and validate again")]
    events: list[tuple[datetime, int, str, str]] = []
    for revision in revisions[1:]:
        events.append((times[id(revision)], 0, "revise", _rev_where(folder, submission, revision)))
    for n, decision in enumerate(decisions, start=1):
        events.append((times[id(decision)], 1, ACTION_OF[decision.outcome], _dec_where(folder, submission, n, decision)))
    out, state = [], START_STATE
    for _, _, action, where in sorted(events, key=lambda e: (e[0], e[1])):
        if (state, action) in TRANSITIONS:
            state = TRANSITIONS[(state, action)]
            continue
        allowed = [a for (s, a) in TRANSITIONS if s == state]
        out.append(_error(SUBMISSION_RECORD, f"{where}: '{action}' is not allowed when the submission is {state} "
                                             f"(allowed: {', '.join(allowed) or 'nothing, it is final'}); "
                                             "the record was written by hand or merged from another clone"))
    return out


# --- memory --------------------------------------------------------------------------------------------------------

def final_decision(decisions: list[SubmissionDecision]) -> SubmissionDecision | None:
    """The decision that made the submission final: the earliest by date (file order on a tie) whose outcome is a
    final state. Every later final decision is refused by the transition replay above, so validate's memory check and
    its transition check agree on it. None when there is none, or when a final decision's date cannot be compared
    (check_submission reports that date)."""
    finals = [(n, d) for n, d in enumerate(decisions) if d.outcome in FINAL_STATES]
    dated = [(at, n, d) for n, d in finals if (at := _when(d.date)[0]) is not None]
    if not finals or len(dated) < len(finals):
        return None
    return min(dated, key=lambda f: (f[0], f[1]))[2]


def check_memory(entries: list[MemoryEntry],
                 decisions: dict[tuple[str, str], list[SubmissionDecision]]) -> list[Finding]:
    """Errors: a memory entry with no submission, one that disagrees with the submission's final decision, and a
    (project, submission) with more than one entry (a clone merge, ADR-015: its references are withheld until
    fixed), naming every entry and the fix ("keep the entry that matches the submission's final decision, remove
    the others by hand and commit"). Warnings: a final decision with no memory entry (an interrupted decision,
    ADR-014; check_submission says whether the repair will take it). `decisions` maps (project, submission) to that
    submission's decisions."""
    out: list[Finding] = []
    numbered: dict[tuple[str, str], list[int]] = defaultdict(list)
    for n, entry in enumerate(entries, start=1):
        key = (entry.project, entry.submission)
        numbered[key].append(n)
        where = f"{MEMORY_FILE} entry {n} ({entry.project}/{entry.submission} {entry.outcome})"
        if key not in decisions:
            out.append(_error(MEMORY_RECORD, f"{where}: there is no submission {entry.project}/{entry.submission}"))
        elif not _unknown_order(decisions[key]) and (problem := _disagrees(entry, final_decision(decisions[key]))):
            out.append(_error(MEMORY_RECORD, f"{where}: {problem}"))
    for (project, submission), numbers in numbered.items():
        if len(numbers) > 1:
            out.append(_error(MEMORY_RECORD, f"{MEMORY_FILE} {project}/{submission}: entries "
                                             f"{', '.join(map(str, numbers))} are all for it (a clone merge); its "
                                             "references are withheld until fixed. Fix: keep the entry that matches "
                                             "the submission's final decision, remove the others by hand and commit"))
    for (project, submission), recorded in decisions.items():
        final = final_decision(recorded)
        if final is not None and final.outcome in MEMORY_OUTCOMES and (project, submission) not in numbered:
            out.append(_warning(MEMORY_RECORD, f"{MEMORY_FILE} {project}/{submission}: was {final.outcome} but has no "
                                               "memory entry (an interrupted decision); the next decision on this "
                                               "brand adds it if the decision is valid, see the submission's findings"))
    return out


def _unknown_order(decisions: list[SubmissionDecision]) -> bool:
    """A final decision's date cannot be compared, so which one is final is unknown; check_submission reports it."""
    return any(d.outcome in FINAL_STATES and _when(d.date)[0] is None for d in decisions)


def _disagrees(entry: MemoryEntry, final: SubmissionDecision | None) -> str | None:
    if final is None:
        return "the submission has no approval or rejection"
    if final.outcome not in MEMORY_OUTCOMES:
        return f"the submission was {final.outcome}, which never enters memory"
    differs = [f"{name} {mine!r} (the decision says {theirs!r})"
               for name, mine, theirs in (("outcome", entry.outcome, final.outcome),
                                          ("revision", entry.revision, final.revision),
                                          ("decided_by", entry.decided_by, final.decided_by),
                                          ("reason", entry.reason, final.reason))
               if mine != theirs]
    return f"disagrees with the submission's final decision: {'; '.join(differs)}" if differs else None
