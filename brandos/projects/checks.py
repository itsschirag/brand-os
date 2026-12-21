"""`brandos validate` for Phase 2 records (FR-P2-20). Findings, never fixes.

Lane B. Pure: the store reads the records and hashes the files; these functions compare them.
"""
from datetime import date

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
from .contracts import SourcedPattern


def check_project(project: Project, history: list[ProjectChange], exceptions: list[RuleException | ExceptionEnd],
                  company: Company | None, today: date, rules: list[Rule], patterns: list[SourcedPattern]) -> list[Finding]:
    """Errors: a lead, team member, exception owner or adder not in company.yaml; project.yaml differing from the last
    history entry's record; an exception policy.exception_problem refuses (a must_pass rule, a locked or unknown
    pattern: hand-written, or the pattern was locked later); a duplicate exception id or an end without its exception
    (a clone merge), each with a plain fix. Warnings: an expired exception that was never ended."""
    raise NotImplementedError("lane B: checks.check_project")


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
    raise NotImplementedError("lane B: checks.check_submission")


def check_memory(entries: list[MemoryEntry],
                 decisions: dict[tuple[str, str], list[SubmissionDecision]]) -> list[Finding]:
    """Errors: a memory entry with no submission, one that disagrees with the submission's final decision, and a
    (project, submission) with more than one entry (a clone merge, ADR-015: its references are withheld until
    fixed), naming every entry and the fix ("keep the entry that matches the submission's final decision, remove
    the others by hand and commit"). Warnings: a final decision with no memory entry (an interrupted decision,
    ADR-014; check_submission says whether the repair will take it). `decisions` maps (project, submission) to that
    submission's decisions."""
    raise NotImplementedError("lane B: checks.check_memory")
