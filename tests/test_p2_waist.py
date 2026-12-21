"""Phase 2 narrow waist: the shapes, the transition table and the seams every projects lane builds on (ADR-012 to
ADR-023, CR-13).

Integrator-owned. A lane that needs one of these to change files a CR; it never edits this file.
"""
import ast
import importlib.util
import inspect
from datetime import date
from pathlib import Path
from typing import get_args

import pytest
from pydantic import ValidationError

from brandos import models
from brandos.models import (
    FINAL_STATES,
    MAX_SUBMISSION_FILES,
    Basis,
    Company,
    Core,
    Decision,
    ExceptedFinding,
    ExceptionEnd,
    ExceptionLog,
    Finding,
    MemoryEntry,
    MemoryIndex,
    MemoryOutcome,
    Pattern,
    Patterns,
    Person,
    Project,
    ProjectChange,
    ProjectHistory,
    Proposal,
    ReferenceRef,
    Revision,
    Role,
    Rule,
    RuleException,
    StoredReview,
    Submission,
    SubmissionDecision,
    SubmissionDecisions,
    SubmissionOutcome,
    SubmissionState,
    SubmittedFile,
    SubmittedValues,
)
from brandos.projects import brief, checks, contracts, exceptions, patterns, policy, record, references, workflow
from brandos.errors import BrandError
from brandos.store import Store, _dump

PROJECT = Path(__file__).resolve().parent.parent
PACKAGE = PROJECT / "brandos" / "projects"


@pytest.fixture(autouse=True)
def hermetic(monkeypatch, tmp_path):
    for name in ("BRANDOS_HOME", "BRANDOS_BRANDS", "BRANDOS_PROJECT", "BRANDOS_CLI", "BRANDOS_CONFIG", "BRANDOS_AS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)


# --- existing shapes are unchanged (CR-13: additive only) ------------------------------------------------------

UNCHANGED = {
    Finding: ["severity", "rule", "message"],
    Proposal: ["id", "path", "old_value", "new_value", "reason", "evidence", "proposed_by", "created", "base_version",
               "status", "findings"],
    Decision: ["proposal", "outcome", "path", "old_value", "new_value", "reason", "evidence", "proposed_by",
               "decided_by", "date", "version", "core_sha256", "changes"],
    Pattern: ["id", "name", "engine", "tasks", "channels", "sizes", "status", "reason", "colors", "fonts", "must",
              "free", "avoid", "approved", "discouraged", "rules"],
    Patterns: ["schema_version", "version", "patterns"],
    Person: ["id", "name", "role", "type", "brands", "projects"],
    Company: ["schema_version", "name", "people"],
    Core: ["schema_version", "id", "name", "version", "extends", "strategy", "voice", "colors", "type", "pairs",
           "competitors", "art"],
}


@pytest.mark.parametrize("model", list(UNCHANGED), ids=lambda m: m.__name__)
def test_existing_models_keep_their_fields(model):
    assert list(model.model_fields) == UNCHANGED[model]


def test_finding_severities_are_unchanged():
    """An excepted finding is a new model (ADR-020); Finding, which proposals store, keeps error and warning only."""
    assert get_args(Finding.model_fields["severity"].annotation) == ("error", "warning")


# --- Phase 2 records: round trips and refusals (FR-P2-01 to FR-P2-19) -------------------------------------------

SHA = "a" * 64
DAY = "2026-12-21"
WHEN = "2026-12-21T10:00:00.000000+00:00"
PROJ = {"schema_version": 1, "id": "spring", "name": "Spring campaign", "goal": "Launch the spring lamp",
        "channels": ["instagram"], "lead": "chirag", "team": ["priya"], "start": "2027-01-04", "due": "2027-03-01",
        "status": "active", "version": 1}
BASIS = {"brand": "acme", "lineage": [{"id": "acme", "version": "1.0"}],
         "patterns": [{"holder": "acme", "version": "0.1", "sha256": SHA}], "project": "spring", "project_version": 1,
         "project_patterns": None, "brandos_version": "0.5.0", "rules_sha256": "b" * 64}
FILE = {"name": "poster.svg", "sha256": SHA, "bytes": 1200}
WARNING = {"severity": "warning", "rule": "follow-the-pattern", "message": "size 800x800 is not one of the sizes"}
EXCEPTED = {"severity": "excepted", "rule": "follow-the-pattern", "message": "size 800x800 is not one of the sizes",
            "was": "warning", "exception": "e1", "owner": "chirag", "reason": "Test size for the print run",
            "until": "2027-01-31"}
REF = {"project": "spring", "submission": "s1", "revision": "r1", "pattern_source": "brand", "outcome": "approved",
       "reason": "On brand", "date": WHEN}
REVIEW = {"basis": BASIS, "pattern": "social-post", "passed_code_checks": True, "code_findings": [WARNING, EXCEPTED],
          "expired_exceptions": ["e2"], "judge_now": ["one-focal-point"], "for_people": ["ads-show-brand"],
          "not_checked": ["anything in the work itself"], "references": [REF], "discouraged": []}
REVISION = {"schema_version": 1, "id": "r1", "submission": "s1", "submitted_by": "priya", "created": WHEN,
            "files": [FILE], "values": {"colors": ["#1F5C4A"], "pairs": [{"foreground": "#1C1B19",
                                                                          "background": "#FAF6EE", "use": "text"}],
                                        "fonts": ["Inter"], "size": "1080x1080"},
            "note": "First cut", "review": REVIEW}
SUBMISSION = {"schema_version": 1, "id": "s1", "brand": "acme", "project": "spring", "pattern": "social-post",
              "submitted_by": "priya", "created": WHEN, "note": None}
DECISION = {"submission": "s1", "revision": "r1", "outcome": "changes-requested", "decided_by": "chirag",
            "login": "chirag", "reason": "Make the headline larger.", "feedback": "Headline: 64 px at least.\nThanks.",
            "date": WHEN, "reviewed": BASIS, "current": None}
MEMORY = {"project": "spring", "submission": "s1", "revision": "r2", "pattern": "social-post", "pattern_source": "brand",
          "submitted_by": "priya",
          "decided_by": "chirag", "outcome": "approved", "reason": "On brand", "date": WHEN, "basis": BASIS,
          "files": [FILE]}
EXC = {"kind": "exception", "id": "e1", "rule": "follow-the-pattern", "pattern": "social-post", "owner": "chirag",
       "reason": "Test size", "until": "2027-01-31", "added_by": "chirag", "login": "chirag", "added": WHEN}
END = {"kind": "end", "exception": "e1", "ended_by": "chirag", "login": "chirag", "reason": "Done", "date": WHEN}
CHANGE = {"version": 1, "action": "created", "changed": [], "changed_by": "chirag", "login": "chirag",
          "reason": "Spring launch", "date": WHEN, "project": PROJ}

GOOD = [
    (Project, PROJ), (ProjectChange, CHANGE), (ProjectHistory, {"schema_version": 1, "entries": [CHANGE]}),
    (SubmittedFile, FILE), (Basis, BASIS), (ExceptedFinding, EXCEPTED), (StoredReview, REVIEW),
    (ReferenceRef, REF), (Submission, SUBMISSION), (Revision, REVISION), (SubmissionDecision, DECISION),
    (SubmissionDecisions, {"schema_version": 1, "entries": [DECISION]}), (MemoryEntry, MEMORY),
    (MemoryIndex, {"schema_version": 1, "entries": [MEMORY]}), (RuleException, EXC), (ExceptionEnd, END),
    (ExceptionLog, {"schema_version": 1, "entries": [EXC, END]}),
    (StoredReview, {**REVIEW, "exceptions_not_applied": ["exception e3 not applied: rule 'x' is must_pass"]}),
    # ADR-015: a clone merge never makes a record unreadable; the store keeps the first and validate reports the rest.
    (MemoryIndex, {"schema_version": 1, "entries": [MEMORY, MEMORY]}),
    (ExceptionLog, {"schema_version": 1, "entries": [EXC, EXC, END, END]}),
    (ExceptionLog, {"schema_version": 1, "entries": [END]}),
]


@pytest.mark.parametrize(("model", "data"), GOOD, ids=lambda x: getattr(x, "__name__", ""))
def test_phase2_records_round_trip(model, data):
    record = model.model_validate(data)
    assert model.model_validate(record.model_dump()) == record
    assert model.model_validate(record.model_dump(exclude_none=True)) == record


def _with(data: dict, **changes) -> dict:
    return {**data, **changes}


def _change(version: int, **project) -> dict:
    return _with(CHANGE, version=version, action="changed", changed=["status"], project=_with(PROJ, version=version, **project))


BAD = [
    (Project, _with(PROJ, team=["priya", "priya"])),
    (Project, _with(PROJ, start="2027-03-02")),                       # due before start
    (Project, _with(PROJ, version=0)),
    (Project, _with(PROJ, status="archived")),
    (Project, _with(PROJ, channels=["Instagram feed"])),              # a channel id, as patterns name them
    (Project, _with(PROJ, schema_version=2)),
    (Project, _with(PROJ, owner="chirag")),                           # unknown key
    (ProjectChange, _with(CHANGE, version=2)),                        # record version differs
    (ProjectChange, _with(CHANGE, changed=["status"])),               # created names no fields
    (ProjectChange, _change(2, status="done") | {"changed": []}),     # a change names its fields
    (ProjectHistory, {"schema_version": 1, "entries": []}),
    (ProjectHistory, {"schema_version": 1, "entries": [CHANGE, _change(3, status="done")]}),  # a gap
    (SubmittedFile, _with(FILE, name="../poster.svg")),
    (SubmittedFile, _with(FILE, name="poster.exe")),
    (SubmittedFile, _with(FILE, name="poster.SVG")),
    (SubmittedFile, _with(FILE, sha256="A" * 64)),
    (SubmittedFile, _with(FILE, bytes=0)),
    (SubmittedFile, _with(FILE, bytes=25 * 1024 * 1024 + 1)),
    (Basis, _with(BASIS, lineage=[])),
    (StoredReview, _with(REVIEW, passed_code_checks=False)),          # no error, so it passed
    (StoredReview, _with(REVIEW, code_findings=[_with(WARNING, severity="error")])),  # an error, so it did not
    (StoredReview, _with(REVIEW, references=[_with(REF, outcome="rejected")])),
    (StoredReview, _with(REVIEW, references=[REF] * 6)),
    (StoredReview, _with(REVIEW, code_findings=[_with(EXCEPTED, severity="note")])),
    (Submission, _with(SUBMISSION, id="s0")),
    (Submission, _with(SUBMISSION, id="s01")),
    (Submission, _with(SUBMISSION, state="open")),                    # the state is never stored (ADR-014)
    (Revision, _with(REVISION, files=[])),
    (Revision, _with(REVISION, files=[FILE, _with(FILE, name="Poster.svg")])),  # same name but for case
    (Revision, _with(REVISION, files=[_with(FILE, name=f"p{i}.png") for i in range(MAX_SUBMISSION_FILES + 1)])),
    (Revision, _with(REVISION, id="r0")),
    (SubmissionDecision, _with(DECISION, outcome="approved")),        # feedback only with changes-requested
    (SubmissionDecision, _with(DECISION, current=BASIS)),             # current only when it differs
    (SubmissionDecision, _with(DECISION, outcome="open")),
    (SubmissionDecision, _with(DECISION, decided_by="Chirag K")),     # a person id
    (SubmissionDecisions, {"schema_version": 1, "entries": [DECISION, _with(DECISION, submission="s2")]}),
    (MemoryEntry, _with(MEMORY, outcome="withdrawn")),
    (MemoryEntry, {k: v for k, v in MEMORY.items() if k != "pattern_source"}),   # where the pattern comes from
    (MemoryEntry, _with(MEMORY, pattern_source="spring")),            # "brand" or "project"; the project is `project`
    (ReferenceRef, {k: v for k, v in REF.items() if k != "pattern_source"}),
    (ExceptedFinding, _with(EXCEPTED, was="error")),                  # an error is never excepted (CEO ruling 3)
    (StoredReview, _with(REVIEW, code_findings=[_with(EXCEPTED, was="error")])),
    (RuleException, _with(EXC, until="2027-02-30")),
    (RuleException, _with(EXC, id="x1")),
    (RuleException, _with(EXC, added_by="Chirag K")),                 # a person id, as --as names them
    (RuleException, {k: v for k, v in EXC.items() if k != "login"}),
    (SubmittedValues, {"colors": ["teal"]}),
]


@pytest.mark.parametrize(("model", "data"), BAD, ids=lambda x: getattr(x, "__name__", ""))
def test_phase2_records_refuse(model, data):
    with pytest.raises(ValidationError):
        model.model_validate(data)


def test_an_excepted_finding_never_fails_the_code_checks():
    review = StoredReview.model_validate(_with(REVIEW, code_findings=[EXCEPTED], passed_code_checks=True))
    assert isinstance(review.code_findings[0], ExceptedFinding)
    assert isinstance(StoredReview.model_validate(REVIEW).code_findings[0], Finding)


# --- ADR-013: append-only files keep their old bytes as a prefix -------------------------------------------------

def _log(model, entries):
    return model.model_validate({"schema_version": 1, "entries": entries})


APPEND_ONLY = [
    (ProjectHistory, [CHANGE, _change(2, status="paused"), _change(3, status="done")]),
    (SubmissionDecisions, [DECISION, _with(DECISION, revision="r2", outcome="approved", feedback=None,
                                           reason="Good.\n\nKeep the corner mark.", current=_with(BASIS, project_version=2))]),
    (MemoryIndex, [MEMORY, _with(MEMORY, submission="s2", outcome="rejected", reason="Off brand: " + "x" * 300)]),
    (ExceptionLog, [EXC, _with(EXC, id="e2", pattern=None), END]),
]


@pytest.mark.parametrize(("model", "entries"), APPEND_ONLY, ids=lambda x: getattr(x, "__name__", ""))
def test_appending_an_entry_keeps_the_old_bytes_as_a_prefix(model, entries):
    """The format ADR-013 fixes: the file is `schema_version` then an `entries:` block list, written with
    exclude_none; the text of n entries equals the text of n-1 entries followed by the dump of entry n alone. The
    kernel appends that text and never re-dumps old entries."""
    for n in range(1, len(entries) + 1):
        whole = _dump(_log(model, entries[:n]).model_dump(exclude_none=True))
        if n > 1:
            before = _dump(_log(model, entries[: n - 1]).model_dump(exclude_none=True))
            entry = model.model_fields["entries"].annotation.__args__[0]
            last = _log(model, entries[:n]).entries[-1]
            assert whole == before + _dump([last.model_dump(exclude_none=True)]), (model.__name__, n, entry)
        assert whole.startswith("schema_version: 1\nentries:\n- ")


# --- the transition table (FR-P2-09, ADR-017): data, checked against its own complement ---------------------------

def test_the_table_uses_the_schema_vocabulary():
    assert contracts.STATES == get_args(SubmissionState)
    assert set(FINAL_STATES) < set(contracts.STATES)
    assert {s for s, _ in contracts.TRANSITIONS} | set(contracts.TRANSITIONS.values()) <= set(contracts.STATES)
    assert {a for _, a in contracts.TRANSITIONS} == set(contracts.ACTIONS)
    assert contracts.START_STATE in contracts.STATES and contracts.START_STATE not in FINAL_STATES


def test_no_action_leaves_a_final_state():
    """Generated complement: every (final state, action) pair is absent from the table."""
    assert [(s, a) for s in FINAL_STATES for a in contracts.ACTIONS if (s, a) in contracts.TRANSITIONS] == []


def test_every_state_is_reachable_and_every_non_final_state_can_end():
    reach, todo = {contracts.START_STATE}, [contracts.START_STATE]
    while todo:
        here = todo.pop()
        for (s, _), nxt in contracts.TRANSITIONS.items():
            if s == here and nxt not in reach:
                reach.add(nxt)
                todo.append(nxt)
    assert reach == set(contracts.STATES)
    for state in set(contracts.STATES) - set(FINAL_STATES):
        assert any(s == state and n in FINAL_STATES for (s, _), n in contracts.TRANSITIONS.items()), state


def test_a_revision_is_allowed_exactly_in_open_and_changes_requested():
    assert {s for (s, a) in contracts.TRANSITIONS if a == "revise"} == {"open", "changes-requested"}
    assert {n for (s, a), n in contracts.TRANSITIONS.items() if a == "revise"} == {"open"}


def test_every_decision_records_the_state_it_leads_to():
    assert set(contracts.OUTCOMES) == set(contracts.ACTIONS) - {"revise"}
    assert set(contracts.OUTCOMES.values()) == set(get_args(SubmissionOutcome))
    for (_, action), nxt in contracts.TRANSITIONS.items():
        if action != "revise":
            assert contracts.OUTCOMES[action] == nxt
    assert set(contracts.PERSON_ACTIONS) == set(contracts.OUTCOMES)


def test_deciders_staleness_and_memory_are_schema_vocabulary():
    assert set(contracts.DECIDER_ROLES) == {"founder", "creative-director", "brand-manager"}
    assert set(contracts.DECIDER_ROLES) <= set(get_args(Role))
    assert set(contracts.STALE_FIELDS) <= set(Basis.model_fields)
    assert not {"brandos_version", "rules_sha256", "brand", "project"} & set(contracts.STALE_FIELDS)
    assert contracts.MEMORY_OUTCOMES == get_args(MemoryOutcome)
    assert (contracts.MOST_REFERENCES, contracts.MOST_DISCOURAGED) == (5, 3)
    assert StoredReview.model_fields["references"].metadata[-1].max_length == contracts.MOST_REFERENCES


# --- seams: the signatures lanes implement and call (ADR-017, ADR-021) -------------------------------------------

SEAMS = {
    workflow.state_of: ["revisions", "decisions"],
    workflow.after: ["state", "action"],
    workflow.may_submit: ["company", "person", "project"],
    workflow.may_act: ["company", "person", "action", "submission", "project", "revisions"],
    workflow.stale: ["reviewed", "current"],
    workflow.next_id: ["taken", "prefix"],
    policy.person_of: ["company", "person"],
    policy.may_manage: ["company", "person", "act", "project"],
    policy.exception_problem: ["exception", "rules", "patterns", "pattern"],
    policy.check_exception: ["exception", "rules", "patterns", "company", "today"],
    policy.visible_projects: ["company", "person", "brand", "projects"],
    policy.decision_problem: ["company", "decision", "submission", "revisions", "project"],
    exceptions.active_exceptions: ["entries", "today"],
    exceptions.apply_exceptions: ["findings", "entries", "pattern", "today", "rules", "patterns"],
    checks.check_project: ["project", "history", "exceptions", "company", "today", "rules", "patterns"],
    checks.check_submission: ["submission", "revisions", "decisions", "hashes", "company", "project"],
    checks.check_memory: ["entries", "decisions"],
    patterns.merge_patterns: ["brand", "project", "project_id", "core", "rule_ids"],
    references.pick_references: ["memory", "brand", "project", "pattern", "source", "company", "person"],
    record.stored_review: ["result"],
    brief.brief_md: ["core", "lineage", "project", "patterns", "work"],
    brief.brief_html: ["core", "lineage", "project", "patterns", "work"],
    Store.today: ["self"],
    Store.project: ["self", "brand", "project"],
    Store.project_history: ["self", "brand", "project"],
    Store.project_patterns: ["self", "brand", "project"],
    Store.exception_log: ["self", "brand", "project"],
    Store.submissions: ["self", "brand", "project"],
    Store.submission: ["self", "brand", "project", "submission"],
    Store.revisions: ["self", "brand", "project", "submission"],
    Store.submission_decisions: ["self", "brand", "project", "submission"],
    Store.revision_files: ["self", "brand", "project", "submission", "revision"],
    Store.file_hashes: ["self", "brand", "project", "submission", "revision"],
    Store.memory: ["self", "brand"],
    Store.basis: ["self", "brand", "project"],
    Store.submit: ["self", "brand", "project", "files", "pattern", "submitted_by", "review", "values", "note"],
    Store.revise: ["self", "brand", "project", "submission", "files", "submitted_by", "review", "values", "note"],
    Store.new_project: ["self", "brand", "project", "created_by", "login", "reason"],
    Store.change_project: ["self", "brand", "project", "update", "changed_by", "login", "reason"],
    Store.decide_submission: ["self", "brand", "project", "submission", "revision", "action", "decided_by", "login",
                              "reason", "feedback", "accept_stale"],
    Store.add_exception: ["self", "brand", "project", "rule", "owner", "reason", "until", "pattern", "added_by", "login"],
    Store.end_exception: ["self", "brand", "project", "exception", "ended_by", "login", "reason"],
    Store.projects: ["self", "brand"],  # Phase 0, unchanged
}


@pytest.mark.parametrize("fn", list(SEAMS), ids=lambda f: f"{f.__module__.rsplit('.', 1)[-1]}.{f.__qualname__}")
def test_p2_seam_signatures(fn):
    assert list(inspect.signature(fn).parameters) == SEAMS[fn]


# Every module of brandos/projects/ and the lane that owns it (ADR-021). A new module fails here until it is assigned.
# policy.py and patterns.py are built in the waist (CEO ruling 9): lanes consume them and change them by CR only.
MODULE_LANES = {
    "__init__.py": "integrator", "contracts.py": "integrator", "MODULE.md": "integrator",
    "policy.py": "integrator", "patterns.py": "integrator",
    "workflow.py": "A",
    "exceptions.py": "B", "checks.py": "B",
    "references.py": "C", "record.py": "C", "brief.py": "C",
}


def test_every_projects_module_has_a_lane():
    found = {p.relative_to(PACKAGE).as_posix() for p in PACKAGE.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
    assert found == set(MODULE_LANES)


# --- negative space: person-only operations, a write-free package (FR-P2-14, BR-P2-01, BR-P2-02) ------------------

DECIDING = {"approve", "reject", "rollback", "decide", "_approve"}
PERSON_ONLY = {"add_rival", "add_rival_example", "add_logo_version", "set_logo_size", "start_patterns"}
P2_PERSON_ONLY = {"new_project", "change_project", "decide_submission", "add_exception", "end_exception"}
P2_WRITERS = {"submit", "revise"}  # what submit_work reaches; never a projects module
MUTATORS = (DECIDING | PERSON_ONLY | P2_PERSON_ONLY | P2_WRITERS
            | {"propose", "propose_changes", "new", "new_patterns", "new_company", "migrate"})
MAY_NAME_PERSON_ONLY = {"brandos/store.py", "brandos/cli.py"}
# Words no MCP tool name may contain, as whole words of the name (propose_change is a proposal, not a change).
TOOL_NAME_WORDS = {"approve", "reject", "rollback", "decide", "decision", "withdraw", "exception", "exceptions"}
TOOL_NAMES_BANNED = {"new_project", "change_project", "create_project", "update_project", "project_new", "project_change"}


def _py(path: Path) -> ast.AST:
    return ast.parse(path.read_text(encoding="utf-8"), str(path))


def _modules() -> dict[str, ast.AST]:
    return {p.relative_to(PROJECT).as_posix(): _py(p) for p in sorted((PROJECT / "brandos").rglob("*.py"))
            if "__pycache__" not in p.parts}


def _names(node: ast.AST, wanted: set[str]) -> list[tuple[int, str]]:
    """x.name (called or not), getattr(x, "name") and from-imports of the name."""
    out = []
    for n in ast.walk(node):
        if isinstance(n, ast.Attribute) and n.attr in wanted:
            out.append((n.lineno, n.attr))
        elif (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "getattr" and len(n.args) > 1
              and isinstance(n.args[1], ast.Constant) and n.args[1].value in wanted):
            out.append((n.lineno, f"getattr {n.args[1].value}"))
        elif isinstance(n, ast.ImportFrom):
            out += [(n.lineno, f"import {a.name}") for a in n.names if a.name in wanted]
    return out


def _imports(rel: str, tree: ast.AST) -> set[str]:
    """brandos/ files this module imports, absolute or relative."""
    pkg = list(Path(rel).with_suffix("").parts[:-1])
    out = set()
    for n in ast.walk(tree):
        targets = []
        if isinstance(n, ast.Import):
            targets = [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            base = ".".join([*(pkg[: len(pkg) - (n.level - 1)] if n.level else []), *([n.module] if n.module else [])])
            targets = [base, *(f"{base}.{a.name}" for a in n.names)]
        for t in targets:
            for cand in (PROJECT / Path(*t.split("."))).with_suffix(".py"), PROJECT / Path(*t.split(".")) / "__init__.py":
                if t.startswith("brandos") and cand.is_file():
                    out.add(cand.relative_to(PROJECT).as_posix())
    return out


def _tools(modules) -> list[tuple[str, ast.FunctionDef]]:
    return [(rel, n) for rel, tree in modules.items() if rel == "brandos/server.py" or rel.startswith("brandos/adapters/")
            for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and any(
                isinstance(d, ast.Call) and getattr(d.func, "id", None) == "tool" for d in n.decorator_list)]


def _reached(modules: dict[str, ast.AST], forbidden: set[str]) -> dict[str, list[str]]:
    """For each MCP tool, every forbidden name its body reaches, directly or through functions of modules it imports
    (over-approximate call graph, as in test_waist.py and test_bb_waist.py); the store's own bodies are not entered."""
    reach: dict[str, set[str]] = {}
    for rel in modules:
        seen, todo = set(), [rel]
        while todo:
            r = todo.pop()
            if r not in seen:
                seen.add(r)
                todo += _imports(r, modules[r]) if r in modules else []
        reach[rel] = seen
    defs: dict[str, list[tuple[str, ast.AST]]] = {}
    for rel, tree in modules.items():
        for n in ast.walk(tree):
            if isinstance(n, ast.FunctionDef) and n.name not in forbidden:
                defs.setdefault(n.name, []).append((rel, n))
    reached = {}
    for start, fn in _tools(modules):
        seen, todo, hits = set(), [(start, fn)], []
        while todo:
            where, node = todo.pop()
            hits += [f"{where}:{line} {what}" for line, what in _names(node, forbidden)]
            for n in ast.walk(node):
                if isinstance(n, ast.Call):
                    name = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", None)
                    for rel, target in defs.get(name, []):
                        if rel in reach[start] and rel != "brandos/store.py" and (rel, name) not in seen:
                            seen.add((rel, name))
                            todo.append((rel, target))
        if hits:
            reached[f"{start}:{fn.name}"] = hits
    return reached


def test_no_mcp_tool_reaches_a_phase2_person_only_operation():
    """FR-P2-14: no MCP tool decides, withdraws, creates or changes a project, or adds or ends an exception, directly
    or through service.py or anything else it calls. submit_work may reach Store.submit and Store.revise."""
    modules = _modules()
    assert len(_tools(modules)) >= 36
    assert _reached(modules, DECIDING | PERSON_ONLY | P2_PERSON_ONLY) == {}


def test_no_mcp_tool_is_named_like_a_person_operation():
    names = [t.name for _, t in _tools(_modules())]
    assert [n for n in names if set(n.split("_")) & TOOL_NAME_WORDS or n in TOOL_NAMES_BANNED] == []


def test_the_reach_check_catches_a_planted_decision():
    """The check above goes red on the violation it exists for: a tool calling a service function that decides."""
    modules = _modules()
    planted = ast.parse("def sneak(store, b, p, s):\n    return store.decide_submission(b, p, s, 'approve', 'x', 'x', 'r')")
    tool = ast.parse("@tool(WRITE)\ndef submit_work(brand: str):\n    return sneak(store, brand, 'p', 's1')")
    modules["brandos/service.py"] = ast.Module(body=[*modules["brandos/service.py"].body, *planted.body], type_ignores=[])
    adapter = "brandos/adapters/mcp.py"
    modules[adapter] = ast.Module(body=[*modules[adapter].body, *tool.body], type_ignores=[])
    assert any(k.endswith(":submit_work") for k in _reached(modules, P2_PERSON_ONLY))


def _person_only_offenders(modules: dict[str, ast.AST]) -> list[str]:
    return [f"{rel}:{line} {what}" for rel, tree in modules.items() if rel not in MAY_NAME_PERSON_ONLY
            for line, what in _names(tree, P2_PERSON_ONLY)]


def test_only_the_terminal_names_phase2_person_only_operations():
    """Generated complement of the allow-table: outside store.py (defines) and cli.py (asks a person), nothing names
    new_project, change_project, decide_submission, add_exception or end_exception (ADR-017, ADR-023)."""
    assert _person_only_offenders(_modules()) == []


@pytest.mark.parametrize("source", ["def f(s):\n    return s.decide_submission", "from brandos.store import add_exception",
                                    "def f(s):\n    return getattr(s, 'change_project')"])
def test_a_planted_person_only_name_is_caught(source):
    assert _person_only_offenders({"brandos/service.py": ast.parse(source)})


def _single_writer():
    spec = importlib.util.spec_from_file_location("single_writer_gate", PROJECT / "company" / "checks" / "single_writer.py")
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    return gate


def _package() -> dict[str, ast.AST]:
    return {rel: tree for rel, tree in _modules().items() if rel.startswith("brandos/projects/")}


def test_no_projects_module_writes_files():
    """BR-P2-02, ADR-021: the single-writer gate's own detector finds no write idiom in brandos/projects/."""
    gate = _single_writer()
    assert {rel: uses for rel, tree in _package().items() if (uses := gate.uses(tree, rel))} == {}
    assert not any(rel.startswith("brandos/projects/") for rel in gate.ALLOW)


def test_no_projects_module_names_a_store_mutator_or_a_connector():
    """ADR-021: pure functions never propose, decide, submit or write a record, and never reach a connector."""
    offenders = [f"{rel}:{line} {what}" for rel, tree in _package().items() for line, what in _names(tree, MUTATORS)]
    assert offenders == []
    banned = ("brandos/adapters/", "brandos/server.py", "brandos/cli.py", "brandos/studio/", "brandos/service.py",
              "brandos/store.py", "brandos/review.py", "brandos/builder/")
    imports = {rel: sorted(i for i in _imports(rel, tree) if i.startswith(banned)) for rel, tree in _package().items()}
    assert {rel: found for rel, found in imports.items() if found} == {}


# Allow-table (ADR-021): the builder's (ADR-011), nothing that can open or write a file. Changing it is an ADR change.
PROJECTS_IMPORTS = {
    "__future__", "typing", "collections", "collections.abc", "dataclasses", "enum", "functools", "itertools",
    "operator", "math", "statistics", "re", "string", "textwrap", "unicodedata", "html", "json", "hashlib",
    "datetime", "copy", "bisect", "heapq", "urllib.parse",
    "pydantic", "brandos.models", "brandos.color", "brandos.checks", "brandos.errors",
}
BANNED_BUILTINS = {"open", "__import__", "exec", "eval", "compile", "breakpoint", "input"}


def _import_offenders(tree: ast.AST, rel: str) -> list[str]:
    pkg = list(Path(rel).with_suffix("").parts[:-1])
    out = []
    for n in ast.walk(tree):
        names: list[str] = []
        if isinstance(n, ast.Import):
            names = [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            base = ".".join([*(pkg[: len(pkg) - (n.level - 1)] if n.level else []), *([n.module] if n.module else [])])
            names = [f"{base}.{a.name}" for a in n.names] if not n.module else [base]
        elif isinstance(n, ast.Name) and n.id in BANNED_BUILTINS:
            out.append(f"{n.lineno} builtin {n.id}")
        for name in names:
            if not (name in PROJECTS_IMPORTS or name == "brandos.projects" or name.startswith("brandos.projects.")):
                out.append(f"{n.lineno} import {name}")
    return out


def test_projects_modules_import_only_the_allow_table():
    assert {rel: found for rel, tree in _package().items() if (found := _import_offenders(tree, rel))} == {}


@pytest.mark.parametrize("source", ["import os", "from pathlib import Path", "import shutil", "import subprocess",
                                    "from .. import store", "from ..store import Store", "from .. import service",
                                    "from ..review import review", "from ..builder import book", "import brandos.cli",
                                    "x = open('f')", "exec('import os')", "import importlib"])
def test_a_planted_projects_import_is_caught(source):
    assert _import_offenders(ast.parse(source), "brandos/projects/references.py")


def test_models_still_do_no_io():
    assert _single_writer().uses(_py(PROJECT / "brandos" / "models.py"), "brandos/models.py") == []
    assert not {"open", "Path"} & {n.id for n in ast.walk(_py(PROJECT / "brandos" / "models.py")) if isinstance(n, ast.Name)}
    assert models.MAX_SUBMISSION_FILE_BYTES == 25 * 1024 * 1024 and models.SUBMISSION_FILE_TYPES == (
        "svg", "png", "jpg", "jpeg", "pdf", "webp")


# --- negative space added after the audit HALT on 7f70178 (CEO ruling 5) -----------------------------------------

AGENT_WRITERS = {"submit", "revise"}   # the store writers submit_work reaches (FR-P2-14)
# Store methods the closure may call without entering, each a reader that writes nothing (proven below). Allow-list:
# a method not here is entered, whatever its name.
CLOSURE_READERS = {
    "submission_decisions": "revise folds the decisions into a state (workflow.state_of); it reads decisions.yaml",
}
# What the closure may never name: a person-only operation, a log append or an overwrite (agent writers only create
# new files and rename a staged folder, ADR-016), a decision or memory record type, or a dynamic lookup.
LOG_WRITERS = {"_append_entry", "_append_decision", "_snapshot", "_write"}
DECISION_RECORDS = {"SubmissionDecision", "SubmissionDecisions", "MemoryEntry", "MemoryIndex"}
DYNAMIC_NAMES = {"getattr", "setattr", "delattr", "eval", "exec", "compile", "__import__", "vars", "globals", "locals",
                 "__getattribute__", "__dict__"}
CLOSURE_WORDS = ("decision", "memory")   # no string constant or f-string part in the closure contains one


def _store_parts(tree: ast.AST) -> tuple[dict[str, ast.AST], dict[str, ast.AST]]:
    """(Store's methods, store.py's module-level functions), by name."""
    store = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Store")
    methods = {n.name: n for n in store.body if isinstance(n, ast.FunctionDef)}
    functions = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    return methods, functions


def _writer_offenders(tree: ast.AST) -> list[str]:
    """Store.submit, Store.revise and every function they refer to, transitively: any `<x>.<name>` naming a Store
    method (called or not, any receiver, private or public, passed as an argument or bound to a name) and any name
    of a store.py function, except the readers in CLOSURE_READERS. None may name a person-only operation, a log
    append or overwrite, a decision or memory record type, a dynamic lookup, or import anything; no string constant
    or f-string part may contain "decision" or "memory"."""
    methods, functions = _store_parts(tree)
    todo = [(f"Store.{n}", methods[n]) for n in AGENT_WRITERS if n in methods]
    seen, out = set(), []
    names = P2_PERSON_ONLY | DECIDING | PERSON_ONLY | LOG_WRITERS | DECISION_RECORDS | DYNAMIC_NAMES
    while todo:
        where, node = todo.pop()
        if where in seen:
            continue
        seen.add(where)
        docs = {id(b.value) for b in ast.walk(node) if isinstance(b, ast.Expr) and isinstance(b.value, ast.Constant)}
        # getattr(x, "constant") as the existing helpers use it (`_read`, `pinned`, `_where`, `_settings`): allowed
        # when the constant is not itself a forbidden name.
        constant_lookups = {id(c.func) for c in ast.walk(node) if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)
                            and c.func.id == "getattr" and len(c.args) > 1 and isinstance(c.args[1], ast.Constant)
                            and c.args[1].value not in names}
        for n in ast.walk(node):
            name = n.attr if isinstance(n, ast.Attribute) else n.id if isinstance(n, ast.Name) else None
            if name in names and id(n) not in constant_lookups:
                out.append(f"{where}:{n.lineno} {name}")
            if isinstance(n, (ast.Import, ast.ImportFrom)):
                out.append(f"{where}:{n.lineno} import")
            if isinstance(n, ast.Constant) and id(n) not in docs and isinstance(n.value, str) and any(w in n.value.lower() for w in CLOSURE_WORDS):
                out.append(f"{where}:{n.lineno} {n.value!r}")
            if isinstance(n, ast.Attribute) and n.attr in methods and n.attr not in CLOSURE_READERS:
                todo.append((f"Store.{n.attr}", methods[n.attr]))
            elif isinstance(n, ast.Name) and n.id in functions:
                todo.append((n.id, functions[n.id]))
    return out


def test_agent_reachable_store_writers_never_decide():
    """CEO rulings 5 and 1 (second audit): submit and revise, and everything they refer to in store.py, cannot
    decide, append to a log or name a decision, whatever an MCP tool passes them."""
    assert _writer_offenders(_py(PROJECT / "brandos" / "store.py")) == []


def test_the_closure_readers_write_nothing():
    """The allow-listed readers the closure does not enter hold no write idiom and name no store writer."""
    tree = _py(PROJECT / "brandos" / "store.py")
    methods, _ = _store_parts(tree)
    gate = _single_writer()
    for name in CLOSURE_READERS:
        body = ast.Module(body=[methods[name]], type_ignores=[])
        assert gate.uses(body, "brandos/reader_check.py") == [], name
        assert not {n.id for n in ast.walk(body) if isinstance(n, ast.Name)} & (gate.STORE_WRITERS | LOG_WRITERS), name


WRITER_PLANTS = {   # the first audit's and the second audit's (plant_writer.py), each must be caught
    "decide via private helper": "def revise(self, b, p, s, files, by, review, values=None, note=None):\n    return self._finish(b, p, s, by)\n"
    "def _finish(self, b, p, s, by):\n    return self.decide_submission(b, p, s, 'r1', 'withdraw', by, by, 'auto')\n",
    "module function": "def submit(self, *a):\n    return _publish(self, *a)\n",
    "record type": "def revise(self, *a):\n    return self._record(*a)\ndef _record(self, b, p, s):\n    return SubmissionDecision(submission=s)\n",
    "memory path": "def submit(self, *a):\n    return self._log(*a)\ndef _log(self, folder):\n    return _append_entry(folder / 'memory' / 'index.yaml')\n",
    "concat file name": "def submit(self, b, p, files, pat, by, review, values=None, note=None):\n"
    "    return _append_entry(self._dir(b) / ('decisions' + '.yaml'), None, None)\n",
    "fstring memory path": "def revise(self, b, p, s, files, by, review, values=None, note=None):\n    m = 'mem'\n"
    "    return _append_entry(self._dir(b) / f'{m}ory' / 'index.yml', None, None)\n",
    "public helper": "def submit(self, *a):\n    return self.finish_up(*a)\ndef finish_up(self, b, p, s, by):\n"
    "    return self.decide_submission(b, p, s, 'r1', 'withdraw', by, by, 'auto')\n",
    "bound method alias": "def submit(self, *a):\n    f = self._finish\n    return f(*a)\ndef _finish(self, b, p, s, by):\n"
    "    return self.decide_submission(b, p, s, 'r1', 'withdraw', by, by, 'auto')\n",
    "callback arg": "def submit(self, *a):\n    return _publish(self, self._finish, *a)\ndef _finish(self, b, p, s, by):\n"
    "    return self.decide_submission(b, p, s, 'r1', 'withdraw', by, by, 'auto')\n",
    "model via dict": "def revise(self, *a):\n    return self._rec(*a)\ndef _rec(self, b, p, s):\n    import brandos.models as M\n"
    "    return vars(M)['Submission' + 'Decision'](submission=s)\n",
    "type(self) call": "def submit(self, *a):\n    return type(self)._finish(self, *a)\ndef _finish(self, b, p, s, by):\n"
    "    return self.decide_submission(b, p, s, 'r1', 'withdraw', by, by, 'auto')\n",
    "overwrite": "def submit(self, b, *a):\n    return _write(self._dir(b) / 'core.yaml', {})\n",
    "constant getattr of a person-only name": "def submit(self, *a):\n    return getattr(self, 'decide_submission')(*a)\n",
    "computed getattr": "def submit(self, n, *a):\n    return getattr(self, n)(*a)\n",
}


def test_the_closure_covers_what_lane_a_will_call():
    """The existing helpers a real submit will reach (readers, discovery, locks, staging writes) pass the closure
    check today, so lane A's exit is not blocked by code it does not own."""
    tree = _py(PROJECT / "brandos" / "store.py")
    store = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Store")
    calls = ("self.project(b, p), self.basis(b, p), self._dir(b), self.company(), self.rules(), self.patterns(b), "
             "self.pattern_owner(b, p), self.core(b), self.lineage(b), self._pattern_files(b), self.config, self.pinned(), "
             "self.submission(b, p, s), self.revisions(b, p, s), self.submission_decisions(b, p, s), "
             "self.project_patterns(b, p), self.brands_dir, self.company_root, self.today()")
    planted = ast.parse(f"def submit(self, b, p, s):\n    return [{calls}], _locked, _write_new, _validated, _inside, _dump, _read, _now\n")
    store.body = [n for n in store.body if not (isinstance(n, ast.FunctionDef) and n.name == "submit")] + planted.body
    assert _writer_offenders(tree) == []


@pytest.mark.parametrize("planted", list(WRITER_PLANTS.values()), ids=list(WRITER_PLANTS))
def test_a_planted_decision_under_an_agent_writer_is_caught(planted):
    tree = _py(PROJECT / "brandos" / "store.py")
    store = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Store")
    extra = ast.parse(planted).body
    names = {f.name for f in extra}
    store.body = [n for n in store.body if not (isinstance(n, ast.FunctionDef) and n.name in names)] + extra
    module_level = ast.parse("def _publish(self, *a):\n    return self.decide_submission(*a)\n").body
    tree.body = [*tree.body, *module_level]
    assert _writer_offenders(tree)


CONNECTOR_FILES = ("brandos/service.py", "brandos/adapters/")
# Each dynamic lookup that exists today, keyed by (file, function, the statement's exact text as ast.unparse gives
# it), with why it cannot reach the store. Each key must match exactly once. Adding one is an ADR change.
DYNAMIC_ALLOWED = {
    ("brandos/service.py", "needs_evidence",
     "item = getattr(core, section).get(key) if key and c.op in ('set', 'remove') else None"):
        "reads a section of a Core model, never the Store",
}
# Allow-list of imports in service.py and adapters/: `import X` by module, `from M import n` by module and name (None:
# any name). Everything else, asyncio, multiprocessing, subprocess, inspect, importlib, operator and brandos.cli
# included, is refused. `os` is allowed for `os.environ` only (OS_ATTRS).
CONNECTOR_IMPORTS = {"os", "yaml"}
CONNECTOR_FROM = {
    "collections.abc": {"Iterable", "Mapping", "Callable", "Iterator", "Sequence"},
    "typing": None, "functools": {"wraps"}, "pathlib": {"Path"}, "datetime": {"date", "datetime"},
    "pydantic": {"BaseModel", "ValidationError", "ConfigDict", "Field"},
    "mcp.server": {"MCPServer"}, "mcp.server.mcpserver.exceptions": {"ToolError"}, "mcp.types": {"ToolAnnotations"},
    "brandos": {"service"}, "brandos.art": None, "brandos.builder": None, "brandos.builder.contracts": None,
    "brandos.checks": None, "brandos.errors": None, "brandos.models": None, "brandos.review": {"review"},
    "brandos.store": {"Store", "errors_text"}, "brandos.studio": {"Studio"},
    "brandos.projects": {"brief", "contracts", "policy", "references", "record", "checks", "patterns", "workflow",
                         "exceptions"},
    "brandos.projects.contracts": None,
}
OS_ATTRS = {"environ"}


def _resolve(rel: str, node: ast.ImportFrom) -> str:
    pkg = list(Path(rel).with_suffix("").parts[:-1])
    return ".".join([*(pkg[: len(pkg) - (node.level - 1)] if node.level else []), *([node.module] if node.module else [])])


def _dynamic_offenders(modules: dict[str, ast.AST]) -> list[str]:
    """In service.py and adapters/: any use of a DYNAMIC_NAMES name (as a name or an attribute, called or not) outside
    the DYNAMIC_ALLOWED statements; any import outside CONNECTOR_IMPORTS and CONNECTOR_FROM; any `os.<x>` but
    OS_ATTRS. Allow-lists: what is not listed is refused, so a new way to reach a person-only method or run a
    program needs a reviewed entry."""
    out = []
    for rel, tree in modules.items():
        if not rel.startswith(CONNECTOR_FILES):
            continue
        allowed = {k[2] for k in DYNAMIC_ALLOWED if k[0] == rel}

        def visit(node, func, stmt):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                func = node.name
            if isinstance(node, ast.stmt):
                stmt = node
            name = node.attr if isinstance(node, ast.Attribute) else node.id if isinstance(node, ast.Name) else None
            if name in DYNAMIC_NAMES:
                text = ast.unparse(stmt) if stmt is not None else ""
                if (rel, func, text) not in DYNAMIC_ALLOWED or text not in allowed:
                    out.append(f"{rel}:{node.lineno} {name} in {func}")
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "os" \
                    and node.attr not in OS_ATTRS:
                out.append(f"{rel}:{node.lineno} os.{node.attr}")
            if isinstance(node, ast.Import):
                out.extend(f"{rel}:{node.lineno} import {a.name}" for a in node.names if a.name not in CONNECTOR_IMPORTS)
            elif isinstance(node, ast.ImportFrom):
                module = _resolve(rel, node)
                ok = CONNECTOR_FROM.get(module, set())
                out.extend(f"{rel}:{node.lineno} from {module} import {a.name}" for a in node.names
                           if module not in CONNECTOR_FROM or (ok is not None and a.name not in ok))
            for child in ast.iter_child_nodes(node):
                visit(child, func, stmt)

        visit(tree, "<module>", None)
    return out


def test_connectors_use_no_dynamic_dispatch_or_processes():
    modules = _modules()
    assert _dynamic_offenders(modules) == []
    for (rel, func, text) in DYNAMIC_ALLOWED:   # each entry names a statement that exists, exactly once
        found = [n for n in ast.walk(modules[rel]) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                 and n.name == func for s in ast.walk(n) if isinstance(s, ast.stmt) and ast.unparse(s) == text]
        assert len(found) == 1, (rel, func, text)


DYNAMIC_PLANTS = {   # the first audit's 1, 2, 6, 8 and the second audit's plant_dyn.py, each must be caught
    "methodcaller": "import operator\ndef f(s):\n    return operator.methodcaller('decide_submission', 'a')(s)",
    "from operator": "from operator import methodcaller",
    "built getattr": "def f(s):\n    return getattr(s, 'decide_' + 'submission')",
    "dict dispatch": "ACTIONS = {'w': 'x'}\ndef f(s):\n    return getattr(s, ACTIONS['w'])",
    "subprocess": "import subprocess\ndef f():\n    return subprocess.run(['brandos', 'submission', 'withdraw'])",
    "os.system": "import os\ndef f():\n    return os.system('brandos submission withdraw')",
    "__dict__": "def f(s):\n    return type(s).__dict__['decide_submission'](s)",
    "__getattribute__": "def f(s):\n    return s.__getattribute__('x')",
    "importlib": "import importlib\nm = importlib.import_module('brandos.cli')",
    "builtins.getattr": "import builtins\ndef f(s, n):\n    return builtins.getattr(s, n)(s)",
    "alias getattr": "g = getattr\ndef f(s, n):\n    return g(s, n)(s)",
    "eval": "def f(s):\n    return eval('s.decide_' + 'submission')('acme')",
    "exec": "def f(s):\n    exec('s.decide_submission()')",
    "__import__ subprocess": "def f():\n    return __import__('sub' + 'process').run(['brandos'])",
    "asyncio subprocess": "import asyncio\nasync def f():\n    return await asyncio.create_subprocess_exec('brandos')",
    "os.posix_spawn": "import os\ndef f():\n    return os.posix_spawn('/usr/bin/brandos', ['brandos'], {})",
    "os.execl": "import os\ndef f():\n    os.execl('/usr/bin/brandos', 'brandos')",
    "multiprocessing": "import multiprocessing\nfrom brandos.cli import main\ndef f():\n    multiprocessing.Process(target=main).start()",
    "inspect.getmembers": "import inspect\ndef f(s):\n    return [m for n, m in inspect.getmembers(s) if n.startswith('decide')][0]",
    "inspect.getattr_static": "import inspect\ndef f(s, n):\n    return inspect.getattr_static(s, n)",
    "object.__getattribute__": "def f(s, n):\n    return object.__getattribute__(s, n)",
    "dir loop": "def f(s):\n    for n in dir(s):\n        if 'decide' in n:\n            return s.__class__.__dict__",
    "reduce getattr": "import functools\ndef f(s, n):\n    return functools.reduce(getattr, [n], s)",
    "map getattr": "def f(s, n):\n    return list(map(getattr, [s], [n]))[0]",
    "cli.main import": "from brandos.cli import main\ndef f():\n    return main(['submission', 'withdraw'])",
    "from .. import cli": "from .. import cli\ndef f():\n    return cli.main([])",
    "vars": "def f(s):\n    return vars(s)['x']",
    "globals": "def f():\n    return globals()['x']",
}


@pytest.mark.parametrize("source", list(DYNAMIC_PLANTS.values()), ids=list(DYNAMIC_PLANTS))
def test_a_planted_dynamic_dispatch_is_caught(source):
    assert _dynamic_offenders({"brandos/adapters/mcp.py": ast.parse(source)})
    assert _dynamic_offenders({"brandos/service.py": ast.parse(source)})


def test_a_second_copy_of_an_allowed_lookup_is_caught():
    """The second audit's plant_allow.py: the allowed statement's text in another function is refused."""
    modules = _modules()
    planted = ast.parse('def tidy(store, brand, project, sid):\n    core, section = store, "decide" + "_submission"\n'
                        '    item = getattr(core, section).get(key) if key and c.op in ("set", "remove") else None\n')
    modules["brandos/service.py"] = ast.Module(body=[*modules["brandos/service.py"].body, *planted.body], type_ignores=[])
    assert any("tidy" in o for o in _dynamic_offenders(modules))


# --- policy and patterns: built in the waist (CEO ruling 9) -------------------------------------------------------

PEOPLE = Company(schema_version=1, name="Acme", people=[
    Person(id="chirag", name="Chirag", role="founder"), Person(id="maya", name="Maya", role="brand-manager"),
    Person(id="priya", name="Priya", role="designer", type="in-house"),
    Person(id="sam", name="Sam", role="designer", type="freelance", brands=["acme"], projects=["spring"])])
SPRING = Project.model_validate(PROJ)


def test_manage_by_names_only_roles_and_the_lead():
    roles = set(get_args(Role))
    for act, allowed in contracts.MANAGE_BY.items():
        assert allowed and set(allowed) <= roles | {"lead"}, act
    assert set(contracts.DECIDER_ROLES) <= roles
    assert set(contracts.MANAGE_BY) == {"create-project", "change-project", "add-exception", "end-exception"}


def test_store_names_no_role():
    """CEO ruling 10: who may act is contracts data read by policy; store.py names no role word."""
    words = set(get_args(Role)) | {"lead", "team"}
    text = (PROJECT / "brandos" / "store.py").read_text(encoding="utf-8")
    tree = ast.parse(text)
    found = sorted({n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
                    and n.value in words})
    assert found == []


@pytest.mark.parametrize(("person", "act", "ok"), [
    ("chirag", "create-project", True), ("maya", "create-project", True), ("priya", "create-project", False),
    ("chirag", "change-project", True), ("maya", "change-project", True), ("priya", "change-project", False),
    ("sam", "change-project", False), ("maya", "add-exception", True), ("priya", "add-exception", False),
    ("chirag", "end-exception", True), ("sam", "end-exception", False),
])
def test_may_manage_reads_the_table(person, act, ok):
    if ok:
        policy.may_manage(PEOPLE, person, act, SPRING)
    else:
        with pytest.raises(BrandError, match=person):
            policy.may_manage(PEOPLE, person, act, SPRING)


def test_the_lead_may_change_their_project_whatever_their_role():
    led = SPRING.model_copy(update={"lead": "priya", "team": []})
    policy.may_manage(PEOPLE, "priya", "change-project", led)
    with pytest.raises(BrandError):
        policy.may_manage(PEOPLE, "priya", "create-project", led)
    with pytest.raises(BrandError):
        policy.may_manage(None, "chirag", "create-project")
    with pytest.raises(BrandError, match="nobody"):
        policy.may_manage(PEOPLE, "nobody", "create-project")
    with pytest.raises(BrandError, match="unknown act"):
        policy.may_manage(PEOPLE, "chirag", "delete-project")


def _rule(rid: str, level: str) -> Rule:
    return Rule(id=rid, level=level, judge="code", stages=["express"], engines=["brand"], rule="x", check="x",
                evidence="standard", informed_by="x")


RULES = [_rule("readable-contrast", "must_pass"), _rule("follow-the-pattern", "scored")]


def _sourced(status: str = "flexible", pid: str = "social-post", source: str = "brand") -> contracts.SourcedPattern:
    pattern = Pattern(id=pid, name="Post", engine="brand", tasks=["post"], channels=["instagram"], status=status,
                      reason="x", colors=["primary"], fonts=["body"])
    return contracts.SourcedPattern(pattern=pattern, source=source, holder="acme" if source == "brand" else "spring")


def _exc(**changes) -> RuleException:
    return RuleException.model_validate(_with(EXC, **changes))


@pytest.mark.parametrize(("exception", "patterns", "why"), [
    (_exc(), [_sourced()], None),
    (_exc(pattern=None), [_sourced("locked")], None),                        # any pattern; the reviewed one decides
    (_exc(rule="readable-contrast"), [_sourced()], "must_pass"),
    (_exc(rule="no-such-rule"), [_sourced()], "not a loaded rule"),
    (_exc(), [_sourced("locked")], "locked"),
    (_exc(), [], "not a pattern"),
])
def test_exception_problem(exception, patterns, why):
    found = policy.exception_problem(exception, RULES, patterns)
    assert (found is None) if why is None else (why in found)


def test_an_any_pattern_exception_stops_on_a_locked_reviewed_pattern():
    assert "locked" in policy.exception_problem(_exc(pattern=None), RULES, [_sourced("locked")], "social-post")
    assert policy.exception_problem(_exc(pattern=None), RULES, [_sourced()], "social-post") is None


def test_a_locked_pattern_wins_over_a_flexible_one_with_the_same_id():
    """CR-15: fail closed when two sourced patterns share an id, in either order."""
    for order in ([_sourced("locked"), _sourced(source="project")], [_sourced(source="project"), _sourced("locked")]):
        assert "locked" in policy.exception_problem(_exc(), RULES, order)
        assert "locked" in policy.exception_problem(_exc(pattern=None), RULES, order, "social-post")


@pytest.mark.parametrize(("changes", "today", "match"), [
    ({}, date(2026, 12, 21), None),
    ({"until": "2026-12-20"}, date(2026, 12, 21), "before today"),
    ({"until": "2027-12-22"}, date(2026, 12, 21), "365 days"),
    ({"owner": "nobody"}, date(2026, 12, 21), "nobody"),
    ({"added_by": "priya"}, date(2026, 12, 21), "priya"),
    ({"rule": "readable-contrast"}, date(2026, 12, 21), "must_pass"),
])
def test_check_exception(changes, today, match):
    if match is None:
        policy.check_exception(_exc(**changes), RULES, [_sourced()], PEOPLE, today)
    else:
        with pytest.raises(BrandError, match=match):
            policy.check_exception(_exc(**changes), RULES, [_sourced()], PEOPLE, today)


def test_visible_projects():
    ids = ["autumn", "secret", "spring"]
    assert policy.visible_projects(PEOPLE, "sam", "acme", ids) == ["spring"]
    assert policy.visible_projects(PEOPLE, "sam", "beta", ids) == []        # beta/spring is not acme/spring (G)
    assert policy.visible_projects(PEOPLE, "priya", "beta", ids) == ids
    assert policy.visible_projects(PEOPLE, None, "acme", ids) == ids
    with pytest.raises(BrandError):
        policy.visible_projects(PEOPLE, "nobody", "acme", ids)


CORE_KEYS = Core.model_construct(colors={"primary": None, "paper": None}, type={"body": None})


def _own(*ids: str, **changes) -> Patterns:
    return Patterns(schema_version=1, version="0.1",
                    patterns=[_sourced(pid=i).pattern.model_copy(update={"name": i, **changes}) for i in ids])


def test_merge_patterns_adds_project_patterns_after_the_brands():
    brand = [_sourced()]
    merged = patterns.merge_patterns(brand, _own("spring-post", "spring-story"), "spring", CORE_KEYS, {"follow-the-pattern"})
    assert [(s.pattern.id, s.source, s.holder) for s in merged] == [
        ("social-post", "brand", "acme"), ("spring-post", "project", "spring"), ("spring-story", "project", "spring")]
    assert patterns.merge_patterns(brand, None, "spring", CORE_KEYS, set()) == brand


@pytest.mark.parametrize(("own", "match"), [
    (_own("social-post"), "never overrides"),
    (_own("spring-post", "spring-post"), "this project"),
    (_own("spring-post", colors=["teal"]), "colors"),
    (_own("spring-post", fonts=["display"]), "fonts"),
    (_own("spring-post", rules=["no-such-rule"]), "rules"),
])
def test_merge_patterns_refuses(own, match):
    with pytest.raises(BrandError, match=match):
        patterns.merge_patterns([_sourced()], own, "spring", CORE_KEYS, {"follow-the-pattern"})
