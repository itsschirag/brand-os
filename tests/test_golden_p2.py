"""Phase 2 golden path: a company opens a project, a designer submits work, a person decides, and approved work
becomes a reference for the next review (spec-phase2-projects.md, Acceptance).

Integrator-owned (the CEO merges changes to it). Steps use only the waist: models, brandos.projects contracts and
pinned signatures, Store's public methods, review.review with `project` (lane C) and, for the surface, service.py,
the CLI and the MCP adapter (lane E). Decisions are made through Store.decide_submission as a person's terminal
would, except in the CLI tests. Each test carries the lanes it needs; the CEO removes a test's `@pending` marker
when those lanes are merged and it passes. Phase 2 exits with no `@pending` marker left.
"""
import ast
import io
import shutil
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
import yaml

import brandos.store as st
from brandos import scaffold
from brandos.builder import starter
from brandos.models import (
    FINAL_STATES,
    Core,
    ExceptedFinding,
    MemoryEntry,
    Patterns,
    Project,
    Revision,
    StoredReview,
    Submission,
    SubmissionDecision,
    SubmittedValues,
)
from brandos.projects import contracts, record
from brandos.store import BrandError, Store

PROJECT = Path(__file__).resolve().parent.parent
TODAY = date(2026, 12, 21)
PEOPLE = [
    {"id": "chirag", "name": "Chirag", "role": "founder"},
    {"id": "maya", "name": "Maya", "role": "brand-manager"},
    {"id": "priya", "name": "Priya", "role": "designer", "type": "in-house"},
    {"id": "sam", "name": "Sam", "role": "designer", "type": "freelance", "brands": ["acme"], "projects": ["spring"]},
]
ON_BRAND = {"colors": ["#1F5C4A", "#FAF6EE"], "pairs": [{"foreground": "#1C1B19", "background": "#FAF6EE", "use": "text"}],
            "fonts": ["Fraunces", "Inter"], "size": "1080x1080"}
OFF_SIZE = {**ON_BRAND, "size": "800x800"}   # a follow-the-pattern warning (a scored rule)


def pending(*lanes: str):
    return pytest.mark.xfail(reason=f"needs lane(s) {', '.join(lanes)}", strict=False)


def _tree(folder: Path) -> dict[str, tuple[int, int]]:
    return {p.relative_to(folder).as_posix(): (p.stat().st_mtime_ns, p.stat().st_size)
            for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.name != ".brandos.lock"}


def _bytes(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*"))
            if p.is_file() and p.name != ".brandos.lock"}


@pytest.fixture(scope="session")
def program_copy(tmp_path_factory):
    home = tmp_path_factory.mktemp("program-home")
    for folder in ("rules", "art", "studio", "builder"):
        shutil.copytree(PROJECT / folder, home / folder, ignore=shutil.ignore_patterns("__pycache__", "*.py"))
    shutil.copytree(PROJECT / "brands" / "sample", home / "brands" / "sample")
    return home


@pytest.fixture(autouse=True)
def hermetic(monkeypatch, program_copy):
    """Every fallback lands in a temp copy, never the repo; the clock is pinned (Store.today, ADR-020)."""
    for name in ("BRANDOS_HOME", "BRANDOS_BRANDS", "BRANDOS_PROJECT", "BRANDOS_CLI", "BRANDOS_CONFIG", "BRANDOS_AS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("BRANDOS_HOME", str(program_copy))
    monkeypatch.setattr(st, "ROOT", program_copy)
    monkeypatch.setattr(Store.__init__, "__defaults__", (program_copy, None, None))
    monkeypatch.setattr(Store, "today", lambda self: TODAY)
    before = _tree(PROJECT / "brands")
    yield
    assert _tree(PROJECT / "brands") == before, "a golden test wrote into the repo"


@pytest.fixture
def repo(tmp_path, monkeypatch) -> tuple[Path, Store]:
    """`brandos init acme`, four people in company.yaml, the starter patterns (social-post among them)."""
    root = tmp_path / "acme-brand"
    (root / ".git").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    scaffold.init(root, "acme", "Acme")
    # a temp repo's company.yaml, as a person would edit it; Store has no writer for an existing company.yaml
    (root / "company.yaml").write_text(yaml.safe_dump({"schema_version": 1, "name": "Acme", "people": PEOPLE}),
                                       encoding="utf-8")
    store = Store(company=root)
    store.start_patterns("acme", starter.starter_patterns(store.core("acme")))
    return root, store


def work(folder: Path, name: str = "poster.svg", body: str = "#1F5C4A") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg"><rect fill="{body}"/></svg>', encoding="utf-8")
    return path


def spring(store: Store, brand: str = "acme") -> Project:
    project = Project(schema_version=1, id="spring", name="Spring campaign", goal="Launch the spring lamp",
                      channels=["instagram"], lead="chirag", team=["priya", "sam"], version=1)
    return store.new_project(brand, project, "chirag", "Spring launch")


def reviewed(store: Store, brand: str, project: str, pattern: str, values: dict) -> StoredReview:
    """What service.submission_made does before the store writes: review with the project, keep it as a model."""
    from brandos.review import review
    v = SubmittedValues.model_validate(values)
    result = review(store, brand, pattern=pattern, colors=v.colors, pairs=v.pairs, fonts=v.fonts, size=v.size,
                    project=project)
    return record.stored_review(result)


def submit(store: Store, files: list[Path], by: str = "priya", values: dict = ON_BRAND, pattern: str = "social-post",
           brand: str = "acme", project: str = "spring", revise: str | None = None):
    stored = reviewed(store, brand, project, pattern, values)
    v = SubmittedValues.model_validate(values)
    if revise:
        return store.revise(brand, project, revise, files, by, stored, v, None)
    return store.submit(brand, project, files, pattern, by, stored, v, None)


def decide(store: Store, sid: str, action: str, by: str = "chirag", reason: str = "On brand.", **kw):
    return store.decide_submission("acme", "spring", sid, action, by, by, reason, **kw)


# --- FR-P2-01, 02, 05: projects ------------------------------------------------------------------------------

@pending("A")
def test_a_project_is_created_listed_and_read_with_its_history(repo):
    root, store = repo
    made = spring(store)
    assert store.projects("acme") == ["spring"] and store.project("acme", "spring") == made
    history = store.project_history("acme", "spring")
    assert [(h.version, h.action) for h in history] == [(1, "created")] and history[0].project == made
    with pytest.raises(BrandError):
        spring(store)  # an existing id


@pending("A")
def test_project_people_must_be_in_company_yaml(repo):
    _, store = repo
    with pytest.raises(BrandError, match="nobody"):
        store.new_project("acme", Project(schema_version=1, id="x", name="X", lead="nobody", version=1), "chirag", "x")


@pending("A")
def test_a_project_change_raises_the_version_and_appends_history(repo):
    root, store = repo
    spring(store)
    history = root / "brands/acme/projects/spring/history.yaml"
    before = history.read_bytes()
    changed = store.change_project("acme", "spring", {"status": "paused"}, "chirag", "chirag", "Waiting for stock")
    assert changed.version == 2 and changed.status == "paused"
    assert history.read_bytes().startswith(before)  # ADR-013
    assert store.project_history("acme", "spring")[-1].changed == ["status"]


# --- FR-P2-06, 07: submissions and the stored review ----------------------------------------------------------

@pending("A", "C")
def test_submit_gives_s1_with_a_stored_review_naming_the_versions(repo, tmp_path):
    root, store = repo
    spring(store)
    sub, rev = submit(store, [work(tmp_path / "in")])
    assert (sub.id, rev.id, sub.submitted_by) == ("s1", "r1", "priya")
    basis = rev.review.basis
    assert basis.brand == "acme" and basis.lineage[0].version == store.core("acme").version
    assert basis.project_version == 1 and basis.patterns and basis.brandos_version and len(basis.rules_sha256) == 64
    assert rev.review.pattern == "social-post" and rev.review.passed_code_checks
    folder = root / "brands/acme/projects/spring/submissions/s1/r1"
    assert (folder / "poster.svg").read_bytes() == (tmp_path / "in/poster.svg").read_bytes()
    assert store.revisions("acme", "spring", "s1") == [rev]


@pending("A", "C")
def test_only_the_lead_or_team_may_submit(repo, tmp_path):
    _, store = repo
    spring(store)
    with pytest.raises(BrandError):
        submit(store, [work(tmp_path / "in")], by="maya")


@pending("A", "C")
def test_a_link_or_a_bad_file_is_refused_and_nothing_is_written(repo, tmp_path):
    root, store = repo
    spring(store)
    good = work(tmp_path / "in")
    link = tmp_path / "in" / "link.svg"
    link.symlink_to(good)
    before = _bytes(root / "brands")
    for files in ([link], [tmp_path / "in"], [work(tmp_path / "in", "notes.txt")], [good, good]):
        with pytest.raises(BrandError):
            submit(store, files)
    assert _bytes(root / "brands") == before


# --- FR-P2-11, 12, 15: decisions and memory -------------------------------------------------------------------

@pending("A", "C")
def test_own_work_cannot_be_approved(repo, tmp_path):
    _, store = repo
    spring(store)
    submit(store, [work(tmp_path / "in")], by="chirag")
    with pytest.raises(BrandError, match="own"):
        decide(store, "s1", "approve", by="chirag")
    with pytest.raises(BrandError):
        decide(store, "s1", "approve", by="priya")  # a designer is not a decider


@pending("A", "C")
def test_approval_records_the_decision_and_a_memory_entry(repo, tmp_path):
    _, store = repo
    spring(store)
    _, rev = submit(store, [work(tmp_path / "in")])
    d = decide(store, "s1", "approve", reason="Clear, on brand.\nKeep the corner mark.")
    assert isinstance(d, SubmissionDecision) and d.outcome == "approved" and d.revision == "r1"
    assert d.reason == "Clear, on brand.\nKeep the corner mark." and d.reviewed == rev.review.basis
    [entry] = store.memory("acme")
    assert isinstance(entry, MemoryEntry)
    assert (entry.submission, entry.revision, entry.decided_by, entry.outcome) == ("s1", "r1", "chirag", "approved")
    assert entry.files == rev.files and entry.basis == rev.review.basis


@pending("A", "C")
def test_a_second_submission_lists_s1_as_an_approved_reference(repo, tmp_path):
    _, store = repo
    spring(store)
    submit(store, [work(tmp_path / "a")])
    decide(store, "s1", "approve", reason="The reference look")
    _, rev = submit(store, [work(tmp_path / "b")])
    [ref] = rev.review.references
    assert (ref.submission, ref.reason, ref.outcome) == ("s1", "The reference look", "approved")


@pending("A", "C")
def test_rejected_work_is_listed_as_discouraged(repo, tmp_path):
    _, store = repo
    spring(store)
    submit(store, [work(tmp_path / "a")])
    decide(store, "s1", "reject", reason="Too busy")
    _, rev = submit(store, [work(tmp_path / "b")])
    assert [r.submission for r in rev.review.discouraged] == ["s1"] and rev.review.references == []


# --- FR-P2-08, 09: revisions and the transition table ---------------------------------------------------------

@pending("A", "C")
def test_revising_after_approval_is_refused(repo, tmp_path):
    _, store = repo
    spring(store)
    submit(store, [work(tmp_path / "a")])
    decide(store, "s1", "approve")
    with pytest.raises(BrandError):
        submit(store, [work(tmp_path / "b")], revise="s1")


@pending("A", "C")
def test_revising_after_request_changes_adds_r2_and_keeps_r1_bytes(repo, tmp_path):
    root, store = repo
    spring(store)
    submit(store, [work(tmp_path / "a")])
    decide(store, "s1", "request-changes", reason="Larger headline", feedback="64 px at least")
    s1 = root / "brands/acme/projects/spring/submissions/s1"
    r1 = _bytes(s1 / "r1")
    rev = submit(store, [work(tmp_path / "b", body="#E8A33D")], revise="s1")
    assert isinstance(rev, Revision) and rev.id == "r2"
    assert _bytes(s1 / "r1") == r1
    decide(store, "s1", "approve")
    assert store.submission_decisions("acme", "spring", "s1")[-1].revision == "r2"


def _reach(store: Store, state: str, tmp_path: Path) -> None:
    """Bring s1 to `state` through allowed actions only."""
    submit(store, [work(tmp_path / "a")])
    path = {"open": [], "changes-requested": ["request-changes"], "approved": ["approve"], "rejected": ["reject"],
            "withdrawn": ["withdraw"]}[state]
    for action in path:
        decide(store, "s1", action, by="priya" if action == "withdraw" else "chirag")


@pending("A", "C")
@pytest.mark.parametrize(("state", "action"), [(s, a) for s in contracts.STATES for a in contracts.ACTIONS
                                               if (s, a) not in contracts.TRANSITIONS])
def test_every_action_outside_the_table_is_refused(repo, tmp_path, state, action):
    """Negative space of contracts.TRANSITIONS, enforced by the kernel: refused, and no record changes."""
    root, store = repo
    spring(store)
    _reach(store, state, tmp_path)
    before = _bytes(root / "brands")
    with pytest.raises(BrandError):
        if action == "revise":
            submit(store, [work(tmp_path / "x")], revise="s1")
        else:
            decide(store, "s1", action, by="priya" if action == "withdraw" else "chirag")
    assert _bytes(root / "brands") == before
    assert state in FINAL_STATES or (state, action) not in contracts.TRANSITIONS


@pending("A", "C")
def test_withdraw_by_the_submitter_or_the_lead_only(repo, tmp_path):
    _, store = repo
    spring(store)
    submit(store, [work(tmp_path / "a")])
    with pytest.raises(BrandError):
        decide(store, "s1", "withdraw", by="maya")
    assert decide(store, "s1", "withdraw", by="chirag").outcome == "withdrawn"  # the lead


# --- FR-P2-13: staleness --------------------------------------------------------------------------------------

@pending("A", "C")
def test_a_stale_decision_is_refused_unless_accepted(repo, tmp_path):
    _, store = repo
    spring(store)
    _, rev = submit(store, [work(tmp_path / "a")])
    store.change_project("acme", "spring", {"due": "2027-04-01"}, "chirag", "chirag", "Later launch")
    with pytest.raises(BrandError, match="project_version"):
        decide(store, "s1", "approve")
    d = decide(store, "s1", "approve", accept_stale=True)
    assert d.reviewed == rev.review.basis and d.current.project_version == 2


# --- FR-P2-03: project patterns -------------------------------------------------------------------------------

def _project_patterns(root: Path, ids: list[str]) -> None:
    social = starter.starter_patterns(Store(company=root).core("acme")).patterns[0]
    patterns = Patterns(schema_version=1, version="0.1",
                        patterns=[social.model_copy(update={"id": i, "name": i}) for i in ids])
    # a person writes project patterns by hand, as the brand's patterns.yaml
    (root / "brands/acme/projects/spring/patterns.yaml").write_text(yaml.safe_dump(patterns.model_dump()), encoding="utf-8")


@pending("A", "C")
def test_a_project_pattern_named_like_a_brand_pattern_is_refused(repo, tmp_path):
    root, store = repo
    spring(store)
    _project_patterns(root, ["social-post"])
    with pytest.raises(BrandError, match="social-post"):
        submit(store, [work(tmp_path / "a")])


@pending("A", "C")
def test_a_project_pattern_is_reviewed_and_recorded_with_its_hash(repo, tmp_path):
    root, store = repo
    spring(store)
    _project_patterns(root, ["spring-post"])
    _, rev = submit(store, [work(tmp_path / "a")], pattern="spring-post")
    assert rev.review.pattern == "spring-post" and rev.review.basis.project_patterns.holder == "spring"


# --- FR-P2-17 to 19: exceptions -------------------------------------------------------------------------------

@pending("A", "B")
def test_an_exception_on_a_must_pass_rule_is_refused(repo):
    root, store = repo
    spring(store)
    before = _bytes(root / "brands")
    with pytest.raises(BrandError, match="must"):
        store.add_exception("acme", "spring", "readable-contrast", "chirag", "Print only", "2027-01-31", None, "chirag")
    with pytest.raises(BrandError):
        store.add_exception("acme", "spring", "follow-the-pattern", "chirag", "Too long", "2028-01-31", None, "chirag")
    assert _bytes(root / "brands") == before


@pending("A", "B", "C")
def test_an_exception_marks_a_finding_excepted_then_expires(repo, tmp_path, monkeypatch):
    _, store = repo
    spring(store)
    e = store.add_exception("acme", "spring", "follow-the-pattern", "chirag", "Square test", "2026-12-31",
                            "social-post", "chirag")
    _, rev = submit(store, [work(tmp_path / "a")], values=OFF_SIZE)
    [f] = [f for f in rev.review.code_findings if f.rule == "follow-the-pattern"]
    assert isinstance(f, ExceptedFinding) and (f.exception, f.owner, f.until) == (e.id, "chirag", "2026-12-31")
    assert rev.review.passed_code_checks
    monkeypatch.setattr(Store, "today", lambda self: date(2027, 1, 1))
    later = reviewed(store, "acme", "spring", "social-post", OFF_SIZE)
    assert [f.severity for f in later.code_findings if f.rule == "follow-the-pattern"] == ["warning"]
    assert later.expired_exceptions == [e.id]


# --- BR-P2-02: append-only ------------------------------------------------------------------------------------

@pending("A", "C")
def test_records_are_append_only(repo, tmp_path):
    root, store = repo
    spring(store)
    submit(store, [work(tmp_path / "a")])
    s1 = root / "brands/acme/projects/spring/submissions/s1"
    decide(store, "s1", "request-changes", reason="One")
    first = (s1 / "decisions.yaml").read_bytes()
    submit(store, [work(tmp_path / "b")], revise="s1")
    decide(store, "s1", "approve", reason="Two")
    assert (s1 / "decisions.yaml").read_bytes().startswith(first)
    memory = (root / "brands/acme/memory/index.yaml").read_bytes()
    submit(store, [work(tmp_path / "c")])
    decide(store, "s2", "reject", reason="Three")
    assert (root / "brands/acme/memory/index.yaml").read_bytes().startswith(memory)


# --- sub-brands (ADR-004) -------------------------------------------------------------------------------------

@pending("A", "C")
def test_a_sub_brand_project_reads_the_resolved_brand(repo, tmp_path):
    root, store = repo
    scaffold.new_brand(store, "kids", "Acme Kids", "acme")
    spring(store, "kids")
    stored = reviewed(store, "kids", "spring", "social-post", ON_BRAND)   # the parent's pattern
    sub, rev = store.submit("kids", "spring", [work(tmp_path / "a")], "social-post", "priya", stored,
                            SubmittedValues.model_validate(ON_BRAND), None)
    assert [r.id for r in rev.review.basis.lineage] == ["kids", "acme"]
    assert (root / "brands/kids/projects/spring/submissions/s1/r1/poster.svg").is_file()
    assert store.memory("acme") == []


# --- FR-P2-04, BR-P2-07: brief and access ---------------------------------------------------------------------

@pending("A", "C", "E")
def test_the_brief_holds_the_goal_the_patterns_and_approved_work(repo, tmp_path):
    from brandos import service
    _, store = repo
    spring(store)
    submit(store, [work(tmp_path / "a")])
    decide(store, "s1", "approve", reason="The reference look")
    text = service.brief_view(store, "acme", "spring")["brief"]
    assert "Launch the spring lamp" in text and "social-post" in text and "The reference look" in text


@pending("A", "B", "E")
def test_a_freelancer_sees_only_assigned_projects(repo):
    from brandos import service
    _, store = repo
    spring(store)
    store.new_project("acme", Project(schema_version=1, id="secret", name="Secret", lead="chirag", version=1),
                      "chirag", "x")
    assert [p["id"] for p in service.project_list(store, "acme", as_person="sam")["projects"]] == ["spring"]
    assert [p["id"] for p in service.project_list(store, "acme", as_person="priya")["projects"]] == ["secret", "spring"]


# --- FR-P2-10, 11, 14, 20: the surface ------------------------------------------------------------------------

class Terminal(io.StringIO):
    def isatty(self):
        return True


@pending("A", "B", "C", "E")
def test_the_cli_decision_needs_a_terminal_and_the_typed_path(repo, tmp_path, monkeypatch):
    from brandos import cli
    root, store = repo
    monkeypatch.chdir(root)
    spring(store)
    assert cli.main(["submit", "acme/spring", str(work(tmp_path / "a")), "--pattern", "social-post", "--by", "priya"]) == 0
    argv = ["submission", "approve", "acme/spring/s1", "--as", "chirag", "--reason", "On brand"]
    monkeypatch.setattr(sys, "stdin", io.StringIO("acme/spring/s1\n"))
    assert cli.main(argv) == 2
    monkeypatch.setattr(sys, "stdin", Terminal("acme/spring\n"))
    assert cli.main(argv) == 1 and store.submission_decisions("acme", "spring", "s1") == []
    monkeypatch.setattr(sys, "stdin", Terminal("acme/spring/s1\n"))
    assert cli.main(argv) == 0
    assert store.submission_decisions("acme", "spring", "s1")[0].outcome == "approved" and store.memory("acme")


@pending("A", "B", "C", "E")
def test_validate_flags_an_edited_submission_file(repo, tmp_path, monkeypatch, capsys):
    from brandos import cli
    root, store = repo
    monkeypatch.chdir(root)
    spring(store)
    submit(store, [work(tmp_path / "a")])
    assert cli.main(["validate"]) == 0
    (root / "brands/acme/projects/spring/submissions/s1/r1/poster.svg").write_text("<svg/>", encoding="utf-8")
    capsys.readouterr()
    assert cli.main(["validate"]) == 1 and "poster.svg" in capsys.readouterr().out


P2_TOOLS = {"list_projects", "get_project", "get_brief", "list_submissions", "get_submission", "submit_work"}


@pending("E")
def test_mcp_adds_five_read_tools_and_submit_work(repo):
    tree = ast.parse((PROJECT / "brandos" / "adapters" / "mcp.py").read_text(encoding="utf-8"))
    tools = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.FunctionDef):
            for d in n.decorator_list:
                if isinstance(d, ast.Call) and getattr(d.func, "id", None) == "tool":
                    tools[n.name] = bool(d.args) and getattr(d.args[0], "id", None) == "WRITE"
    assert P2_TOOLS <= set(tools) and {t for t in P2_TOOLS if tools[t]} == {"submit_work"}
    assert len(tools) == 42


@pending("A", "B", "C", "E")
def test_submit_work_and_the_cli_store_the_same_kind_of_record(repo, tmp_path, monkeypatch):
    from brandos import service
    root, store = repo
    monkeypatch.chdir(root)
    spring(store)
    made = service.submission_made(store, "acme", "spring", [str(work(root / "work"))], "social-post", "priya",
                                   ON_BRAND, None, None, "brandos")
    assert made["submission"]["id"] == "s1" and "brandos submission approve" in made["next_step"]
    assert Submission.model_validate(made["submission"]) == store.submission("acme", "spring", "s1")


def test_golden_fixture_is_a_company_repo_with_people_and_patterns(repo):
    """Not pending: the starting point every test above shares works today."""
    root, store = repo
    assert store.brands() == ["acme"] and isinstance(store.core("acme"), Core)
    assert [p.id for p in store.company().people] == ["chirag", "maya", "priya", "sam"]
    assert "social-post" in [p.id for p in store.patterns("acme").patterns]
    assert store.projects("acme") == [] and (root / "brands/acme/projects").is_dir()
