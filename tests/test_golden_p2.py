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
from datetime import date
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
    return store.new_project(brand, project, "chirag", "chirag", "Spring launch")


def reviewed(store: Store, brand: str, project: str, pattern: str, values: dict, by: str | None = None) -> StoredReview:
    """What service.submission_made does before the store writes: review with the project and the person (whose
    access limits the references, BR-P2-07), keep it as a model."""
    from brandos.review import review
    v = SubmittedValues.model_validate(values)
    result = review(store, brand, pattern=pattern, colors=v.colors, pairs=v.pairs, fonts=v.fonts, size=v.size,
                    project=project, person=by)
    return record.stored_review(result)


def submit(store: Store, files: list[Path], by: str = "priya", values: dict = ON_BRAND, pattern: str = "social-post",
           brand: str = "acme", project: str = "spring", revise: str | None = None):
    stored = reviewed(store, brand, project, pattern, values, by)
    v = SubmittedValues.model_validate(values)
    if revise:
        return store.revise(brand, project, revise, files, by, stored, v, None)
    return store.submit(brand, project, files, pattern, by, stored, v, None)


def decide(store: Store, sid: str, action: str, by: str = "chirag", reason: str = "On brand.", revision: str | None = None,
           project: str = "spring", **kw):
    """As a person's terminal decides: on the revision they saw, by default the latest (ADR-017)."""
    seen = revision or store.revisions("acme", project, sid)[-1].id
    return store.decide_submission("acme", project, sid, seen, action, by, by, reason, **kw)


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
        store.new_project("acme", Project(schema_version=1, id="x", name="X", lead="nobody", version=1), "chirag", "chirag",
                          "x")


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
    """Kills mutant m01 (any team member may withdraw)."""
    _, store = repo
    spring(store)
    submit(store, [work(tmp_path / "a")], by="sam")
    for other in ("maya", "priya"):   # a decider who is not the lead; a team member who did not submit
        with pytest.raises(BrandError):
            decide(store, "s1", "withdraw", by=other)
    assert decide(store, "s1", "withdraw", by="chirag").outcome == "withdrawn"  # the lead


# --- FR-P2-13: staleness --------------------------------------------------------------------------------------

@pending("A", "C")
def test_a_stale_decision_is_refused_unless_accepted(repo, tmp_path):
    """Kills mutants m03 (reject skips the staleness check) and m10 (memory records the basis at decision time)."""
    _, store = repo
    spring(store)
    _, rev = submit(store, [work(tmp_path / "a")])
    store.change_project("acme", "spring", {"due": "2027-04-01"}, "chirag", "chirag", "Later launch")
    for action in ("approve", "reject", "request-changes"):
        with pytest.raises(BrandError, match="project_version"):
            decide(store, "s1", action)
    d = decide(store, "s1", "approve", accept_stale=True)
    assert d.reviewed == rev.review.basis and d.current.project_version == 2
    [entry] = store.memory("acme")
    assert entry.basis == rev.review.basis != d.current   # what the work was reviewed against, not today's


@pending("A", "C")
def test_a_changed_project_patterns_file_makes_a_decision_stale(repo, tmp_path):
    """Kills mutant m02 (only project_version counts): every contracts.STALE_FIELDS field is compared."""
    root, store = repo
    spring(store)
    _project_patterns(root, ["spring-post"])
    submit(store, [work(tmp_path / "a")])
    _project_patterns(root, ["spring-post", "spring-story"])   # a person adds a project pattern by hand
    with pytest.raises(BrandError, match="project_patterns"):
        decide(store, "s1", "approve")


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
        store.add_exception("acme", "spring", "readable-contrast", "chirag", "Print only", "2027-01-31", None, "chirag",
                            "chirag")
    with pytest.raises(BrandError):
        store.add_exception("acme", "spring", "follow-the-pattern", "chirag", "Too long", "2028-01-31", None, "chirag",
                            "chirag")
    with pytest.raises(BrandError):   # a designer may not add one (contracts.MANAGE_BY)
        store.add_exception("acme", "spring", "follow-the-pattern", "chirag", "Mine", "2027-01-31", None, "priya", "priya")
    assert _bytes(root / "brands") == before


@pending("A", "B", "C")
def test_an_exception_marks_a_finding_excepted_then_expires(repo, tmp_path, monkeypatch):
    _, store = repo
    spring(store)
    e = store.add_exception("acme", "spring", "follow-the-pattern", "chirag", "Square test", "2026-12-31",
                            "social-post", "chirag", "chirag")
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
    """A sub-brand's review never lists its parent's approved work (// OQ-P2-07 assumption)."""
    root, store = repo
    scaffold.new_brand(store, "kids", "Acme Kids", "acme")
    spring(store, "kids")
    stored = reviewed(store, "kids", "spring", "social-post", ON_BRAND)   # the parent's pattern
    sub, rev = store.submit("kids", "spring", [work(tmp_path / "a")], "social-post", "priya", stored,
                            SubmittedValues.model_validate(ON_BRAND), None)
    assert [r.id for r in rev.review.basis.lineage] == ["kids", "acme"]
    assert (root / "brands/kids/projects/spring/submissions/s1/r1/poster.svg").is_file()
    assert store.memory("acme") == []
    spring(store)                                                          # the parent's own project
    submit(store, [work(tmp_path / "p")])
    decide(store, "s1", "approve", reason="Parent look")
    assert reviewed(store, "kids", "spring", "social-post", ON_BRAND).references == []   # kills m13 (ADR-019)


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
                      "chirag", "chirag", "x")
    assert [p["id"] for p in service.project_list(store, "acme", as_person="sam")["projects"]] == ["spring"]
    assert [p["id"] for p in service.project_list(store, "acme", as_person="priya")["projects"]] == ["secret", "spring"]
    scaffold.new_brand(store, "beta", "Beta")            # sequence G: beta/spring is not the acme/spring sam may see
    spring(store, "beta")
    assert service.project_list(store, "beta", as_person="sam")["projects"] == []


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
    monkeypatch.setattr(sys, "stdin", io.StringIO("acme/spring/s1/r1\n"))
    assert cli.main(argv) == 2
    for typed in ("acme/spring\n", "acme/spring/s1\n", "acme/spring/s1/r2\n"):   # the full path of the revision shown
        monkeypatch.setattr(sys, "stdin", Terminal(typed))
        assert cli.main(argv) == 1 and store.submission_decisions("acme", "spring", "s1") == []
    monkeypatch.setattr(sys, "stdin", Terminal("acme/spring/s1/r1\n"))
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


# --- audit HALT on 7f70178: the CEO's rulings, each with the sequence that broke a wrong kernel -------------------

@pending("A", "C")
def test_A_a_decider_who_made_any_revision_may_not_decide_it(repo, tmp_path):
    """Ruling 2 (sequence A): the lead revises priya's submission, then tries to approve it. Refused; a decider who
    made no revision may."""
    root, store = repo
    spring(store)
    submit(store, [work(tmp_path / "a")], by="priya")
    decide(store, "s1", "request-changes", reason="Redo")
    submit(store, [work(tmp_path / "b", body="#E8A33D")], by="chirag", revise="s1")    # chirag makes r2
    before = _bytes(root / "brands")
    for action in ("approve", "reject", "request-changes"):
        with pytest.raises(BrandError, match="own"):
            decide(store, "s1", action, by="chirag")
    assert _bytes(root / "brands") == before
    assert decide(store, "s1", "approve", by="maya").revision == "r2"


@pending("A", "C")
def test_B_a_revision_added_after_the_person_looked_is_never_decided(repo, tmp_path):
    """Ruling 1 (sequence B): the person saw r1; an agent added r2; the decision names r1 and is refused."""
    root, store = repo
    spring(store)
    submit(store, [work(tmp_path / "a")])
    seen = store.revisions("acme", "spring", "s1")[-1].id
    submit(store, [work(tmp_path / "b", body="#FF00FF")], revise="s1")
    before = _bytes(root / "brands")
    with pytest.raises(BrandError, match="r2"):
        decide(store, "s1", "approve", revision=seen)
    with pytest.raises(BrandError):
        decide(store, "s1", "approve", revision="r9")
    assert _bytes(root / "brands") == before
    assert decide(store, "s1", "approve", revision="r2").revision == "r2"


@pending("A", "C")
def test_D_a_project_pattern_takes_references_only_from_its_own_project(repo, tmp_path):
    """Ruling 8 (sequence D): two projects each own a pattern called 'hero'; spring's approved work is never a
    reference in autumn. Memory and references record where the pattern comes from."""
    root, store = repo
    spring(store)
    store.new_project("acme", Project(schema_version=1, id="autumn", name="Autumn", lead="chirag", team=["priya"],
                                      version=1), "chirag", "chirag", "Autumn launch")
    _project_patterns(root, ["hero"])
    shutil.copy(root / "brands/acme/projects/spring/patterns.yaml", root / "brands/acme/projects/autumn/patterns.yaml")
    submit(store, [work(tmp_path / "a")], pattern="hero")
    decide(store, "s1", "approve", reason="Spring secret direction")
    [entry] = store.memory("acme")
    assert (entry.pattern, entry.pattern_source) == ("hero", "project")
    assert reviewed(store, "acme", "autumn", "hero", ON_BRAND).references == []
    [ref] = reviewed(store, "acme", "spring", "hero", ON_BRAND).references
    assert (ref.project, ref.pattern_source) == ("spring", "project")


@pending("A", "B", "C")
def test_references_leave_out_projects_the_person_may_not_see(repo, tmp_path):
    """Ruling 8, BR-P2-07: a freelancer's review lists no approved work from a project outside their list. Same
    project first, then the rest of the brand (kills m14: newest first alone would put secret first)."""
    root, store = repo
    spring(store)
    store.new_project("acme", Project(schema_version=1, id="secret", name="Secret", lead="chirag", team=["priya"],
                                      version=1), "chirag", "chirag", "x")
    submit(store, [work(tmp_path / "a")])
    decide(store, "s1", "approve", reason="Spring look")
    submit(store, [work(tmp_path / "b")], project="secret")
    decide(store, "s1", "approve", project="secret", reason="Secret look")
    assert [r.project for r in reviewed(store, "acme", "spring", "social-post", ON_BRAND, by="priya").references] == [
        "spring", "secret"]
    assert [r.project for r in reviewed(store, "acme", "spring", "social-post", ON_BRAND, by="sam").references] == [
        "spring"]


def _append_by_hand(path: Path, entry: dict) -> None:
    """A person (or a clone merge) adds an entry with an editor, keeping what is there."""
    path.write_text(path.read_text(encoding="utf-8") + yaml.safe_dump([entry], sort_keys=False), encoding="utf-8")


@pending("A", "B", "C")
def test_a_hand_written_must_pass_exception_is_never_applied(repo, tmp_path):
    """Ruling 3: an exception on a must_pass rule, written by hand past add_exception, changes nothing: the error
    stays, the review says why, validate reports it."""
    root, store = repo
    spring(store)
    path = root / "brands/acme/projects/spring/exceptions.yaml"
    path.write_text(yaml.safe_dump({"schema_version": 1, "entries": [
        {"kind": "exception", "id": "e1", "rule": "readable-contrast", "pattern": None, "owner": "chirag",
         "reason": "Print only", "until": "2026-12-31", "added_by": "chirag", "login": "chirag",
         "added": "2026-12-21T10:00:00.000000+00:00"}]}, sort_keys=False), encoding="utf-8")
    low = {**ON_BRAND, "pairs": [{"foreground": "#FAF6EE", "background": "#FAF6EE", "use": "text"}]}
    stored = reviewed(store, "acme", "spring", "social-post", low)
    assert [f.severity for f in stored.code_findings if f.rule == "readable-contrast"] == ["error"]
    assert not stored.passed_code_checks
    assert [line.split(":")[0] for line in stored.exceptions_not_applied] == ["exception e1 not applied"]


@pending("A", "B", "C", "E")
def test_validate_reports_a_must_pass_exception(repo, monkeypatch, capsys):
    from brandos import cli
    root, store = repo
    monkeypatch.chdir(root)
    spring(store)
    assert cli.main(["validate"]) == 0
    path = root / "brands/acme/projects/spring/exceptions.yaml"
    path.write_text(yaml.safe_dump({"schema_version": 1, "entries": [
        {"kind": "exception", "id": "e1", "rule": "readable-contrast", "owner": "chirag", "reason": "Print only",
         "until": "2026-12-31", "added_by": "chirag", "login": "chirag", "added": "2026-12-21T10:00:00.000000+00:00"}]}),
        encoding="utf-8")
    capsys.readouterr()
    assert cli.main(["validate"]) == 1 and "e1" in capsys.readouterr().out


@pending("A", "B", "C")
def test_an_exception_stops_applying_when_its_pattern_is_locked(repo, tmp_path):
    """Ruling 3: the lock state is read at every review, not only when the exception was added."""
    root, store = repo
    spring(store)
    _project_patterns(root, ["spring-post"])
    e = store.add_exception("acme", "spring", "follow-the-pattern", "chirag", "Square test", "2026-12-31", "spring-post",
                            "chirag", "chirag")
    first = reviewed(store, "acme", "spring", "spring-post", OFF_SIZE)
    assert [f.severity for f in first.code_findings if f.rule == "follow-the-pattern"] == ["excepted"]
    path = root / "brands/acme/projects/spring/patterns.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["patterns"][0]["status"] = "locked"                        # a person locks it later
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    later = reviewed(store, "acme", "spring", "spring-post", OFF_SIZE)
    assert [f.severity for f in later.code_findings if f.rule == "follow-the-pattern"] == ["warning"]
    assert later.exceptions_not_applied and later.exceptions_not_applied[0].startswith(f"exception {e.id} not applied")


@pending("A", "C")
def test_a_clone_merge_duplicate_never_makes_the_brand_unreadable(repo, tmp_path):
    """Rulings 7 and 5 (sequence C): a second memory entry for s1 and a second e1, merged by hand. Reads and reviews
    still run; the doubled submission is withheld from references (fail closed) and the review says so."""
    root, store = repo
    spring(store)
    submit(store, [work(tmp_path / "a")])
    decide(store, "s1", "approve", reason="First clone")
    memory = root / "brands/acme/memory/index.yaml"
    data = yaml.safe_load(memory.read_text(encoding="utf-8"))
    _append_by_hand(memory, dict(data["entries"][0], reason="Other clone"))
    store.add_exception("acme", "spring", "follow-the-pattern", "chirag", "Square test", "2026-12-31", "social-post",
                        "chirag", "chirag")
    exceptions = root / "brands/acme/projects/spring/exceptions.yaml"
    first = yaml.safe_load(exceptions.read_text(encoding="utf-8"))["entries"][0]
    _append_by_hand(exceptions, dict(first, reason="Other clone", until="2026-12-30"))
    assert [e.reason for e in store.memory("acme")] == ["First clone", "Other clone"]
    assert len(store.exception_log("acme", "spring")) == 2
    stored = reviewed(store, "acme", "spring", "social-post", OFF_SIZE)
    [f] = [f for f in stored.code_findings if f.rule == "follow-the-pattern"]
    assert f.until == "2026-12-31" and stored.references == []
    assert [line.split(" ")[0] for line in stored.references_withheld] == ["spring/s1"]


@pending("A", "C")
def test_E_clones_that_decided_differently_give_no_reference(repo, tmp_path):
    """Ruling 5 (sequence E): clone X approved s1, clone Y rejected it; after a 'keep both' merge neither memory entry
    is shown as approved or discouraged work."""
    root, store = repo
    spring(store)
    submit(store, [work(tmp_path / "a")])
    decide(store, "s1", "approve", reason="Clone X: on brand")
    decisions = root / "brands/acme/projects/spring/submissions/s1/decisions.yaml"
    memory = root / "brands/acme/memory/index.yaml"
    d0 = yaml.safe_load(decisions.read_text(encoding="utf-8"))["entries"][0]
    m0 = yaml.safe_load(memory.read_text(encoding="utf-8"))["entries"][0]
    _append_by_hand(decisions, dict(d0, outcome="rejected", decided_by="maya", login="maya", reason="Clone Y: off brand"))
    _append_by_hand(memory, dict(m0, outcome="rejected", decided_by="maya", reason="Clone Y: off brand"))
    stored = reviewed(store, "acme", "spring", "social-post", ON_BRAND)
    assert stored.references == [] and stored.discouraged == []
    assert stored.references_withheld and stored.references_withheld[0].startswith("spring/s1")


@pending("A", "C")
def test_F_a_hand_written_self_approval_is_never_repaired_into_memory(repo, tmp_path):
    """Ruling 2 (sequence F, ADR-014): priya writes an approval of her own s1 by hand; the next real decision repairs
    only decisions policy.decision_problem passes, so s1 never reaches memory or a review's references."""
    root, store = repo
    spring(store)
    _, rev = submit(store, [work(tmp_path / "a")], by="priya")
    path = root / "brands/acme/projects/spring/submissions/s1/decisions.yaml"
    path.write_text(yaml.safe_dump({"schema_version": 1, "entries": [{
        "submission": "s1", "revision": "r1", "outcome": "approved", "decided_by": "priya", "decider_role": "founder",
        "login": "priya", "reason": "Mine, approved by me", "date": "2026-12-21T10:00:00.000000+00:00",
        "reviewed": rev.review.basis.model_dump()}]}), encoding="utf-8")
    submit(store, [work(tmp_path / "b")], by="priya")
    decide(store, "s2", "reject", by="chirag", reason="Off brand")
    assert [(e.submission, e.outcome) for e in store.memory("acme")] == [("s2", "rejected")]
    assert reviewed(store, "acme", "spring", "social-post", ON_BRAND).references == []


@pending("A", "C")
def test_a_decision_records_the_deciders_role(repo, tmp_path):
    """Ruling 2: decider_role is written at decision time, from company.yaml."""
    _, store = repo
    spring(store)
    submit(store, [work(tmp_path / "a")])
    assert decide(store, "s1", "approve", by="maya").decider_role == "brand-manager"


@pending("A", "C")
def test_m25_a_revision_with_a_stale_or_wrong_review_is_refused(repo, tmp_path):
    """Kills mutant m25 (revise skips the review check)."""
    root, store = repo
    spring(store)
    submit(store, [work(tmp_path / "a")])
    decide(store, "s1", "request-changes", reason="Redo")
    v = SubmittedValues.model_validate(ON_BRAND)
    other = reviewed(store, "acme", "spring", "website-hero", ON_BRAND)
    before = _bytes(root / "brands")
    with pytest.raises(BrandError):
        store.revise("acme", "spring", "s1", [work(tmp_path / "b")], "priya", other, v, None)
    old = reviewed(store, "acme", "spring", "social-post", ON_BRAND)
    store.change_project("acme", "spring", {"due": "2027-04-01"}, "chirag", "chirag", "Later launch")
    before = _bytes(root / "brands")
    with pytest.raises(BrandError):
        store.revise("acme", "spring", "s1", [work(tmp_path / "c")], "priya", old, v, None)
    assert _bytes(root / "brands") == before


@pending("A", "C")
def test_m26_a_decider_who_made_a_middle_revision_may_not_decide(repo, tmp_path):
    """Kills mutant m26 (own-work check on the latest revision only): r1 priya, r2 chirag, r3 priya."""
    _, store = repo
    spring(store)
    submit(store, [work(tmp_path / "a")], by="priya")
    decide(store, "s1", "request-changes", by="maya", reason="One")
    submit(store, [work(tmp_path / "b")], by="chirag", revise="s1")
    decide(store, "s1", "request-changes", by="maya", reason="Two")
    submit(store, [work(tmp_path / "c")], by="priya", revise="s1")
    with pytest.raises(BrandError, match="own"):
        decide(store, "s1", "approve", by="chirag")


@pending("A", "B", "C")
def test_m28_the_first_entry_for_an_exception_id_counts(repo, tmp_path, monkeypatch):
    """Kills mutant m28: a merged second e1 with a later `until` never keeps an expired e1 alive."""
    root, store = repo
    spring(store)
    store.add_exception("acme", "spring", "follow-the-pattern", "chirag", "Square test", "2026-12-31", "social-post",
                        "chirag", "chirag")
    exceptions = root / "brands/acme/projects/spring/exceptions.yaml"
    first = yaml.safe_load(exceptions.read_text(encoding="utf-8"))["entries"][0]
    _append_by_hand(exceptions, dict(first, reason="Other clone", until="2027-06-30"))
    monkeypatch.setattr(Store, "today", lambda self: date(2027, 1, 1))
    later = reviewed(store, "acme", "spring", "social-post", OFF_SIZE)
    assert [f.severity for f in later.code_findings if f.rule == "follow-the-pattern"] == ["warning"]
    assert later.expired_exceptions == ["e1"]


@pending("A", "B", "C")
def test_m29_an_any_pattern_exception_never_loosens_a_locked_reviewed_pattern(repo, tmp_path):
    """Kills mutant m29 (exception_problem without the reviewed pattern)."""
    root, store = repo
    spring(store)
    _project_patterns(root, ["spring-post"])
    path = root / "brands/acme/projects/spring/patterns.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["patterns"][0]["status"] = "locked"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    e = store.add_exception("acme", "spring", "follow-the-pattern", "chirag", "Any pattern", "2026-12-31", None,
                            "chirag", "chirag")
    stored = reviewed(store, "acme", "spring", "spring-post", OFF_SIZE)
    assert [f.severity for f in stored.code_findings if f.rule == "follow-the-pattern"] == ["warning"]
    assert stored.exceptions_not_applied[0].startswith(f"exception {e.id} not applied")


@pending("A", "B", "C", "E")
def test_validate_reports_clone_merge_duplicates_with_a_fix(repo, tmp_path, monkeypatch, capsys):
    from brandos import cli
    root, store = repo
    monkeypatch.chdir(root)
    spring(store)
    submit(store, [work(tmp_path / "a")])
    decide(store, "s1", "approve")
    memory = root / "brands/acme/memory/index.yaml"
    _append_by_hand(memory, yaml.safe_load(memory.read_text(encoding="utf-8"))["entries"][0])
    capsys.readouterr()
    assert cli.main(["validate"]) == 1
    out = capsys.readouterr().out
    assert "s1" in out and "remove" in out


@pending("A", "B", "C", "E")
@pytest.mark.parametrize(("by", "role"), [("priya", "founder"), ("maya", None), ("maya", "designer")],
                         ids=["own work", "no role recorded", "not a decider role"])
def test_validate_rechecks_who_decided(repo, tmp_path, monkeypatch, capsys, by, role):
    """Rulings 11 and 2: a decision written by hand by the submitter, one with no decider_role, and one recording a
    role that is not a decider role are each an error."""
    from brandos import cli
    root, store = repo
    monkeypatch.chdir(root)
    spring(store)
    _, rev = submit(store, [work(tmp_path / "a")])
    assert cli.main(["validate"]) == 0
    decisions = root / "brands/acme/projects/spring/submissions/s1/decisions.yaml"
    entry = {"submission": "s1", "revision": "r1", "outcome": "approved", "decided_by": by, "login": by,
             "reason": "By hand", "date": "2026-12-21T10:00:00.000000+00:00", "reviewed": rev.review.basis.model_dump()}
    if role:
        entry["decider_role"] = role
    decisions.write_text(yaml.safe_dump({"schema_version": 1, "entries": [entry]}), encoding="utf-8")
    capsys.readouterr()
    assert cli.main(["validate"]) == 1 and by in capsys.readouterr().out


@pending("A", "B", "C", "E")
def test_validate_only_warns_when_a_valid_deciders_role_changed_since(repo, tmp_path, monkeypatch, capsys):
    """OQ-P2-15: maya decided as brand-manager; company.yaml now says designer. A warning, not an error."""
    from brandos import cli
    root, store = repo
    monkeypatch.chdir(root)
    spring(store)
    submit(store, [work(tmp_path / "a")])
    decide(store, "s1", "approve", by="maya")
    people = [dict(p, role="designer") if p["id"] == "maya" else p for p in PEOPLE]
    (root / "company.yaml").write_text(yaml.safe_dump({"schema_version": 1, "name": "Acme", "people": people}),
                                       encoding="utf-8")
    capsys.readouterr()
    assert cli.main(["validate"]) == 0 and "maya" in capsys.readouterr().out


@pending("A", "C")
def test_a_review_of_another_pattern_or_an_older_brand_is_refused(repo, tmp_path):
    """Kills mutants m04 (no basis check) and m05 (no pattern check): the store re-checks the review it is given."""
    root, store = repo
    spring(store)
    v = SubmittedValues.model_validate(ON_BRAND)
    other = reviewed(store, "acme", "spring", "website-hero", ON_BRAND)
    old = reviewed(store, "acme", "spring", "social-post", ON_BRAND)
    before = _bytes(root / "brands")
    with pytest.raises(BrandError):   # current basis, another pattern
        store.submit("acme", "spring", [work(tmp_path / "a")], "social-post", "priya", other, v, None)
    assert _bytes(root / "brands") == before
    store.change_project("acme", "spring", {"due": "2027-04-01"}, "chirag", "chirag", "Later launch")
    before = _bytes(root / "brands")
    with pytest.raises(BrandError):   # the right pattern, an older basis
        store.submit("acme", "spring", [work(tmp_path / "a")], "social-post", "priya", old, v, None)
    assert _bytes(root / "brands") == before


@pending("A", "C")
def test_a_file_one_byte_over_the_limit_is_refused_not_cut(repo, tmp_path):
    """Kills mutant m06 (silent truncation at MAX_SUBMISSION_FILE_BYTES)."""
    from brandos.models import MAX_SUBMISSION_FILE_BYTES
    root, store = repo
    spring(store)
    big = tmp_path / "in" / "big.png"
    big.parent.mkdir(parents=True)
    with big.open("wb") as f:
        f.truncate(MAX_SUBMISSION_FILE_BYTES + 1)
    before = _bytes(root / "brands")
    with pytest.raises(BrandError):
        submit(store, [big])
    assert _bytes(root / "brands") == before


@pending("A", "C")
def test_a_paused_project_takes_no_submission(repo, tmp_path):
    """Kills mutant m09."""
    root, store = repo
    spring(store)
    store.change_project("acme", "spring", {"status": "paused"}, "chirag", "chirag", "Waiting for stock")
    before = _bytes(root / "brands")
    with pytest.raises(BrandError, match="paused"):
        submit(store, [work(tmp_path / "a")])
    assert _bytes(root / "brands") == before


@pending("A")
def test_who_may_create_or_change_a_project(repo):
    """Ruling 10: contracts.MANAGE_BY, read by policy.may_manage."""
    _, store = repo
    with pytest.raises(BrandError):
        store.new_project("acme", Project(schema_version=1, id="x", name="X", lead="chirag", version=1), "priya", "priya",
                          "x")
    spring(store)
    with pytest.raises(BrandError):
        store.change_project("acme", "spring", {"status": "paused"}, "priya", "priya", "x")
    assert store.change_project("acme", "spring", {"status": "paused"}, "maya", "maya", "x").version == 2


@pending("A", "C")
def test_an_append_keeps_a_hand_formatted_entry_and_its_comment(repo, tmp_path):
    """Kills mutant m11 (re-dump on append): every old byte, comments and layout included, survives."""
    root, store = repo
    spring(store)
    submit(store, [work(tmp_path / "a")])
    decide(store, "s1", "request-changes", reason="One")
    decisions = root / "brands/acme/projects/spring/submissions/s1/decisions.yaml"
    edited = decisions.read_text(encoding="utf-8").replace("reason: One", "reason:   One   # checked by legal") + "# keep\n"
    decisions.write_text(edited, encoding="utf-8")
    submit(store, [work(tmp_path / "b")], revise="s1")
    decide(store, "s1", "approve", by="maya", reason="Two")
    assert decisions.read_text(encoding="utf-8").startswith(edited)
    memory = root / "brands/acme/memory/index.yaml"
    kept = memory.read_text(encoding="utf-8") + "# from the spring review\n"
    memory.write_text(kept, encoding="utf-8")
    submit(store, [work(tmp_path / "c")])
    decide(store, "s2", "reject", reason="Three")
    assert memory.read_text(encoding="utf-8").startswith(kept)


@pending("A", "C")
def test_a_hard_link_a_fifo_or_a_linked_folder_is_refused(repo, tmp_path):
    """Ruling 6, ADR-016: every path component checked, st_nlink 1, a regular file opened O_NOFOLLOW."""
    import os
    root, store = repo
    spring(store)
    good = work(tmp_path / "in")
    hard = tmp_path / "in" / "hard.svg"
    os.link(good, hard)
    fifo = tmp_path / "in" / "pipe.svg"
    os.mkfifo(fifo)
    (tmp_path / "linked").symlink_to(tmp_path / "in")
    before = _bytes(root / "brands")
    for files in ([hard], [fifo], [tmp_path / "linked" / "poster.svg"]):
        with pytest.raises(BrandError):
            submit(store, files)
    assert _bytes(root / "brands") == before
    assert not any((root / ".brandos-tmp").glob("*")), "a refused submission leaves no staging folder"


@pending("A", "C")
def test_staging_is_outside_every_record_tree(repo, tmp_path, monkeypatch):
    """Ruling 13, ADR-016: a submission is staged under <company root>/.brandos-tmp/ and published by renaming the
    staged folder into the record tree; nothing is staged under brands/."""
    import os
    root, store = repo
    spring(store)
    moved = []
    for name in ("rename", "replace"):
        real = getattr(os, name)

        def spy(src, dst, *a, _real=real, **k):
            if Path(src).is_dir():
                moved.append((Path(src).resolve(), Path(dst).resolve()))
            return _real(src, dst, *a, **k)

        monkeypatch.setattr(os, name, spy)
    submit(store, [work(tmp_path / "a")])
    submit(store, [work(tmp_path / "b")], revise="s1")
    staging = (root / ".brandos-tmp").resolve()
    assert len(moved) == 2 and all(src.is_relative_to(staging) for src, _ in moved)
    assert [dst.name for _, dst in moved] == ["s1", "r2"]
    assert not any(staging.iterdir())


@pending("E")
def test_init_ignores_the_staging_folder(tmp_path):
    root = tmp_path / "new"
    (root / ".git").mkdir(parents=True)
    scaffold.init(root, "acme", "Acme")
    assert ".brandos-tmp/" in (root / ".gitignore").read_text(encoding="utf-8").splitlines()


@pending("A")
def test_the_waist_stub_helper_is_gone():
    """Ruling 12: lane A removes not_built from brandos/projects and its import from store.py."""
    package = (PROJECT / "brandos" / "projects" / "__init__.py").read_text(encoding="utf-8")
    store_src = (PROJECT / "brandos" / "store.py").read_text(encoding="utf-8")
    assert "not_built" not in package and "not_built" not in store_src


P2_TOOLS = {"list_projects", "get_project", "get_brief", "list_submissions", "get_submission", "submit_work"}
P1_TOOLS = {   # the 36 served before Phase 2 (tests/test_adapters.py)
    "check_design", "check_logo", "check_names", "check_palette", "check_strategy", "check_voice", "get_art_catalog",
    "get_art_dialogue", "get_brand", "get_builder_dialogue", "get_builder_steps", "get_logo_brief", "get_patterns",
    "get_rivals", "get_rules", "get_starter_patterns", "get_tokens", "list_brands", "list_proposals", "propose_change",
    "propose_changes", "review_design", "studio_claim", "studio_context", "studio_next", "studio_propose",
    "studio_report", "studio_resolve", "studio_respond", "studio_review", "studio_start", "studio_status",
    "studio_submit", "suggest_art", "suggest_palettes", "suggest_type",
}
ALL_TOOLS = P1_TOOLS | P2_TOOLS


@pending("E")
def test_mcp_adds_five_read_tools_and_submit_work(repo):
    tree = ast.parse((PROJECT / "brandos" / "adapters" / "mcp.py").read_text(encoding="utf-8"))
    tools = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.FunctionDef):
            for d in n.decorator_list:
                if isinstance(d, ast.Call) and getattr(d.func, "id", None) == "tool":
                    tools[n.name] = bool(d.args) and getattr(d.args[0], "id", None) == "WRITE"
    assert set(tools) == ALL_TOOLS and len(ALL_TOOLS) == 42   # ruling 5: the exact set, not a word list
    assert {t for t in P2_TOOLS if tools[t]} == {"submit_work"}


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


def test_the_tool_list_before_phase_2_is_pinned():
    """Not pending: P1_TOOLS is exactly what the adapter serves today, so ALL_TOOLS above cannot drift silently."""
    tree = ast.parse((PROJECT / "brandos" / "adapters" / "mcp.py").read_text(encoding="utf-8"))
    served = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and any(
        isinstance(d, ast.Call) and getattr(d.func, "id", None) == "tool" for d in n.decorator_list)}
    assert served - P2_TOOLS == P1_TOOLS


def test_golden_fixture_is_a_company_repo_with_people_and_patterns(repo):
    """Not pending: the starting point every test above shares works today."""
    root, store = repo
    assert store.brands() == ["acme"] and isinstance(store.core("acme"), Core)
    assert [p.id for p in store.company().people] == ["chirag", "maya", "priya", "sam"]
    assert "social-post" in [p.id for p in store.patterns("acme").patterns]
    assert store.projects("acme") == [] and (root / "brands/acme/projects").is_dir()
