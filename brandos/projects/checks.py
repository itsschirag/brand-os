"""`brandos validate` for Phase 2 records (FR-P2-20). Findings, never fixes.

Lane B. Pure: the store reads the records and hashes the files; these functions compare them.
"""
from datetime import date

from ..models import (
    Company,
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


def check_project(project: Project, history: list[ProjectChange], exceptions: list[RuleException | ExceptionEnd],
                  company: Company | None, today: date) -> list[Finding]:
    """Errors: a lead, team member or exception owner not in company.yaml; project.yaml differing from the last
    history entry's record. Warnings: an expired exception that was never ended."""
    raise NotImplementedError("lane B: checks.check_project")


def check_submission(submission: Submission, revisions: list[Revision], decisions: list[SubmissionDecision],
                     hashes: dict[str, dict[str, str | None]], company: Company | None) -> list[Finding]:
    """Errors: a missing file (hash None), a file whose sha256 differs from its revision record, a submitter or
    decider not in company.yaml, a decision on a revision that does not exist, records that break the transition
    table. `hashes` maps revision id to file name to the sha256 of the bytes on disk."""
    raise NotImplementedError("lane B: checks.check_submission")


def check_memory(entries: list[MemoryEntry],
                 decisions: dict[tuple[str, str], list[SubmissionDecision]]) -> list[Finding]:
    """Errors: a memory entry with no submission, or one that disagrees with the submission's final decision.
    Warnings: a final decision with no memory entry (an interrupted decision, ADR-014). `decisions` maps
    (project, submission) to that submission's decisions."""
    raise NotImplementedError("lane B: checks.check_memory")
