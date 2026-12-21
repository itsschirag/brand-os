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
    policy.visible_projects: ["company", "person", "projects"],
    exceptions.active_exceptions: ["entries", "today"],
    exceptions.apply_exceptions: ["findings", "entries", "pattern", "today", "rules", "patterns"],
    checks.check_project: ["project", "history", "exceptions", "company", "today", "rules", "patterns"],
    checks.check_submission: ["submission", "revisions", "decisions", "hashes", "company"],
    checks.check_memory: ["entries", "decisions"],
    patterns.merge_patterns: ["brand", "project", "project_id", "core", "rule_ids"],
    references.pick_references: ["memory", "project", "pattern", "source", "company", "person"],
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
# What an agent-reachable writer may never name: a person-only operation, or a decision or memory record.
DECISION_RECORDS = {"SubmissionDecision", "SubmissionDecisions", "MemoryEntry", "MemoryIndex"}
DECISION_FILES = {"decisions.yaml", "index.yaml", "memory"}


def _store_parts(tree: ast.AST) -> tuple[dict[str, ast.AST], dict[str, ast.AST]]:
    """(Store's methods, store.py's module-level functions), by name."""
    store = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Store")
    methods = {n.name: n for n in store.body if isinstance(n, ast.FunctionDef)}
    functions = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    return methods, functions


def _writer_offenders(tree: ast.AST) -> list[str]:
    """Store.submit, Store.revise and every store-private method or function they call, transitively (names
    starting with '_': `self._x(...)` or `_x(...)`): none names a person-only operation, a decision or memory
    record type, or a decision or memory file. Public readers they call are not entered; they write nothing."""
    methods, functions = _store_parts(tree)
    todo = [(f"Store.{n}", methods[n]) for n in AGENT_WRITERS if n in methods]
    seen, out = set(), []
    forbidden = P2_PERSON_ONLY | DECIDING | PERSON_ONLY
    while todo:
        where, node = todo.pop()
        if where in seen:
            continue
        seen.add(where)
        out += [f"{where}:{line} {what}" for line, what in _names(node, forbidden)]
        for n in ast.walk(node):
            if isinstance(n, ast.Name) and n.id in forbidden | DECISION_RECORDS:
                out.append(f"{where}:{n.lineno} {n.id}")
            elif isinstance(n, ast.Attribute) and n.attr in DECISION_RECORDS:
                out.append(f"{where}:{n.lineno} {n.attr}")
            elif isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value in DECISION_FILES:
                out.append(f"{where}:{n.lineno} '{n.value}'")
            elif isinstance(n, ast.Call):
                f = n.func
                if (isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id == "self"
                        and f.attr.startswith("_") and f.attr in methods):
                    todo.append((f"Store.{f.attr}", methods[f.attr]))
                elif isinstance(f, ast.Name) and f.id.startswith("_") and f.id in functions:
                    todo.append((f.id, functions[f.id]))
    return out


def test_agent_reachable_store_writers_never_decide():
    """CEO ruling 5: submit and revise, and the store-private code under them, cannot decide or record a decision,
    whatever an MCP tool passes them."""
    assert _writer_offenders(_py(PROJECT / "brandos" / "store.py")) == []


@pytest.mark.parametrize("planted", [
    "def revise(self, b, p, s, files, by, review, values=None, note=None):\n    return self._finish(b, p, s, by)\n"
    "def _finish(self, b, p, s, by):\n    return self.decide_submission(b, p, s, 'r1', 'withdraw', by, by, 'auto')\n",
    "def submit(self, *a):\n    return _publish(self, *a)\n",
    "def revise(self, *a):\n    return self._record(*a)\ndef _record(self, b, p, s):\n    return SubmissionDecision(submission=s)\n",
    "def submit(self, *a):\n    return self._log(*a)\ndef _log(self, folder):\n    return _append_entry(folder / 'memory' / 'index.yaml')\n",
])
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
# Dynamic lookups that exist today, each with why it cannot reach the store (ruling 5). Adding one is an ADR change.
DYNAMIC_ALLOWED = {
    ("brandos/service.py", "getattr(core, section)"): "reads a section of a Core model, never the Store",
}
DYNAMIC_CALLS = {"methodcaller", "attrgetter", "__getattribute__", "vars", "__dict__", "system", "popen", "execv",
                 "execvp", "spawnv", "spawnvp", "startfile"}
DYNAMIC_MODULES = {"subprocess", "pty", "importlib", "runpy"}


def _dynamic_offenders(modules: dict[str, ast.AST]) -> list[str]:
    """In service.py and adapters/: a getattr whose name is not a constant, operator.methodcaller or attrgetter,
    __getattribute__, vars, __dict__, a shell or process call, or an import that can run another program or load
    a module by name. Each can call a person-only method without naming it, which the checks above cannot see."""
    out = []
    for rel, tree in modules.items():
        if not rel.startswith(CONNECTOR_FILES):
            continue
        for n in ast.walk(tree):
            if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("getattr", "setattr", "hasattr")
                    and len(n.args) > 1 and not isinstance(n.args[1], ast.Constant)):
                text = ast.unparse(n)
                if (rel, text) not in DYNAMIC_ALLOWED:
                    out.append(f"{rel}:{n.lineno} {text}")
            elif isinstance(n, ast.Attribute) and n.attr in DYNAMIC_CALLS:
                out.append(f"{rel}:{n.lineno} .{n.attr}")
            elif isinstance(n, ast.Name) and n.id in DYNAMIC_CALLS:
                out.append(f"{rel}:{n.lineno} {n.id}")
            elif isinstance(n, ast.Import):
                out += [f"{rel}:{n.lineno} import {a.name}" for a in n.names if a.name.split(".")[0] in DYNAMIC_MODULES]
            elif isinstance(n, ast.ImportFrom):
                if (n.module or "").split(".")[0] in DYNAMIC_MODULES:
                    out.append(f"{rel}:{n.lineno} from {n.module}")
                out += [f"{rel}:{n.lineno} import {a.name}" for a in n.names if a.name in DYNAMIC_CALLS]
    return out


def test_connectors_use_no_dynamic_dispatch_or_processes():
    modules = _modules()
    assert _dynamic_offenders(modules) == []
    for (rel, text) in DYNAMIC_ALLOWED:   # the allow-table names only lookups that still exist
        assert any(ast.unparse(n) == text for n in ast.walk(modules[rel]) if isinstance(n, ast.Call)), (rel, text)


@pytest.mark.parametrize("source", [
    "import operator\ndef f(s):\n    return operator.methodcaller('decide_submission', 'a')(s)",   # audit plant 1
    "from operator import methodcaller",
    "def f(s):\n    return getattr(s, 'decide_' + 'submission')",                                      # audit plant 2
    "ACTIONS = {'w': 'x'}\ndef f(s):\n    return getattr(s, ACTIONS['w'])",                          # audit plant 6
    "import subprocess\ndef f():\n    return subprocess.run(['brandos', 'submission', 'withdraw'])",  # audit plant 8
    "import os\ndef f():\n    return os.system('brandos submission withdraw')",
    "def f(s):\n    return type(s).__dict__['decide_submission'](s)",
    "def f(s):\n    return s.__getattribute__('x')",
    "import importlib\nm = importlib.import_module('brandos.cli')",
])
def test_a_planted_dynamic_dispatch_is_caught(source):
    assert _dynamic_offenders({"brandos/adapters/mcp.py": ast.parse(source)})
    assert _dynamic_offenders({"brandos/service.py": ast.parse(source)})


# --- policy and patterns: built in the waist (CEO ruling 9) -------------------------------------------------------

PEOPLE = Company(schema_version=1, name="Acme", people=[
    Person(id="chirag", name="Chirag", role="founder"), Person(id="maya", name="Maya", role="brand-manager"),
    Person(id="priya", name="Priya", role="designer", type="in-house"),
    Person(id="sam", name="Sam", role="designer", type="freelance", projects=["spring"])])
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
    assert policy.visible_projects(PEOPLE, "sam", ids) == ["spring"]
    assert policy.visible_projects(PEOPLE, "priya", ids) == ids
    assert policy.visible_projects(PEOPLE, None, ids) == ids
    with pytest.raises(BrandError):
        policy.visible_projects(PEOPLE, "nobody", ids)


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
