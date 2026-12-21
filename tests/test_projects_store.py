"""The Phase 2 kernel in brandos/store.py (FR-P2-01, 02, 05 to 09, 11 to 13, 15, 17, 21; BR-P2-01, 02, 05; ADR-012 to
ADR-018, ADR-024). Lane A.

Every test runs in a temp company repo, on a main brand and on a sub-brand where the record lives in the brand's own
folder. Reviews are built here as StoredReview against Store.basis, so no other lane's review code is needed. Each
test names the break it catches; the kernel mutants of spec Part 2 (m01 to m12, m15 to m17, m21 to m26, m30 to m33)
each fail at least one test here or in tests/test_projects_workflow.py.
"""
import fcntl
import hashlib
import os
import shutil
import threading
from contextlib import contextmanager
from datetime import date
from pathlib import Path

import pytest
import yaml

import brandos.store as st
from brandos import scaffold
from brandos.builder import starter
from brandos.models import (
    MAX_SUBMISSION_FILE_BYTES,
    MAX_SUBMISSION_FILES,
    ExceptionEnd,
    MemoryEntry,
    Patterns,
    Project,
    RuleException,
    StoredReview,
)
from brandos.projects import contracts
from brandos.store import BrandError, Store

PROJECT = Path(__file__).resolve().parent.parent
TODAY = date(2026, 12, 21)
PEOPLE = [
    {"id": "chirag", "name": "Chirag", "role": "founder"},
    {"id": "maya", "name": "Maya", "role": "brand-manager"},
    {"id": "priya", "name": "Priya", "role": "designer", "type": "in-house"},
    {"id": "sam", "name": "Sam", "role": "designer", "type": "freelance", "brands": ["acme"], "projects": ["spring"]},
    {"id": "dana", "name": "Dana", "role": "designer", "type": "in-house"},
]
BRANDS = pytest.mark.parametrize("brand", ["acme", "kids"])   # a main brand and a sub-brand of it


def _tree(folder: Path) -> dict[str, tuple[int, int]]:
    return {p.relative_to(folder).as_posix(): (p.stat().st_mtime_ns, p.stat().st_size)
            for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.name != ".brandos.lock"}


def _bytes(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*"))
            if p.is_file() and not p.is_symlink() and p.name != ".brandos.lock"}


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
    assert _tree(PROJECT / "brands") == before, "a test wrote into the repo"


@pytest.fixture
def repo(tmp_path, monkeypatch) -> tuple[Path, Store]:
    """`brandos init acme`, five people in company.yaml, the starter patterns, and a sub-brand `kids` of acme."""
    root = tmp_path / "acme-brand"
    (root / ".git").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    scaffold.init(root, "acme", "Acme")
    (root / "company.yaml").write_text(yaml.safe_dump({"schema_version": 1, "name": "Acme", "people": PEOPLE}),
                                       encoding="utf-8")
    store = Store(company=root)
    store.start_patterns("acme", starter.starter_patterns(store.core("acme")))
    scaffold.new_brand(store, "kids", "Acme Kids", "acme")
    return root, store


def spring(store: Store, brand: str, project: str = "spring", lead: str = "chirag", team=("priya", "sam")) -> Project:
    record = Project(schema_version=1, id=project, name="Spring campaign", goal="Launch the spring lamp",
                     channels=["instagram"], lead=lead, team=list(team), version=1)
    return store.new_project(brand, record, "chirag", "chirag", "Spring launch")


def work(folder: Path, name: str = "poster.svg", body: str = "#1F5C4A") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg"><rect fill="{body}"/></svg>', encoding="utf-8")
    return path


def review_of(store: Store, brand: str, pattern: str = "social-post", project: str = "spring") -> StoredReview:
    """What a review made now carries: the current basis (lane C fills the findings; the kernel checks the basis)."""
    return StoredReview(basis=store.basis(brand, project), pattern=pattern, passed_code_checks=True)


def submit(store: Store, brand: str, files: list[Path], by: str = "priya", pattern: str = "social-post",
           revise: str | None = None, project: str = "spring", review: StoredReview | None = None):
    review = review or review_of(store, brand, pattern, project)
    if revise:
        return store.revise(brand, project, revise, files, by, review, None, None)
    return store.submit(brand, project, files, pattern, by, review, None, "First go")


def decide(store: Store, brand: str, sid: str, action: str, by: str = "chirag", reason: str = "On brand.",
           project: str = "spring", revision: str | None = None, **kw):
    seen = revision or store.revisions(brand, project, sid)[-1].id
    return store.decide_submission(brand, project, sid, seen, action, by, by, reason, **kw)


def home(root: Path, brand: str, *parts: str) -> Path:
    return root / "brands" / brand / "projects" / "spring" / Path(*parts) if parts else root / "brands" / brand / "projects" / "spring"


def staging_is_empty(root: Path) -> bool:
    tmp = root / ".brandos-tmp"
    return not tmp.exists() or not any(tmp.iterdir())


def append_by_hand(path: Path, entry: dict) -> None:
    """A person (or a clone merge) adds an entry with an editor, keeping what is there."""
    path.write_text(path.read_text(encoding="utf-8") + yaml.safe_dump([entry], sort_keys=False), encoding="utf-8")


def project_patterns(root: Path, brand: str, ids: list[str]) -> None:
    """A person writes the project's own patterns.yaml by hand (FR-P2-03)."""
    social = starter.starter_patterns(Store(company=root).core("acme")).patterns[0]
    patterns = Patterns(schema_version=1, version="0.1", patterns=[social.model_copy(update={"id": i, "name": i}) for i in ids])
    home(root, brand, "patterns.yaml").write_text(yaml.safe_dump(patterns.model_dump()), encoding="utf-8")


# --- projects (FR-P2-01, FR-P2-02, FR-P2-05, ADR-014, ADR-024) ----------------------------------------------------

@BRANDS
def test_a_new_project_is_written_in_the_brands_own_folder_with_its_first_history_entry(repo, brand):
    root, store = repo
    made = spring(store, brand)
    assert store.projects(brand) == ["spring"] and store.project(brand, "spring") == made
    [entry] = store.project_history(brand, "spring")
    assert (entry.version, entry.action, entry.changed, entry.changed_by, entry.reason) == (1, "created", [], "chirag", "Spring launch")
    assert entry.project == made
    assert home(root, brand, "project.yaml").is_file() and home(root, brand, "history.yaml").is_file()
    if brand == "kids":
        assert store.projects("acme") == []   # never the parent's folder (ADR-012)
    assert staging_is_empty(root)


@BRANDS
@pytest.mark.parametrize(("created_by", "lead", "team", "match"), [
    ("priya", "chirag", [], "priya"),          # a designer is outside MANAGE_BY["create-project"]
    ("nobody", "chirag", [], "nobody"),        # the creator is not in company.yaml
    ("chirag", "nobody", [], "nobody"),        # the lead is not in company.yaml
    ("chirag", "chirag", ["priya", "ghost"], "ghost"),
], ids=["designer creator", "unknown creator", "unknown lead", "unknown team member"])
def test_new_project_refuses_who_may_not_create_and_unknown_people(repo, brand, created_by, lead, team, match):
    root, store = repo
    before = _bytes(root / "brands")
    record = Project(schema_version=1, id="spring", name="Spring", lead=lead, team=team, version=1)
    with pytest.raises(BrandError, match=match):
        store.new_project(brand, record, created_by, created_by, "x")
    assert _bytes(root / "brands") == before and store.projects(brand) == []


@BRANDS
def test_new_project_refuses_an_existing_id(repo, brand):
    root, store = repo
    spring(store, brand)
    before = _bytes(root / "brands")
    with pytest.raises(BrandError, match="already exists"):
        spring(store, brand)
    assert _bytes(root / "brands") == before


@BRANDS
def test_new_project_refuses_a_company_without_company_yaml(repo, brand):
    root, store = repo
    (root / "company.yaml").unlink()
    before = _bytes(root / "brands")
    with pytest.raises(BrandError, match="company.yaml"):
        spring(store, brand)
    assert _bytes(root / "brands") == before


@BRANDS
def test_change_project_raises_the_version_by_one_and_appends_the_whole_record(repo, brand):
    root, store = repo
    spring(store, brand)
    history = home(root, brand, "history.yaml")
    before = history.read_bytes()
    changed = store.change_project(brand, "spring", {"due": "2027-04-01", "goal": "Launch the spring lamp"},
                                   "chirag", "chirag", "Later launch")
    assert (changed.version, changed.due) == (2, "2027-04-01")
    assert history.read_bytes().startswith(before)
    last = store.project_history(brand, "spring")[-1]
    assert (last.version, last.action, last.changed, last.changed_by, last.reason) == (2, "changed", ["due"], "chirag", "Later launch")
    assert last.project == changed == store.project(brand, "spring")
    again = store.change_project(brand, "spring", {"team": ["priya"], "status": "paused"}, "chirag", "chirag", "Smaller")
    assert again.version == 3 and store.project_history(brand, "spring")[-1].changed == ["team", "status"]


@BRANDS
def test_change_project_is_for_the_lead_or_a_decider_only(repo, brand):
    """Kills m24 (anyone may change a project). // OQ-P2-09 assumption"""
    root, store = repo
    spring(store, brand)
    spring(store, brand, project="autumn", lead="priya", team=())
    before = _bytes(root / "brands")
    for person in ("priya", "sam", "dana"):   # team designers, a designer outside it
        with pytest.raises(BrandError, match=person):
            store.change_project(brand, "spring", {"status": "paused"}, person, person, "x")
    assert _bytes(root / "brands") == before
    assert store.change_project(brand, "spring", {"status": "paused"}, "maya", "maya", "x").version == 2   # a decider
    assert store.change_project(brand, "autumn", {"status": "done"}, "priya", "priya", "x").version == 2   # the lead


@BRANDS
@pytest.mark.parametrize(("update", "match"), [
    ({"status": "active"}, "nothing changes"),
    ({"goal": "Launch the spring lamp", "lead": "chirag"}, "nothing changes"),
    ({}, "say what"),
    ({"version": 7}, "version"),
    ({"id": "autumn"}, "id"),
    ({"team": ["priya", "ghost"]}, "ghost"),
    ({"due": "2027-01-01", "start": "2027-02-01"}, "due is before start"),
], ids=["same status", "same goal and lead", "empty", "version", "id", "unknown person", "bad dates"])
def test_change_project_refuses_an_update_that_sets_nothing_new_or_a_field_it_may_not_set(repo, brand, update, match):
    root, store = repo
    spring(store, brand)
    before = _bytes(root / "brands")
    with pytest.raises(BrandError, match=match):
        store.change_project(brand, "spring", update, "chirag", "chirag", "x")
    assert _bytes(root / "brands") == before


@BRANDS
def test_a_hand_edited_project_yaml_is_reported_not_trusted(repo, brand, tmp_path):
    """ADR-014: the kernel trusts the last history entry. Store.project returns the file as written, so validate
    (checks.check_project) sees the difference; submissions, the basis and the next change follow the history, and
    the next change rewrites project.yaml from it."""
    root, store = repo
    spring(store, brand)
    store.change_project(brand, "spring", {"status": "paused"}, "chirag", "chirag", "Waiting for stock")
    path = home(root, brand, "project.yaml")
    path.write_text(path.read_text(encoding="utf-8").replace("status: paused", "status: active")
                    .replace("version: 2", "version: 9"), encoding="utf-8")
    assert store.project(brand, "spring").status == "active" != store.project_history(brand, "spring")[-1].project.status
    with pytest.raises(BrandError, match="paused"):
        store.submit(brand, "spring", [work(tmp_path / "a")], "social-post", "priya",
                     StoredReview(basis=store.basis(brand, "spring"), pattern="social-post", passed_code_checks=True))
    assert store.basis(brand, "spring").project_version == 2   # kills B15: the basis reads the history, not the file
    changed = store.change_project(brand, "spring", {"due": "2027-04-01"}, "chirag", "chirag", "Later")
    assert (changed.version, changed.status) == (3, "paused") and store.project(brand, "spring") == changed


def _cut_short_change(monkeypatch, store: Store, brand: str) -> None:
    """change_project appends history.yaml, then the process dies before project.yaml is written (A4, k=5)."""
    real = st._write

    def dying(path, *a, **k):
        if Path(path).name == "project.yaml":
            raise OSError("killed")
        return real(path, *a, **k)

    monkeypatch.setattr(st, "_write", dying)
    with pytest.raises(OSError):
        store.change_project(brand, "spring", {"due": "2027-04-01"}, "chirag", "chirag", "Later launch")
    monkeypatch.undo()
    assert store.project_history(brand, "spring")[-1].project.due == "2027-04-01" != store.project(brand, "spring").due


@BRANDS
def test_retrying_a_change_cut_short_heals_project_yaml_and_says_so(repo, monkeypatch, brand):
    """ADR-014, A4 k=5: the retry finds the change already in the history, rewrites project.yaml from it and says
    so; a second retry is a plain "nothing changes" and writes nothing."""
    root, store = repo
    spring(store, brand)
    _cut_short_change(monkeypatch, store, brand)
    history = home(root, brand, "history.yaml").read_bytes()
    with pytest.raises(BrandError, match="rewritten from it"):
        store.change_project(brand, "spring", {"due": "2027-04-01"}, "chirag", "chirag", "Later launch")
    assert store.project(brand, "spring") == store.project_history(brand, "spring")[-1].project
    assert home(root, brand, "history.yaml").read_bytes() == history   # no second history entry
    before = _bytes(root / "brands")
    with pytest.raises(BrandError, match="nothing changes") as again:
        store.change_project(brand, "spring", {"due": "2027-04-01"}, "chirag", "chirag", "Later launch")
    assert "rewritten" not in str(again.value) and _bytes(root / "brands") == before


@BRANDS
@pytest.mark.parametrize("writer", ["a decision", "an exception", "ending an exception"])
def test_a_project_writer_heals_a_project_yaml_left_behind(repo, tmp_path, monkeypatch, brand, writer):
    """ADR-014: whichever project writer comes next rewrites project.yaml from the history under the lock."""
    root, store = repo
    spring(store, brand)
    submit(store, brand, [work(tmp_path / "a")])
    store.add_exception(brand, "spring", "follow-the-pattern", "chirag", "One", "2026-12-31", None, "chirag", "chirag")
    _cut_short_change(monkeypatch, store, brand)
    {"a decision": lambda: decide(store, brand, "s1", "request-changes", accept_stale=True),
     "an exception": lambda: store.add_exception(brand, "spring", "follow-the-pattern", "chirag", "Two", "2026-12-31",
                                                 None, "chirag", "chirag"),
     "ending an exception": lambda: store.end_exception(brand, "spring", "e1", "chirag", "chirag", "Done")}[writer]()
    assert store.project(brand, "spring") == store.project_history(brand, "spring")[-1].project


# --- readers (ADR-012): a missing, linked or id-mismatched record raises BrandError naming the file --------------

@pytest.fixture
def made(repo, tmp_path):
    """On acme and kids: spring with s1 (r1, r2 after a request for changes, approved: memory), an exception, a project
    patterns file."""
    root, store = repo
    for brand in ("acme", "kids"):
        spring(store, brand)
        project_patterns(root, brand, ["spring-post"])
        submit(store, brand, [work(tmp_path / brand / "a")])
        decide(store, brand, "s1", "request-changes")
        submit(store, brand, [work(tmp_path / brand / "b")], revise="s1")
        decide(store, brand, "s1", "approve")
        store.add_exception(brand, "spring", "follow-the-pattern", "chirag", "Square test", "2026-12-31", None, "chirag",
                            "chirag")
    return root, store


def _link_in_place(path: Path, outside: Path) -> None:
    """Replace a file or folder with a link to an identical copy outside the brand folder."""
    target = outside / f"{path.name}-copy"
    shutil.move(path, target)
    path.symlink_to(target, target_is_directory=target.is_dir())


def _edit(path: Path, old: str, new: str) -> None:
    path.write_text(path.read_text(encoding="utf-8").replace(old, new, 1), encoding="utf-8")


READS = {
    "project": lambda s, b: s.project(b, "spring"),
    "project_history": lambda s, b: s.project_history(b, "spring"),
    "project_patterns": lambda s, b: s.project_patterns(b, "spring"),
    "exception_log": lambda s, b: s.exception_log(b, "spring"),
    "submissions": lambda s, b: s.submissions(b, "spring"),
    "submission": lambda s, b: s.submission(b, "spring", "s1"),
    "revisions": lambda s, b: s.revisions(b, "spring", "s1"),
    "submission_decisions": lambda s, b: s.submission_decisions(b, "spring", "s1"),
    "revision_files": lambda s, b: s.revision_files(b, "spring", "s1", "r1"),
    "file_hashes": lambda s, b: s.file_hashes(b, "spring", "s1", "r1"),
    "memory": lambda s, b: s.memory(b),
    "basis": lambda s, b: s.basis(b, "spring"),
}
BROKEN = [   # (reader, what breaks, the file the error must name)
    ("project", "missing", "spring/project.yaml"), ("project", "linked", "spring/project.yaml"),
    ("project", "id", "spring/project.yaml"),
    ("project_history", "missing", "spring/history.yaml"), ("project_history", "linked", "spring/history.yaml"),
    ("project_history", "id", "spring/history.yaml"),
    ("project_patterns", "linked", "spring/patterns.yaml"),
    ("exception_log", "linked", "spring/exceptions.yaml"),
    ("submissions", "linked", "submissions/s1"), ("submissions", "id", "s1/submission.yaml"),
    ("submission", "missing", "s1/submission.yaml"), ("submission", "linked", "s1/submission.yaml"),
    ("submission", "id", "s1/submission.yaml"),
    ("revisions", "missing", "r1/revision.yaml"), ("revisions", "linked", "s1/r1"), ("revisions", "id", "r1/revision.yaml"),
    ("submission_decisions", "linked", "s1/decisions.yaml"), ("submission_decisions", "id", "s1/decisions.yaml"),
    ("revision_files", "linked", "r1/poster.svg"), ("file_hashes", "linked", "r1/poster.svg"),
    ("memory", "linked", "memory/index.yaml"),
    ("basis", "linked", "spring/patterns.yaml"), ("basis", "missing", "spring/history.yaml"),
    *[(name, "linked project", "projects/spring") for name in READS if name != "memory"],
]
BROKEN += [(reader, "linked inside", names) for reader, how, names in BROKEN if how == "linked"]   # never followed


def _break(root: Path, brand: str, reader: str, how: str, outside: Path) -> None:
    spring_dir = home(root, brand)
    s1 = spring_dir / "submissions" / "s1"
    target = {
        "project": spring_dir / "project.yaml", "project_history": spring_dir / "history.yaml",
        "basis": spring_dir / ("history.yaml" if how == "missing" else "patterns.yaml"),
        "project_patterns": spring_dir / "patterns.yaml", "exception_log": spring_dir / "exceptions.yaml",
        "submissions": s1 if how == "linked" else s1 / "submission.yaml", "submission": s1 / "submission.yaml",
        "revisions": s1 / "r1" if how == "linked" else s1 / "r1" / "revision.yaml",
        "submission_decisions": s1 / "decisions.yaml", "revision_files": s1 / "r1" / "poster.svg",
        "file_hashes": s1 / "r1" / "poster.svg", "memory": root / "brands" / brand / "memory" / "index.yaml",
    }[reader]
    if how == "linked project":
        _link_in_place(spring_dir, outside)
    elif how == "missing":
        target.unlink()
    elif how == "linked":
        _link_in_place(target, outside)
    elif how == "linked inside":   # the copy sits inside the brand folder: only the link check refuses it
        held = root / "brands" / brand / "held"
        held.mkdir(exist_ok=True)
        _link_in_place(target, held)
    elif reader == "project":
        _edit(target, "id: spring", "id: autumn")
    elif reader == "project_history":
        target.write_text(target.read_text(encoding="utf-8").replace("id: spring", "id: autumn"), encoding="utf-8")
    elif reader in ("submissions", "submission"):
        _edit(target, "id: s1", "id: s2")
    elif reader == "revisions":
        _edit(target, "id: r1", "id: r2")
    elif reader == "submission_decisions":
        target.write_text(target.read_text(encoding="utf-8").replace("submission: s1", "submission: s2"), encoding="utf-8")


@BRANDS
@pytest.mark.parametrize(("reader", "how", "names"), BROKEN, ids=[f"{r}-{h}" for r, h, _ in BROKEN])
def test_every_reader_on_a_missing_linked_or_mismatched_record_names_the_file(made, tmp_path, brand, reader, how, names):
    root, store = made
    READS[reader](store, brand)   # reads cleanly first
    outside = tmp_path / "outside"
    outside.mkdir()
    _break(root, brand, reader, how, outside)
    with pytest.raises(BrandError) as e:
        READS[reader](store, brand)
    assert names in str(e.value)


@BRANDS
def test_optional_records_read_as_empty_and_a_missing_file_hashes_as_none(repo, brand, tmp_path):
    root, store = repo
    spring(store, brand)
    assert (store.project_patterns(brand, "spring"), store.exception_log(brand, "spring")) == (None, [])
    assert (store.submissions(brand, "spring"), store.memory(brand)) == ([], [])
    submit(store, brand, [work(tmp_path / "a")])
    assert store.submission_decisions(brand, "spring", "s1") == []
    home(root, brand, "submissions", "s1", "r1", "poster.svg").unlink()
    assert store.file_hashes(brand, "spring", "s1", "r1") == {"poster.svg": None}


@BRANDS
def test_memory_and_the_exception_log_return_every_entry_duplicates_included(made, brand):
    """ADR-015: a clone merge's second entry never stops a read (kills m21: a duplicate raises)."""
    root, store = made
    memory = root / "brands" / brand / "memory" / "index.yaml"
    first = yaml.safe_load(memory.read_text(encoding="utf-8"))["entries"][0]
    append_by_hand(memory, dict(first, reason="Other clone"))
    exceptions = home(root, brand, "exceptions.yaml")
    e1 = yaml.safe_load(exceptions.read_text(encoding="utf-8"))["entries"][0]
    append_by_hand(exceptions, dict(e1, reason="Other clone", until="2027-03-01"))
    append_by_hand(exceptions, {"kind": "end", "exception": "e9", "ended_by": "chirag", "login": "chirag",
                                "reason": "Merged", "date": "2026-12-21T10:00:00+00:00"})
    assert [e.reason for e in store.memory(brand)] == ["On brand.", "Other clone"]
    log = store.exception_log(brand, "spring")
    assert [type(e) for e in log] == [RuleException, RuleException, ExceptionEnd] and [e.reason for e in log[:2]] == [
        "Square test", "Other clone"]


# --- submit and revise: refusals (FR-P2-06, FR-P2-07, FR-P2-09, ADR-016, OQ-P2-10) --------------------------------

def _swap_on_open(monkeypatch, target: Path, replacement: Path) -> None:
    """Between the store's lstat and its open, another file takes the path (once)."""
    real, done = os.open, []

    def swapping(path, flags, *a, **k):
        if not done and Path(path) == target:
            done.append(True)
            os.replace(replacement, target)
        return real(path, flags, *a, **k)

    monkeypatch.setattr(os, "open", swapping)


def _refused_case(case: str, store: Store, brand: str, tmp: Path, monkeypatch) -> tuple[list[Path], StoredReview | None]:
    """The files to submit for one refusal, with a review when the case needs a particular one."""
    good = work(tmp / "in")
    if case == "symlinked file":
        (tmp / "in" / "link.svg").symlink_to(good)
        return [tmp / "in" / "link.svg"], None
    if case == "file under a symlinked folder":
        (tmp / "linked").symlink_to(tmp / "in", target_is_directory=True)
        return [tmp / "linked" / "poster.svg"], None
    if case == "hard link":
        os.link(good, tmp / "in" / "hard.svg")
        return [tmp / "in" / "hard.svg"], None
    if case == "fifo":
        os.mkfifo(tmp / "in" / "pipe.svg")
        return [tmp / "in" / "pipe.svg"], None
    if case == "device":
        return [Path("/dev/null")], None
    if case == "folder":
        (tmp / "in" / "art.svg").mkdir()
        return [tmp / "in" / "art.svg"], None
    if case == "swapped between lstat and open":
        _swap_on_open(monkeypatch, good, work(tmp / "other", "poster.svg", "#000000"))
        return [good], None
    if case == "one byte over 25 MB":
        with (tmp / "in" / "big.png").open("wb") as f:
            f.truncate(MAX_SUBMISSION_FILE_BYTES + 1)
        return [tmp / "in" / "big.png"], None
    if case == "21 files":
        return [work(tmp / "many", f"p{n}.svg") for n in range(MAX_SUBMISSION_FILES + 1)], None
    if case == "bad extension":
        return [work(tmp / "in", "notes.txt")], None
    if case == "upper-case extension":
        return [work(tmp / "in", "poster.SVG")], None
    if case == "case-duplicate names":
        return [good, work(tmp / "other", "Poster.svg")], None
    if case == "no file":
        return [], None
    if case == "review of another pattern":
        return [good], review_of(store, brand, "website-hero")
    if case == "review against an older basis":
        old = review_of(store, brand)
        store.change_project(brand, "spring", {"due": "2027-04-01"}, "chirag", "chirag", "Later launch")
        return [good], old
    if case in ("review against an older rule set", "review from another brandos version"):
        field, value = ("rules_sha256", "0" * 64) if "rule" in case else ("brandos_version", "0.0.1")
        review = review_of(store, brand)
        return [good], review.model_copy(update={"basis": review.basis.model_copy(update={field: value})})
    if case in ("paused project", "done project"):
        store.change_project(brand, "spring", {"status": case.split()[0]}, "chirag", "chirag", "Hold")
        return [good], None
    raise AssertionError(case)


def _within(seconds: float, call):
    """call() in a daemon thread: its result or its exception, or a failure when it has not returned in time."""
    out: dict = {}

    def run():
        try:
            out["value"] = call()
        except BaseException as e:  # noqa: BLE001 - raised again below
            out["error"] = e

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    worker.join(seconds)
    assert not worker.is_alive(), f"did not return within {seconds} s"
    if "error" in out:
        raise out["error"]
    return out["value"]


REFUSALS = {   # case: what the refusal says
    "symlinked file": "link", "file under a symlinked folder": "link", "hard link": "hard link",
    "fifo": "not a regular file", "device": "not a regular file", "folder": "folder",
    "swapped between lstat and open": "changed while", "one byte over 25 MB": "larger than", "21 files": "at most 20",
    "bad extension": "must end in", "upper-case extension": "must end in", "case-duplicate names": "same name",
    "no file": "at least one", "review of another pattern": "review is of pattern 'website-hero'",
    "review against an older basis": "older", "paused project": "paused", "done project": "done",
    "review against an older rule set": "rules_sha256", "review from another brandos version": "brandos_version",
}
NEVER_OPENED = {"symlinked file", "file under a symlinked folder", "hard link", "fifo", "device", "folder",
                "one byte over 25 MB"}   # refused on lstat (ADR-016 steps 1 and 2), before any open


@BRANDS
@pytest.mark.parametrize("mode", ["submit", "revise"])
@pytest.mark.parametrize("case", REFUSALS)
def test_submit_and_revise_refuse_and_leave_nothing_behind(repo, tmp_path, monkeypatch, brand, mode, case):
    """ADR-016 and FR-P2-07: each refusal leaves brands/ byte-identical and .brandos-tmp/ empty. Kills m04 (no basis
    check), m05 (no pattern check), m09 (paused accepts), m22 (hard link followed), m25 (revise skips the review
    check)."""
    root, store = repo
    spring(store, brand)
    submit(store, brand, [work(tmp_path / "first")])   # s1, open: what revise adds to
    files, review = _refused_case(case, store, brand, tmp_path / "case", monkeypatch)
    opened, real_open = [], os.open
    if case in NEVER_OPENED:
        monkeypatch.setattr(os, "open", lambda path, *a, **k: (opened.append(Path(path)), real_open(path, *a, **k))[1])
    before = _bytes(root / "brands")
    with pytest.raises(BrandError, match=REFUSALS[case]):   # a FIFO opened by mistake blocks: return within 1 s
        _within(1.0 if case == "fifo" else 60.0, lambda: submit(store, brand, files, revise="s1" if mode == "revise" else None,
                                                                review=review))
    monkeypatch.undo()
    assert not set(opened) & set(files)
    assert _bytes(root / "brands") == before
    assert staging_is_empty(root)
    assert [s.id for s in store.submissions(brand, "spring")] == ["s1"]
    assert [r.id for r in store.revisions(brand, "spring", "s1")] == ["r1"]


@BRANDS
@pytest.mark.parametrize(("person", "match"), [("maya", "maya"), ("dana", "dana"), ("nobody", "nobody")])
def test_only_the_lead_or_the_team_may_submit_or_revise(repo, tmp_path, brand, person, match):
    """Kills m16 (anyone in company.yaml may submit)."""
    root, store = repo
    spring(store, brand)
    submit(store, brand, [work(tmp_path / "a")])
    before = _bytes(root / "brands")
    for revise in (None, "s1"):
        with pytest.raises(BrandError, match=match):
            submit(store, brand, [work(tmp_path / "b")], by=person, revise=revise)
    assert _bytes(root / "brands") == before
    assert submit(store, brand, [work(tmp_path / "c")], by="chirag")[0].id == "s2"   # the lead


@BRANDS
def test_a_pattern_the_project_does_not_see_is_refused(repo, tmp_path, brand):
    root, store = repo
    spring(store, brand)
    project_patterns(root, brand, ["social-post"])   # a project pattern named like a brand pattern
    with pytest.raises(BrandError, match="social-post"):
        submit(store, brand, [work(tmp_path / "a")])
    project_patterns(root, brand, ["spring-post"])
    with pytest.raises(BrandError, match="no pattern 'nope'"):
        submit(store, brand, [work(tmp_path / "a")], pattern="nope")


# --- submit and revise: what is written (FR-P2-06 to FR-P2-08, ADR-015, ADR-016) ---------------------------------

@BRANDS
def test_submit_records_the_sha256_of_the_stored_bytes(repo, tmp_path, brand):
    root, store = repo
    spring(store, brand)
    source = work(tmp_path / "in")
    sub, rev = submit(store, brand, [source])
    stored = home(root, brand, "submissions", "s1", "r1", "poster.svg").read_bytes()
    assert stored == source.read_bytes()
    [kept] = rev.files
    assert (kept.name, kept.sha256, kept.bytes) == ("poster.svg", hashlib.sha256(stored).hexdigest(), len(stored))
    assert store.file_hashes(brand, "spring", "s1", "r1") == {"poster.svg": kept.sha256}
    assert (sub.id, sub.brand, sub.project, sub.pattern, sub.submitted_by) == ("s1", brand, "spring", "social-post", "priya")
    assert store.submission(brand, "spring", "s1") == sub and store.revisions(brand, "spring", "s1") == [rev]
    assert rev.review.basis == store.basis(brand, "spring") and rev.review.basis.lineage[0].id == brand


def _grow_on_open(monkeypatch, target: Path, size: int | None = None, extra: bytes = b"") -> None:
    """The file grows after the store's lstat, just before its open (once)."""
    real, done = os.open, []

    def growing(path, flags, *a, **k):
        if not done and Path(path) == target:
            done.append(True)
            if size is not None:
                os.truncate(target, size)
            with open(target, "ab") as f:
                f.write(extra)
        return real(path, flags, *a, **k)

    monkeypatch.setattr(os, "open", growing)


@BRANDS
def test_a_file_that_grows_past_the_limit_while_read_is_refused_never_cut(repo, tmp_path, monkeypatch, brand):
    """Kills m06 (read stops at the limit and keeps a cut file): lstat saw a small file, the read finds more."""
    root, store = repo
    spring(store, brand)
    source = work(tmp_path / "in", "big.png")
    _grow_on_open(monkeypatch, source, size=MAX_SUBMISSION_FILE_BYTES + 10)
    before = _bytes(root / "brands")
    with pytest.raises(BrandError, match="never cut"):
        submit(store, brand, [source])
    monkeypatch.undo()
    assert _bytes(root / "brands") == before and staging_is_empty(root)


@BRANDS
def test_a_file_that_grows_within_the_limit_is_hashed_as_kept(repo, tmp_path, monkeypatch, brand):
    root, store = repo
    spring(store, brand)
    source = work(tmp_path / "in")
    _grow_on_open(monkeypatch, source, extra=b"<!-- later -->")
    _, rev = submit(store, brand, [source])
    stored = home(root, brand, "submissions", "s1", "r1", "poster.svg").read_bytes()
    assert stored.endswith(b"<!-- later -->") and rev.files[0].sha256 == hashlib.sha256(stored).hexdigest()


@BRANDS
def test_staging_is_under_the_company_root_and_each_publish_is_one_rename(repo, tmp_path, monkeypatch, brand):
    """Kills m23 (staging inside the record tree): every staged folder sits in <company root>/.brandos-tmp/ and
    becomes s<n>/ or r<k>/ by one directory rename; nothing is copied under brands/ first."""
    root, store = repo
    spring(store, brand)
    moved, seen_staged = [], []
    for name in ("rename", "replace"):
        real = getattr(os, name)

        def spy(src, dst, *a, _real=real, **k):
            if Path(src).is_dir():
                moved.append((Path(src).resolve(), Path(dst).resolve()))
                seen_staged.extend(p.name for p in Path(src).rglob("*"))
            return _real(src, dst, *a, **k)

        monkeypatch.setattr(os, name, spy)
    submit(store, brand, [work(tmp_path / "a")])
    submit(store, brand, [work(tmp_path / "b", "story.png")], revise="s1")
    monkeypatch.undo()
    staging = (root / ".brandos-tmp").resolve()
    assert [dst for _, dst in moved] == [home(root, brand, "submissions", "s1").resolve(),
                                        home(root, brand, "submissions", "s1", "r2").resolve()]
    assert all(src.parent == staging for src, _ in moved)
    assert sorted(seen_staged) == sorted(["submission.yaml", "r1", "poster.svg", "revision.yaml",
                                          "story.png", "revision.yaml"])
    assert staging_is_empty(root)


@BRANDS
def test_a_parent_folder_swapped_after_the_realpath_check_is_refused(repo, tmp_path, monkeypatch, brand):
    """OQ-P2-12, A1: between the realpath check and the lstat a folder above the file becomes a link to another
    folder; O_NOFOLLOW guards only the file itself, so the store checks the path of the file it opened."""
    root, store = repo
    spring(store, brand)
    inside = work(tmp_path / "work").parent
    secret = work(tmp_path / "secret", body="#SECRET").parent
    review = review_of(store, brand)
    real, swapped = os.lstat, []

    def lstat(path, *a, **k):
        if not swapped and Path(path) == inside / "poster.svg":
            swapped.append(True)
            os.rename(inside, tmp_path / "work-old")
            os.symlink(secret, inside)
        return real(path, *a, **k)

    monkeypatch.setattr(os, "lstat", lstat)
    before = _bytes(root / "brands")
    with pytest.raises(BrandError, match="a folder above it changed"):
        store.submit(brand, "spring", [inside / "poster.svg"], "social-post", "priya", review)
    monkeypatch.undo()
    assert swapped and _bytes(root / "brands") == before and staging_is_empty(root)


@BRANDS
def test_a_system_that_cannot_name_the_opened_file_refuses(repo, tmp_path, monkeypatch, brand):
    """OQ-P2-12: with neither /proc/self/fd nor F_GETPATH the parent-folder check cannot be made, so it fails closed."""
    root, store = repo
    spring(store, brand)
    real = os.readlink
    monkeypatch.setattr(os, "readlink", lambda p, *a, **k: (_ for _ in ()).throw(FileNotFoundError(p))
                        if str(p).startswith("/proc/self/fd/") else real(p, *a, **k))
    monkeypatch.delattr(st.fcntl, "F_GETPATH", raising=False)
    before = _bytes(root / "brands")
    with pytest.raises(BrandError, match="cannot tell which file was opened"):
        submit(store, brand, [work(tmp_path / "a")])
    assert _bytes(root / "brands") == before and staging_is_empty(root)


@BRANDS
def test_a_staging_path_that_is_a_file_is_refused_with_a_fix(repo, tmp_path, brand):
    """A7: a regular file where .brandos-tmp/ belongs is a BrandError saying what to do, not an OSError."""
    root, store = repo
    spring(store, brand)
    shutil.rmtree(root / ".brandos-tmp")   # made empty by new_project
    (root / ".brandos-tmp").write_text("notes", encoding="utf-8")
    before = _bytes(root / "brands")
    with pytest.raises(BrandError, match="is a file.*move or delete the file"):
        submit(store, brand, [work(tmp_path / "a")])
    assert _bytes(root / "brands") == before and (root / ".brandos-tmp").read_text(encoding="utf-8") == "notes"


@BRANDS
def test_ids_s1_to_s11_follow_by_number(repo, tmp_path, brand):
    """ADR-015. Kills m07 (lexical ids: after s10 the largest is "s9", so the eleventh would clash with s10)."""
    _, store = repo
    spring(store, brand)
    for n in range(1, 12):
        assert submit(store, brand, [work(tmp_path / f"w{n}")])[0].id == f"s{n}"
    assert [s.id for s in store.submissions(brand, "spring")] == [f"s{n}" for n in range(1, 12)]


@BRANDS
def test_revisions_follow_by_number_and_never_touch_an_earlier_one(repo, tmp_path, brand):
    root, store = repo
    spring(store, brand)
    submit(store, brand, [work(tmp_path / "a")])
    r1 = _bytes(home(root, brand, "submissions", "s1", "r1"))
    for k in range(2, 12):
        assert submit(store, brand, [work(tmp_path / f"r{k}")], revise="s1").id == f"r{k}"
    assert [r.id for r in store.revisions(brand, "spring", "s1")] == [f"r{k}" for k in range(1, 12)]
    assert _bytes(home(root, brand, "submissions", "s1", "r1")) == r1


@BRANDS
def test_the_lock_is_not_held_while_files_are_copied(repo, tmp_path, monkeypatch, brand):
    """ADR-016: a decision on the same brand completes while a submission's copy is paused."""
    _, store = repo
    spring(store, brand)
    submit(store, brand, [work(tmp_path / "a")])
    slow = work(tmp_path / "slow")
    copying, release, done = threading.Event(), threading.Event(), {}
    real = os.open

    def paused(path, flags, *a, **k):
        if Path(path) == slow:
            copying.set()
            release.wait(10)
        return real(path, flags, *a, **k)

    monkeypatch.setattr(os, "open", paused)
    review = review_of(store, brand)

    def submitting():
        try:
            done["submit"] = Store(company=store.company_root).submit(brand, "spring", [slow], "social-post", "sam",
                                                                       review)
        except Exception as e:  # noqa: BLE001 - reported below
            done["submit"] = e

    worker = threading.Thread(target=submitting)
    worker.start()
    try:
        assert copying.wait(10), "the copy never started"
        deciding = threading.Thread(target=lambda: done.setdefault("decision", decide(store, brand, "s1", "approve")))
        deciding.start()
        deciding.join(5)
        assert not deciding.is_alive(), "the decision waited for the copy: the lock was held while copying"
        assert done["decision"].outcome == "approved"
    finally:
        release.set()
        worker.join(10)
    assert done["submit"][0].id == "s2"


def _during_copy(monkeypatch, source: Path, act) -> None:
    """Run act() once, when the store opens `source` to copy it: after the first checks, before the lock. act() takes
    the brand lock, so a store that copied under the lock would deadlock here: the bound turns that into a failure."""
    real, fired = os.open, []

    def opening(path, flags, *a, **k):
        if not fired and Path(path) == source:
            fired.append(True)
            _within(10.0, act)
        return real(path, flags, *a, **k)

    monkeypatch.setattr(os, "open", opening)


@BRANDS
def test_submit_checks_again_under_the_lock(repo, tmp_path, monkeypatch, brand):
    """ADR-016, B12: the project is paused while the files are copied; the check under the lock refuses."""
    root, store = repo
    spring(store, brand)
    source = work(tmp_path / "a")
    review = review_of(store, brand)
    _during_copy(monkeypatch, source, lambda: Store(company=root).change_project(
        brand, "spring", {"status": "paused"}, "chirag", "chirag", "Hold"))
    with pytest.raises(BrandError, match="paused"):
        store.submit(brand, "spring", [source], "social-post", "priya", review)
    monkeypatch.undo()
    assert store.submissions(brand, "spring") == [] and staging_is_empty(root)


@BRANDS
def test_revise_checks_again_under_the_lock(repo, tmp_path, monkeypatch, brand):
    """ADR-016, B13, A12: the submission is approved while the revision's files are copied; no r2 is added."""
    root, store = repo
    spring(store, brand)
    submit(store, brand, [work(tmp_path / "a")])
    source = work(tmp_path / "b")
    review = review_of(store, brand)
    _during_copy(monkeypatch, source, lambda: Store(company=root).decide_submission(
        brand, "spring", "s1", "r1", "approve", "chirag", "chirag", "Good"))
    with pytest.raises(BrandError, match="approved"):
        store.revise(brand, "spring", "s1", [source], "priya", review)
    monkeypatch.undo()
    assert [r.id for r in store.revisions(brand, "spring", "s1")] == ["r1"] and staging_is_empty(root)


# --- decisions (FR-P2-11 to FR-P2-13, FR-P2-15, ADR-014, ADR-017, ADR-018) ----------------------------------------

@BRANDS
def test_a_decision_waits_for_the_brand_lock(repo, tmp_path, brand):
    """Kills m08 (a decision without the lock): while another writer holds the brand lock, nothing is decided."""
    root, store = repo
    spring(store, brand)
    submit(store, brand, [work(tmp_path / "a")])
    result = {}
    with open(store.folder(brand) / ".brandos.lock", "a") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        worker = threading.Thread(target=lambda: result.setdefault("d", decide(store, brand, "s1", "approve")))
        worker.start()
        worker.join(0.5)
        assert worker.is_alive() and store.submission_decisions(brand, "spring", "s1") == []
        fcntl.flock(held, fcntl.LOCK_UN)
    worker.join(10)
    assert result["d"].outcome == "approved"


@BRANDS
def test_only_the_latest_revision_is_decided(repo, tmp_path, brand):
    """ADR-017, sequence B. Kills m17 (no revision check), m15 (the decision lands on r1) and B11 (a path to another
    submission is read as this one's revision)."""
    root, store = repo
    spring(store, brand)
    submit(store, brand, [work(tmp_path / "a")])
    decide(store, brand, "s1", "request-changes")
    submit(store, brand, [work(tmp_path / "b")], revise="s1")
    before = _bytes(root / "brands")
    for seen in ("r1", f"{brand}/spring/s1/r1", "r9", "s1/r2", f"{brand}/autumn/s1/r2", f"{brand}/spring/s2/r2"):
        with pytest.raises(BrandError):
            decide(store, brand, "s1", "approve", revision=seen)
    with pytest.raises(BrandError, match="r2"):
        decide(store, brand, "s1", "approve", revision="r1")
    assert _bytes(root / "brands") == before
    d = decide(store, brand, "s1", "approve", revision=f"{brand}/spring/s1/r2")
    assert (d.revision, store.memory(brand)[0].revision) == ("r2", "r2")


@BRANDS
@pytest.mark.parametrize(("makers", "decider"), [
    (["chirag"], "chirag"), (["priya", "chirag"], "chirag"), (["priya", "chirag", "priya"], "chirag"),
], ids=["submitter", "latest revision", "middle revision"])
def test_a_decider_who_made_any_revision_is_refused(repo, tmp_path, brand, makers, decider):
    """Sequences A and m26. Kills m12 and m26 in the real kernel."""
    root, store = repo
    spring(store, brand)
    submit(store, brand, [work(tmp_path / "r1")], by=makers[0])
    for k, by in enumerate(makers[1:], 2):
        decide(store, brand, "s1", "request-changes", by="maya")
        submit(store, brand, [work(tmp_path / f"r{k}")], by=by, revise="s1")
    before = _bytes(root / "brands")
    for action in contracts.DECIDING_ACTIONS:
        with pytest.raises(BrandError, match="own work"):
            decide(store, brand, "s1", action, by=decider)
    assert _bytes(root / "brands") == before
    assert decide(store, brand, "s1", "approve", by="maya").outcome == "approved"


@BRANDS
def test_a_designer_who_leads_the_project_may_not_decide(repo, tmp_path, brand):
    """B10: leading a project does not make a designer a decider."""
    root, store = repo
    spring(store, brand, project="autumn", lead="priya", team=["sam"])
    submit(store, brand, [work(tmp_path / "a")], by="sam", project="autumn")
    before = _bytes(root / "brands")
    for action in contracts.DECIDING_ACTIONS:
        with pytest.raises(BrandError, match="deciders"):
            decide(store, brand, "s1", action, by="priya", project="autumn")
    assert _bytes(root / "brands") == before


@BRANDS
def test_a_revision_added_between_the_look_and_the_lock_is_not_decided(repo, tmp_path, monkeypatch, brand):
    """ADR-017, A11: the person saw r2; an agent adds r3 just before the decision takes the lock."""
    root, store = repo
    spring(store, brand)
    submit(store, brand, [work(tmp_path / "a")])
    decide(store, brand, "s1", "request-changes", by="maya")
    submit(store, brand, [work(tmp_path / "b")], revise="s1")
    review = review_of(store, brand)
    real, fired = st._locked, []

    @contextmanager
    def racing(folder):
        if not fired:
            fired.append(True)
            Store(company=root).revise(brand, "spring", "s1", [work(tmp_path / "c")], "priya", review)
        with real(folder):
            yield

    monkeypatch.setattr(st, "_locked", racing)
    with pytest.raises(BrandError, match="not the latest"):
        decide(store, brand, "s1", "approve", revision=f"{brand}/spring/s1/r2")
    monkeypatch.undo()
    assert [d.outcome for d in store.submission_decisions(brand, "spring", "s1")] == ["changes-requested"]
    assert store.memory(brand) == []


@BRANDS
def test_a_lead_edited_into_project_yaml_by_hand_may_not_withdraw(repo, tmp_path, brand):
    """ADR-014, B04: decisions read the project from its history; a hand edit naming another lead counts for nothing."""
    root, store = repo
    spring(store, brand)
    submit(store, brand, [work(tmp_path / "a")])
    path = home(root, brand, "project.yaml")
    path.write_text(path.read_text(encoding="utf-8").replace("lead: chirag", "lead: dana"), encoding="utf-8")
    before = _bytes(root / "brands")
    with pytest.raises(BrandError, match="withdraw"):
        decide(store, brand, "s1", "withdraw", by="dana")
    assert _bytes(root / "brands") == before
    assert decide(store, brand, "s1", "withdraw", by="chirag").outcome == "withdrawn"
    assert store.project(brand, "spring").lead == "chirag"   # and the writer put project.yaml back


@BRANDS
def test_a_decision_records_the_deciders_role_and_the_reason_word_for_word(repo, tmp_path, brand):
    """Kills m33 (no decider_role)."""
    _, store = repo
    spring(store, brand)
    _, rev = submit(store, brand, [work(tmp_path / "a")])
    d = decide(store, brand, "s1", "request-changes", by="maya", reason="Larger headline.\nKeep the mark.",
               feedback="64 px at least")
    assert (d.decider_role, d.decided_by, d.login, d.reason, d.feedback) == (
        "brand-manager", "maya", "maya", "Larger headline.\nKeep the mark.", "64 px at least")
    assert d.reviewed == rev.review.basis and d.current is None
    assert store.submission_decisions(brand, "spring", "s1") == [d]


@BRANDS
def test_withdraw_is_for_the_submitter_or_the_lead(repo, tmp_path, brand):
    """Kills m01 (any team member) and m30 (any decider) in the real kernel."""
    root, store = repo
    spring(store, brand)
    submit(store, brand, [work(tmp_path / "a")], by="sam")
    submit(store, brand, [work(tmp_path / "b")], by="sam")
    before = _bytes(root / "brands")
    for other in ("priya", "maya", "dana"):
        with pytest.raises(BrandError, match="withdraw"):
            decide(store, brand, "s1", "withdraw", by=other)
    assert _bytes(root / "brands") == before
    assert decide(store, brand, "s1", "withdraw", by="sam").outcome == "withdrawn"
    assert decide(store, brand, "s2", "withdraw", by="chirag").decider_role == "founder"
    assert store.memory(brand) == []   # a withdrawal is not a final decision on the work


@BRANDS
@pytest.mark.parametrize(("state", "action"), [(s, a) for s in contracts.STATES for a in contracts.ACTIONS
                                               if (s, a) not in contracts.TRANSITIONS])
def test_every_pair_outside_the_table_is_refused_before_any_byte_changes(repo, tmp_path, brand, state, action):
    root, store = repo
    spring(store, brand)
    submit(store, brand, [work(tmp_path / "a")])
    for step in {"open": [], "changes-requested": ["request-changes"], "approved": ["approve"],
                 "rejected": ["reject"], "withdrawn": ["withdraw"]}[state]:
        decide(store, brand, "s1", step, by="priya" if step == "withdraw" else "chirag")
    before = _bytes(root / "brands")
    with pytest.raises(BrandError):
        if action == "revise":
            submit(store, brand, [work(tmp_path / "x")], revise="s1")
        else:
            decide(store, brand, "s1", action, by="priya" if action == "withdraw" else "chirag")
    assert _bytes(root / "brands") == before and staging_is_empty(root)


@BRANDS
def test_decide_takes_no_revise_and_feedback_only_with_request_changes(repo, tmp_path, brand):
    root, store = repo
    spring(store, brand)
    submit(store, brand, [work(tmp_path / "a")])
    before = _bytes(root / "brands")
    with pytest.raises(BrandError, match="not a decision"):
        decide(store, brand, "s1", "revise")
    with pytest.raises(BrandError, match="feedback"):
        decide(store, brand, "s1", "approve", feedback="More contrast")
    assert _bytes(root / "brands") == before


@BRANDS
def test_a_stale_decision_is_refused_unless_accepted_and_memory_keeps_the_reviewed_basis(repo, tmp_path, brand):
    """FR-P2-13. Kills m03 (reject skips the check) and m10 (memory records today's basis)."""
    root, store = repo
    spring(store, brand)
    _, rev = submit(store, brand, [work(tmp_path / "a")])
    store.change_project(brand, "spring", {"due": "2027-04-01"}, "chirag", "chirag", "Later launch")
    before = _bytes(root / "brands")
    for action in contracts.DECIDING_ACTIONS:
        with pytest.raises(BrandError, match="project_version"):
            decide(store, brand, "s1", action)
    assert _bytes(root / "brands") == before
    d = decide(store, brand, "s1", "approve", accept_stale=True)
    assert d.reviewed == rev.review.basis and d.current == store.basis(brand, "spring") and d.current.project_version == 2
    [entry] = store.memory(brand)
    assert entry.basis == rev.review.basis != d.current


@BRANDS
def test_a_changed_project_patterns_file_makes_a_decision_stale(repo, tmp_path, brand):
    """Kills m02 in the kernel: a hand edit of the project's patterns.yaml (same version) is caught by its hash."""
    root, store = repo
    spring(store, brand)
    project_patterns(root, brand, ["spring-post"])
    submit(store, brand, [work(tmp_path / "a")])
    project_patterns(root, brand, ["spring-post", "spring-story"])
    with pytest.raises(BrandError, match="project_patterns"):
        decide(store, brand, "s1", "approve")
    assert decide(store, brand, "s1", "withdraw", by="priya").current.project_patterns is not None  # judges nothing


@BRANDS
def test_a_decision_is_appended_before_its_memory_entry_which_names_the_pattern_source(repo, tmp_path, monkeypatch, brand):
    """ADR-014 order, ADR-019 pattern_source: a brand pattern and a project pattern."""
    root, store = repo
    spring(store, brand)
    project_patterns(root, brand, ["spring-post"])
    submit(store, brand, [work(tmp_path / "a")])
    submit(store, brand, [work(tmp_path / "b")], pattern="spring-post")
    order, real = [], st._append_entry

    def spy(path, model, entry):
        order.append(Path(path).relative_to(root / "brands" / brand).as_posix())
        return real(path, model, entry)

    monkeypatch.setattr(st, "_append_entry", spy)
    decide(store, brand, "s1", "approve", reason="Brand look")
    decide(store, brand, "s2", "reject", reason="Too busy")
    assert order == ["projects/spring/submissions/s1/decisions.yaml", "memory/index.yaml",
                     "projects/spring/submissions/s2/decisions.yaml", "memory/index.yaml"]
    entries = store.memory(brand)
    assert [(e.submission, e.pattern, e.pattern_source, e.outcome, e.reason) for e in entries] == [
        ("s1", "social-post", "brand", "approved", "Brand look"), ("s2", "spring-post", "project", "rejected", "Too busy")]
    rev = store.revisions(brand, "spring", "s1")[0]
    assert (entries[0].files, entries[0].submitted_by, entries[0].decided_by) == (rev.files, "priya", "chirag")
    if brand == "kids":
        assert store.memory("acme") == []   # a sub-brand keeps its own memory (ADR-019)


@BRANDS
def test_a_decision_cut_short_before_its_memory_entry_is_repaired_by_the_next(repo, tmp_path, monkeypatch, brand):
    """ADR-014: the crash falls between the two appends; the next decision appends the missing entry, once."""
    _, store = repo
    spring(store, brand)
    submit(store, brand, [work(tmp_path / "a")])
    submit(store, brand, [work(tmp_path / "b")])
    real, crashed = st._append_entry, []

    def crash_once(path, model, entry):
        if Path(path).name == "index.yaml" and not crashed:
            crashed.append(True)
            raise OSError("killed")
        return real(path, model, entry)

    monkeypatch.setattr(st, "_append_entry", crash_once)
    with pytest.raises(OSError):
        decide(store, brand, "s1", "approve", reason="First")
    assert store.submission_decisions(brand, "spring", "s1")[-1].outcome == "approved" and store.memory(brand) == []
    decide(store, brand, "s2", "reject", reason="Second")
    assert [(e.submission, e.outcome, e.reason) for e in store.memory(brand)] == [
        ("s1", "approved", "First"), ("s2", "rejected", "Second")]
    submit(store, brand, [work(tmp_path / "c")])
    decide(store, brand, "s3", "approve")
    assert [e.submission for e in store.memory(brand)] == ["s1", "s2", "s3"]   # repaired once, never twice


APPROVED_BY_HAND = {"outcome": "approved"}
HAND_WRITTEN = {   # id: (the entries written into s1/decisions.yaml, whether the repair puts s1 in memory)
    "valid": ([{"decided_by": "maya", "decider_role": "brand-manager"}], True),
    "own work by a decider": ([{"decided_by": "chirag", "decider_role": "founder"}], False),   # chirag submitted s1
    "own work": ([{"decided_by": "priya", "decider_role": "founder"}], False),    # the submitter approves her own work
    "no role": ([{"decided_by": "maya"}], False),
    "not a decider role": ([{"decided_by": "dana", "decider_role": "designer"}], False),
    "unknown person": ([{"decided_by": "ghost", "decider_role": "founder"}], False),
    "forged role": ([{"decided_by": "dana", "decider_role": "founder"}], False),   # A2: dana is a designer today
    "role changed since": ([{"decided_by": "maya", "decider_role": "founder"}], False),
    "breaks the table": ([{"decided_by": "maya", "decider_role": "brand-manager", "outcome": "changes-requested"},
                          {"decided_by": "maya", "decider_role": "brand-manager"}], False),   # approve after a request
}


@BRANDS
def test_a_cut_short_final_decision_after_earlier_decisions_is_repaired(repo, tmp_path, monkeypatch, brand):
    """ADR-014, B14: the repair reads the submission's last decision, not its first."""
    _, store = repo
    spring(store, brand)
    submit(store, brand, [work(tmp_path / "a")])
    decide(store, brand, "s1", "request-changes", by="maya")
    submit(store, brand, [work(tmp_path / "b")], revise="s1")
    submit(store, brand, [work(tmp_path / "c")])
    real, crashed = st._append_entry, []

    def crash_once(path, model, entry):
        if Path(path).name == "index.yaml" and not crashed:
            crashed.append(True)
            raise OSError("killed")
        return real(path, model, entry)

    monkeypatch.setattr(st, "_append_entry", crash_once)
    with pytest.raises(OSError):
        decide(store, brand, "s1", "approve", by="maya", reason="Second look")
    monkeypatch.undo()
    decide(store, brand, "s2", "reject", reason="Off brand")
    assert [(e.submission, e.revision, e.outcome, e.reason) for e in store.memory(brand)] == [
        ("s1", "r2", "approved", "Second look"), ("s2", "r1", "rejected", "Off brand")]


@BRANDS
def test_a_crash_at_the_memory_write_is_repaired_by_the_next_decision_in_the_brand(repo, tmp_path, monkeypatch, brand):
    """ADR-014, A4 k=23: the process dies writing memory/index.yaml; the retried decision is refused (the decision is
    recorded and final), and the next decision anywhere in the brand appends the missing entry, once."""
    _, store = repo
    spring(store, brand)
    spring(store, brand, project="autumn")
    for project in ("spring", "spring", "autumn"):
        submit(store, brand, [work(tmp_path / f"w{len(list(tmp_path.iterdir()))}")], project=project)
    decide(store, brand, "s1", "approve")
    real = st._write

    def dying(path, *a, **k):
        if Path(path).name == "index.yaml":
            raise OSError("killed")
        return real(path, *a, **k)

    monkeypatch.setattr(st, "_write", dying)
    with pytest.raises(OSError):
        decide(store, brand, "s2", "approve", reason="Cut short")
    monkeypatch.undo()
    with pytest.raises(BrandError, match="final"):
        decide(store, brand, "s2", "approve", reason="Cut short")
    assert [e.submission for e in store.memory(brand)] == ["s1"]
    decide(store, brand, "s1", "reject", project="autumn")
    assert [(e.project, e.submission, e.reason) for e in store.memory(brand)] == [
        ("spring", "s1", "On brand."), ("spring", "s2", "Cut short"), ("autumn", "s1", "On brand.")]


@BRANDS
@pytest.mark.parametrize("log", ["memory", "decisions"])
def test_a_decision_a_log_cannot_take_is_refused_before_any_byte_changes(repo, tmp_path, brand, log):
    """A6: when memory/index.yaml (or decisions.yaml) cannot take an append, the decision is refused and nothing is
    recorded, rather than recorded and then reported as refused."""
    root, store = repo
    spring(store, brand)
    submit(store, brand, [work(tmp_path / "a")])
    submit(store, brand, [work(tmp_path / "b")])
    submit(store, brand, [work(tmp_path / "c")])
    decide(store, brand, "s1", "approve")   # memory/index.yaml exists
    decide(store, brand, "s2", "request-changes")   # s2/decisions.yaml exists
    path = (root / "brands" / brand / "memory" / "index.yaml" if log == "memory"
            else home(root, brand, "submissions", "s2", "decisions.yaml"))
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    path.write_text(yaml.safe_dump({"entries": data["entries"], "schema_version": 1}, sort_keys=False), encoding="utf-8")
    before = _bytes(root / "brands")
    with pytest.raises(BrandError, match="cannot append"):
        if log == "decisions":
            decide(store, brand, "s2", "withdraw", by="priya")
        else:
            decide(store, brand, "s3", "reject")
    assert _bytes(root / "brands") == before


@BRANDS
@pytest.mark.parametrize("case", HAND_WRITTEN)
def test_a_hand_written_decision_is_repaired_into_memory_only_when_it_could_have_been_made(repo, tmp_path, brand, case):
    """Sequence F, ADR-014. The repair writes memory with no person present, so it is stricter than validate: the
    decision must pass policy.decision_problem, its records must fold through the table, and the role it records
    must be the decider's role in company.yaml today. Kills m32 (the repair trusts every decision: a decider's own
    work, recorded with their true role, is caught only by decision_problem), B03 (no fold) and the forged-role hole
    (A2); the valid case shows the repair still works."""
    root, store = repo
    spring(store, brand)
    entries, repaired = HAND_WRITTEN[case]
    _, rev = submit(store, brand, [work(tmp_path / "a")], by="chirag" if case == "own work by a decider" else "priya")
    home(root, brand, "submissions", "s1", "decisions.yaml").write_text(yaml.safe_dump({"schema_version": 1, "entries": [{
        "submission": "s1", "revision": "r1", "login": e["decided_by"], "reason": "By hand",
        "date": "2026-12-21T10:00:00.000000+00:00", "reviewed": rev.review.basis.model_dump(), **APPROVED_BY_HAND, **e}
        for e in entries]}), encoding="utf-8")
    submit(store, brand, [work(tmp_path / "b")], by="priya")
    decide(store, brand, "s2", "reject", reason="Off brand")
    assert [(e.submission, e.outcome) for e in store.memory(brand)] == (
        [("s1", "approved")] * repaired + [("s2", "rejected")])


# --- exceptions (FR-P2-17, FR-P2-19, ADR-020, ADR-024) ------------------------------------------------------------

@BRANDS
@pytest.mark.parametrize(("args", "match"), [
    (("readable-contrast", "chirag", "2027-01-31", None, "chirag"), "must_pass"),        # kills m31
    (("follow-the-pattern", "chirag", "2027-01-31", None, "priya"), "priya"),            # a designer may not add one
    (("follow-the-pattern", "chirag", "2028-01-31", None, "chirag"), "365"),             # too far ahead
    (("follow-the-pattern", "chirag", "2026-12-20", None, "chirag"), "before today"),
    (("follow-the-pattern", "ghost", "2027-01-31", None, "chirag"), "ghost"),            # owner not a person
    (("no-such-rule", "chirag", "2027-01-31", None, "chirag"), "no-such-rule"),
    (("follow-the-pattern", "chirag", "2027-01-31", "nope", "chirag"), "nope"),          # a pattern it does not see
    (("follow-the-pattern", "chirag", "2027-01-31", "locked-post", "chirag"), "locked"),
    (("follow-the-pattern", "chirag", "31 Jan", None, "chirag"), "until"),
], ids=["must pass", "designer", "over 365 days", "past", "unknown owner", "unknown rule", "unknown pattern",
        "locked pattern", "bad date"])
def test_add_exception_refuses_what_policy_refuses_and_writes_nothing(repo, brand, args, match):
    root, store = repo
    spring(store, brand)
    project_patterns(root, brand, ["locked-post"])
    path = home(root, brand, "patterns.yaml")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["patterns"][0]["status"] = "locked"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    rule, owner, until, pattern, by = args
    before = _bytes(root / "brands")
    with pytest.raises(BrandError, match=match):
        store.add_exception(brand, "spring", rule, owner, "Because", until, pattern, by, by)
    assert _bytes(root / "brands") == before


@BRANDS
def test_add_and_end_exception_append_with_ids_in_order(repo, brand):
    root, store = repo
    spring(store, brand)
    e1 = store.add_exception(brand, "spring", "follow-the-pattern", "priya", "Square test", "2026-12-31", "social-post",
                             "maya", "maya")
    path = home(root, brand, "exceptions.yaml")
    first = path.read_bytes()
    e2 = store.add_exception(brand, "spring", "follow-the-pattern", "chirag", "Any pattern", "2027-12-21", None,
                             "chirag", "chirag")
    assert (e1.id, e1.owner, e1.added_by, e1.pattern, e2.id, e2.pattern) == ("e1", "priya", "maya", "social-post", "e2", None)
    end = store.end_exception(brand, "spring", "e1", "chirag", "chirag", "Test over")
    assert (end.exception, end.ended_by, end.reason) == ("e1", "chirag", "Test over")
    assert path.read_bytes().startswith(first) and store.exception_log(brand, "spring") == [e1, e2, end]


@BRANDS
@pytest.mark.parametrize(("exception", "by", "match"), [
    ("e1", "priya", "priya"), ("e1", "ghost", "ghost"), ("e7", "chirag", "e7"), ("e2", "chirag", "already ended"),
], ids=["designer", "unknown person", "unknown id", "already ended"])
def test_end_exception_refuses(repo, brand, exception, by, match):
    root, store = repo
    spring(store, brand)
    store.add_exception(brand, "spring", "follow-the-pattern", "chirag", "One", "2026-12-31", None, "chirag", "chirag")
    store.add_exception(brand, "spring", "follow-the-pattern", "chirag", "Two", "2026-12-31", None, "chirag", "chirag")
    store.end_exception(brand, "spring", "e2", "chirag", "chirag", "Done")
    before = _bytes(root / "brands")
    with pytest.raises(BrandError, match=match):
        store.end_exception(brand, "spring", exception, by, by, "x")
    assert _bytes(root / "brands") == before


@BRANDS
def test_an_expired_exception_may_still_be_ended(repo, brand, monkeypatch):
    _, store = repo
    spring(store, brand)
    store.add_exception(brand, "spring", "follow-the-pattern", "chirag", "One", "2026-12-31", None, "chirag", "chirag")
    monkeypatch.setattr(Store, "today", lambda self: date(2027, 2, 1))
    assert store.end_exception(brand, "spring", "e1", "maya", "maya", "Expired; settle it").exception == "e1"


# --- append-only (BR-P2-02, ADR-013) -------------------------------------------------------------------------------

@BRANDS
def test_every_log_keeps_its_old_bytes_after_each_write_a_hand_formatted_entry_included(repo, tmp_path, brand):
    """Kills m11 (re-dump on append): comments, spacing and an indented list survive every append."""
    root, store = repo
    spring(store, brand)
    submit(store, brand, [work(tmp_path / "a")])
    decide(store, brand, "s1", "request-changes", reason="One")
    store.add_exception(brand, "spring", "follow-the-pattern", "chirag", "Square test", "2026-12-31", None, "chirag",
                        "chirag")
    logs = {"history": home(root, brand, "history.yaml"), "decisions": home(root, brand, "submissions", "s1", "decisions.yaml"),
            "exceptions": home(root, brand, "exceptions.yaml")}
    kept = {}
    for name, path in logs.items():
        text = path.read_text(encoding="utf-8")
        text = text.replace("reason: One", "reason:   One   # checked by legal") + f"# {name}: kept by hand\n"
        if name == "history":   # a person indents the list
            text = text.replace("\n- ", "\n  - ").replace("\n  ", "\n    ").replace("\n    - ", "\n  - ")
        path.write_text(text, encoding="utf-8")
        kept[name] = text
    assert len(store.project_history(brand, "spring")) == 1   # the hand-formatted files still read
    store.change_project(brand, "spring", {"due": "2027-04-01"}, "chirag", "chirag", "Later launch")
    store.add_exception(brand, "spring", "follow-the-pattern", "chirag", "Second", "2026-12-31", None, "chirag", "chirag")
    submit(store, brand, [work(tmp_path / "b")], revise="s1")
    decide(store, brand, "s1", "approve", by="maya", reason="Two")
    memory = root / "brands" / brand / "memory" / "index.yaml"
    kept["memory"] = memory.read_text(encoding="utf-8") + "# from the spring review\n"
    memory.write_text(kept["memory"], encoding="utf-8")
    logs["memory"] = memory
    submit(store, brand, [work(tmp_path / "c")])
    decide(store, brand, "s2", "reject", reason="Three")
    for name, path in logs.items():
        assert path.read_text(encoding="utf-8").startswith(kept[name]), name
    assert [h.version for h in store.project_history(brand, "spring")] == [1, 2]
    assert [d.outcome for d in store.submission_decisions(brand, "spring", "s1")] == ["changes-requested", "approved"]
    assert [e.id for e in store.exception_log(brand, "spring")] == ["e1", "e2"]
    assert [e.submission for e in store.memory(brand)] == ["s1", "s2"] and isinstance(store.memory(brand)[0], MemoryEntry)


@BRANDS
def test_an_append_that_would_not_read_back_is_refused(repo, brand):
    """ADR-013: the new text is validated whole; a log whose entries list is not its last key is never rewritten."""
    root, store = repo
    spring(store, brand)
    path = home(root, brand, "history.yaml")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    text = yaml.safe_dump({"entries": data["entries"], "schema_version": 1}, sort_keys=False)
    path.write_text(text, encoding="utf-8")
    with pytest.raises(BrandError, match="history.yaml"):
        store.change_project(brand, "spring", {"due": "2027-04-01"}, "chirag", "chirag", "Later launch")
    assert path.read_text(encoding="utf-8") == text and store.project(brand, "spring").version == 1
