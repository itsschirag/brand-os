"""`brandos validate` for Phase 2 records (FR-P2-20). Findings, never fixes.

Lane B. Pure: the store reads the records and hashes the files; these functions compare them.

Every finding names the file (relative to the brand folder) and the record id, so a person can find it. Errors mean a
record cannot be trusted; warnings mean something a person should look at. Nothing here writes or repairs.
"""
from collections import defaultdict
from datetime import date, datetime

from ..models import (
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
from .contracts import DECIDER_ROLES, MEMORY_OUTCOMES, OUTCOMES, START_STATE, TRANSITIONS, SourcedPattern
from .exceptions import active_exceptions
from .policy import decision_problem, exception_problem

# Finding.rule for each kind of record problem.
UNKNOWN_PERSON = "unknown-person"
PROJECT_RECORD = "project-record"
EXCEPTION_RECORD = "exception-record"
EXPIRED_EXCEPTION = "expired-exception"
SUBMISSION_FILES = "submission-files"
SUBMISSION_RECORD = "submission-record"
DECISION_RECORD = "decision-record"
MEMORY_RECORD = "memory-record"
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


def _when(text: str) -> datetime | None:
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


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
        out.append(_error(PROJECT_RECORD, f"{folder}/history.yaml: {project.id} has no history entry; project.yaml "
                                          "cannot be checked against it"))
    elif history[-1].project != project:
        out.append(_error(PROJECT_RECORD, f"{where}: project.yaml differs from the last entry of history.yaml "
                                          f"(version {history[-1].version}); it was edited by hand. Restore it from "
                                          "that entry, then make the change with brandos project change"))
    return out + _check_exceptions(folder, exceptions, company, today, rules, patterns)


def _check_exceptions(folder: str, entries: list[RuleException | ExceptionEnd], company: Company | None, today: date,
                      rules: list[Rule], patterns: list[SourcedPattern]) -> list[Finding]:
    file = f"{folder}/exceptions.yaml"
    out: list[Finding] = []
    first: dict[str, RuleException] = {}
    for n, entry in enumerate(entries, start=1):
        if isinstance(entry, ExceptionEnd):
            out += [f for f in [_unknown(company, entry.ended_by, f"{file} end of {entry.exception}", "ended by")] if f]
            continue
        where = f"{file} {entry.id}"
        out += [f for f in (_unknown(company, entry.owner, where, "owner"),
                            _unknown(company, entry.added_by, where, "added by")) if f]
        if entry.id in first:
            # ADR-015: two clones each added an e<n>; the first entry counts, this one is never used.
            out.append(_error(EXCEPTION_RECORD, f"{file}: entry {n} repeats exception id {entry.id} (a clone merge); "
                                                f"only the first {entry.id} counts. Fix: give this one a new id or "
                                                "remove it by hand, then commit"))
        else:
            first[entry.id] = entry
    ended = {e.exception for e in entries if isinstance(e, ExceptionEnd)}
    for missing in sorted(ended - set(first)):
        out.append(_error(EXCEPTION_RECORD, f"{file}: an end entry names {missing}, which is not in the file "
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


# --- submissions ---------------------------------------------------------------------------------------------------

def check_submission(submission: Submission, revisions: list[Revision], decisions: list[SubmissionDecision],
                     hashes: dict[str, dict[str, str | None]], company: Company | None) -> list[Finding]:
    """Errors: a missing file (hash None), a file whose sha256 differs from its revision record, a submitter or
    decider not in company.yaml, a decision on a revision that does not exist or was not the latest when decided,
    records that break the transition table (read from contracts, not workflow), and every decision re-checked
    (ADR-014, ADR-017): an error for each decision policy.decision_problem refuses (decider unknown, own work in any
    revision, no recorded decider_role, a recorded role that is not a decider role, a withdrawal by someone other
    than the submitter or the lead); a warning when the recorded role was a decider role but the decider's role in
    today's company.yaml is not (// OQ-P2-15 assumption). `hashes` maps revision id to file name to the sha256 of the
    bytes on disk.
    name to the sha256 of the bytes on disk."""
    folder = f"projects/{submission.project}/submissions/{submission.id}"
    out = [f for f in [_unknown(company, submission.submitted_by, f"{folder}/submission.yaml {submission.id}",
                                "submitter")] if f]
    out += _check_revisions(folder, submission, revisions, hashes, company)
    out += _check_decisions(folder, submission, revisions, decisions, company)
    out += _check_transitions(folder, revisions, decisions)
    return out


def _check_revisions(folder: str, submission: Submission, revisions: list[Revision],
                     hashes: dict[str, dict[str, str | None]], company: Company | None) -> list[Finding]:
    out: list[Finding] = []
    if [r.id for r in revisions] != [f"r{k}" for k in range(1, len(revisions) + 1)]:
        out.append(_error(SUBMISSION_RECORD, f"{folder}: {submission.id} has revisions "
                                             f"{', '.join(r.id for r in revisions) or 'none'}; they must run r1, r2, "
                                             "... with no gap"))
    for revision in revisions:
        where = f"{folder}/{revision.id}/revision.yaml {submission.id}/{revision.id}"
        if revision.submission != submission.id:
            out.append(_error(SUBMISSION_RECORD, f"{where}: names submission {revision.submission}"))
        if f := _unknown(company, revision.submitted_by, where, "submitter"):
            out.append(f)
        on_disk = hashes.get(revision.id, {})
        for file in revision.files:
            path = f"{folder}/{revision.id}/{file.name}"
            found = on_disk.get(file.name)
            if found is None:
                out.append(_error(SUBMISSION_FILES, f"{path}: missing; {submission.id}/{revision.id} records it with "
                                                    f"sha256 {file.sha256}. Restore it from git"))
            elif found != file.sha256:
                out.append(_error(SUBMISSION_FILES, f"{path}: changed since it was submitted in "
                                                    f"{submission.id}/{revision.id} (sha256 {found}, recorded "
                                                    f"{file.sha256}). Restore it from git; new work is a new revision"))
    return out


def _check_decisions(folder: str, submission: Submission, revisions: list[Revision],
                     decisions: list[SubmissionDecision], company: Company | None) -> list[Finding]:
    file = f"{folder}/decisions.yaml"
    by_id = {r.id: r for r in revisions}
    roles = _people(company)
    out: list[Finding] = []
    for n, decision in enumerate(decisions, start=1):
        where = f"{file} decision {n} ({decision.outcome} of {submission.id}/{decision.revision} by {decision.decided_by})"
        if decision.submission != submission.id:
            out.append(_error(DECISION_RECORD, f"{where}: names submission {decision.submission}"))
        if decision.revision not in by_id:
            out.append(_error(DECISION_RECORD, f"{where}: revision {decision.revision} does not exist"))
        elif problem := _not_latest(decision, revisions):
            out.append(_error(DECISION_RECORD, f"{where}: {problem}"))
        if (problem := _decision_problem(company, decision, submission, revisions)) is not None:
            out.append(_error(DECISION_RECORD, f"{where}: {problem}"))
        elif (decision.outcome != "withdrawn" and decision.decider_role in DECIDER_ROLES
              and roles.get(decision.decided_by) not in DECIDER_ROLES):
            # // OQ-P2-15 assumption: valid when made; only a warning that the role has changed since.
            out.append(_warning(DECISION_RECORD, f"{where}: decided as {decision.decider_role}; company.yaml now "
                                                 f"gives {decision.decided_by} the role {roles.get(decision.decided_by)}, "
                                                 "which may not decide. The decision stands"))
    return out


def _decision_problem(company: Company | None, decision: SubmissionDecision, submission: Submission,
                      revisions: list[Revision]) -> str | None:
    """policy.decision_problem for one recorded decision. check_submission is given no Project, and
    decision_problem reads the project only for a withdrawal (is the decider the lead?). So a withdrawal is checked
    here for a known decider only; a withdrawal by someone who is neither submitter nor lead is not caught by
    validate (reported to the integrator: the pinned seam has no project argument)."""
    if decision.outcome == "withdrawn":
        if company is None or decision.decided_by not in _people(company):
            return f"{decision.decided_by} is not a person in company.yaml"
        return None
    return decision_problem(company, decision, submission, revisions, None)  # project is read only for withdrawals


def _not_latest(decision: SubmissionDecision, revisions: list[Revision]) -> str | None:
    """Why the decided revision was not the latest when the decision was made (ADR-017), or None."""
    decided_at = _when(decision.date)
    if decided_at is None:
        return f"date '{decision.date}' is not an ISO date and time"
    for revision in revisions:
        made_at = _when(revision.created)
        if made_at is None:
            return f"{revision.id} has a created date '{revision.created}' that is not an ISO date and time"
        if revision.id == decision.revision and made_at > decided_at:
            return f"made at {decision.date}, before {revision.id} existed ({revision.created})"
        if _number(revision.id) > _number(decision.revision) and made_at <= decided_at:
            return (f"{revision.id} was added at {revision.created}, before this decision, so {decision.revision} "
                    "was not the latest revision when it was decided")
    return None


def _number(revision_id: str) -> int:
    return int(revision_id[1:])


def _check_transitions(folder: str, revisions: list[Revision], decisions: list[SubmissionDecision]) -> list[Finding]:
    """Replay r2.. as revise and each decision as its action, in date order, against contracts.TRANSITIONS. A pair
    the table does not hold is an error; the state stays as it was, as the kernel would have refused it."""
    events: list[tuple[datetime, int, str, str]] = []
    for revision in revisions[1:]:
        if (at := _when(revision.created)) is not None:
            events.append((at, 0, "revise", f"{folder}/{revision.id}/revision.yaml {revision.id}"))
    for n, decision in enumerate(decisions, start=1):
        if (at := _when(decision.date)) is not None and decision.outcome in ACTION_OF:
            events.append((at, 1, ACTION_OF[decision.outcome],
                           f"{folder}/decisions.yaml decision {n} ({decision.outcome} of {decision.revision})"))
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
        elif (problem := _disagrees(entry, _final(decisions[key]))) is not None:
            out.append(_error(MEMORY_RECORD, f"{where}: {problem}"))
    for (project, submission), numbers in numbered.items():
        if len(numbers) > 1:
            out.append(_error(MEMORY_RECORD, f"{MEMORY_FILE}: entries {', '.join(map(str, numbers))} are all for "
                                             f"{project}/{submission} (a clone merge); its references are withheld "
                                             "until fixed. Fix: keep the entry that matches the submission's final "
                                             "decision, remove the others by hand and commit"))
    for (project, submission), recorded in decisions.items():
        final = _final(recorded)
        if final is not None and (project, submission) not in numbered:
            out.append(_warning(MEMORY_RECORD, f"{MEMORY_FILE}: {project}/{submission} was {final.outcome} but has no "
                                               "memory entry (an interrupted decision); the next decision on this "
                                               "brand adds it if the decision is valid, see the submission's findings"))
    return out


def _final(decisions: list[SubmissionDecision]) -> SubmissionDecision | None:
    """The first approval or rejection: the decision that made the submission final (later ones break the table)."""
    return next((d for d in decisions if d.outcome in MEMORY_OUTCOMES), None)


def _disagrees(entry: MemoryEntry, final: SubmissionDecision | None) -> str | None:
    if final is None:
        return "the submission has no approval or rejection"
    differs = [f"{name} {mine!r} (the decision says {theirs!r})"
               for name, mine, theirs in (("outcome", entry.outcome, final.outcome),
                                          ("revision", entry.revision, final.revision),
                                          ("decided_by", entry.decided_by, final.decided_by),
                                          ("reason", entry.reason, final.reason))
               if mine != theirs]
    return f"disagrees with the submission's final decision: {'; '.join(differs)}" if differs else None
