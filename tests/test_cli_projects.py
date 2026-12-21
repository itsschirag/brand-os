"""The Phase 2 commands (lane E): project, submit, submissions, submission, exception, and validate, migrate and
review inside a project.

FR-P2-02, 04, 05, 06, 08, 10, 11, 13, 17, 20, 21 (CLI side); BR-P2-01, BR-P2-07. Person commands need a terminal and
the typed path, and change nothing otherwise; `submit` needs no terminal. Every repo here is a temp folder and the
program data a temp copy, so no command writes into the repo's brands/.
"""
import io
import json
import shutil
import sys
from datetime import date
from pathlib import Path

import pytest
import yaml

import brandos.store as st
from brandos import cli, config, scaffold
from brandos.builder import starter
from brandos.models import Project
from brandos.store import Store

PROJECT = Path(__file__).resolve().parent.parent
TODAY = date(2026, 12, 21)
PEOPLE = [{"id": "chirag", "name": "Chirag", "role": "founder"}, {"id": "maya", "name": "Maya", "role": "brand-manager"},
          {"id": "priya", "name": "Priya", "role": "designer"},
          {"id": "sam", "name": "Sam", "role": "designer", "type": "freelance", "brands": ["acme"], "projects": ["spring"]}]
VALUES = {"colors": ["#1F5C4A", "#FAF6EE"], "pairs": [{"foreground": "#1C1B19", "background": "#FAF6EE", "use": "text"}],
          "fonts": ["Fraunces", "Inter"], "size": "1080x1080"}


class Terminal(io.StringIO):
    def isatty(self):
        return True


@pytest.fixture(scope="session")
def program_copy(tmp_path_factory):
    home = tmp_path_factory.mktemp("program-home")
    for folder in ("rules", "art", "studio", "builder"):
        shutil.copytree(PROJECT / folder, home / folder, ignore=shutil.ignore_patterns("__pycache__", "*.py"))
    shutil.copytree(PROJECT / "brands" / "sample", home / "brands" / "sample")
    return home


@pytest.fixture(autouse=True)
def hermetic(monkeypatch, program_copy):
    for name in ("BRANDOS_HOME", "BRANDOS_BRANDS", "BRANDOS_PROJECT", "BRANDOS_CLI", "BRANDOS_CONFIG", "BRANDOS_AS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("BRANDOS_HOME", str(program_copy))
    monkeypatch.setattr(st, "ROOT", program_copy)
    monkeypatch.setattr(Store.__init__, "__defaults__", (program_copy, None, None))
    monkeypatch.setattr(Store, "today", lambda self: TODAY)
    config._cache.clear()


@pytest.fixture
def repo(tmp_path, monkeypatch) -> tuple[Path, Store]:
    """`brandos init acme` with four people and the starter patterns; the current folder is the repo."""
    root = tmp_path / "acme-brand"
    (root / ".git").mkdir(parents=True)
    scaffold.init(root, "acme", "Acme")
    (root / "company.yaml").write_text(yaml.safe_dump({"schema_version": 1, "name": "Acme", "people": PEOPLE}),
                                       encoding="utf-8")
    store = Store(company=root)
    store.start_patterns("acme", starter.starter_patterns(store.core("acme")))
    monkeypatch.chdir(root)
    return root, store


def tree(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*"))
            if p.is_file() and p.name != ".brandos.lock"}


def typing(monkeypatch, text: str | None) -> None:
    """A person at a terminal typing `text`, or (None) no terminal at all, as when an agent runs the command."""
    monkeypatch.setattr(sys, "stdin", io.StringIO("") if text is None else Terminal(text + "\n"))


def run(capsys, *argv: str) -> tuple[int, str, str]:
    capsys.readouterr()
    code = cli.main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def work(root: Path, folder: str = "work", name: str = "poster.svg") -> str:
    (root / folder).mkdir(exist_ok=True)
    (root / folder / name).write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding="utf-8")
    return f"{folder}/{name}"


def spring(store: Store, pid: str = "spring", team: tuple[str, ...] = ("priya", "sam")) -> None:
    store.new_project("acme", Project(schema_version=1, id=pid, name=pid.title(), goal=f"The {pid} launch",
                                      channels=["instagram"], lead="chirag", team=list(team), version=1),
                      "chirag", "chirag", "test")


def submitted(capsys, root: Path, project: str = "spring", by: str = "priya", *extra: str) -> dict:
    values = root / "values.yaml"
    values.write_text(yaml.safe_dump(VALUES), encoding="utf-8")
    code, out, err = run(capsys, "submit", f"acme/{project}", work(root, f"w-{project}-{by}"), "--pattern", "social-post",
                         "--by", by, "--values", str(values), "--format", "json", *extra)
    assert code == 0, err
    return json.loads(out)


def decided(monkeypatch, capsys, action: str, typed: str, *extra: str, ref: str = "acme/spring/s1",
            by: str = "chirag", reason: str = "On brand") -> tuple[int, str, str]:
    typing(monkeypatch, typed)
    return run(capsys, "submission", action, ref, "--as", by, "--reason", reason, *extra)


# --- FR-P2-02, FR-P2-05: projects ------------------------------------------------------------------------------

NEW = ("project", "new", "acme", "spring", "--name", "Spring campaign", "--lead", "chirag", "--assign", "priya",
       "--assign", "sam", "--goal", "Launch the spring lamp", "--channel", "instagram", "--due", "2027-03-01",
       "--reason", "Spring launch", "--as", "chirag")


def test_project_new_needs_a_terminal_and_the_typed_path(repo, monkeypatch, capsys):
    root, store = repo
    before = tree(root / "brands")
    typing(monkeypatch, None)
    assert run(capsys, *NEW)[0] == 2
    for wrong in ("spring", "acme", "acme/sprin"):
        typing(monkeypatch, wrong)
        code, out, _ = run(capsys, *NEW)
        assert code == 1 and "Nothing changed" in out
    assert tree(root / "brands") == before
    typing(monkeypatch, "acme/spring")
    code, out, _ = run(capsys, *NEW)
    assert code == 0 and "Created project acme/spring" in out and "Launch the spring lamp" in out
    made = store.project("acme", "spring")
    assert (made.lead, made.team, made.channels, made.due) == ("chirag", ["priya", "sam"], ["instagram"], "2027-03-01")
    assert store.project_history("acme", "spring")[0].reason == "Spring launch"


def test_project_new_refuses_bad_input_and_people_who_may_not(repo, monkeypatch, capsys):
    root, store = repo
    typing(monkeypatch, "acme/spring")
    assert run(capsys, "project", "new", "acme", "Spring!", "--name", "x", "--lead", "chirag", "--as", "chirag")[0] == 2
    code, _, err = run(capsys, *NEW[:-1], "priya")          # a designer may not create a project (MANAGE_BY)
    assert code == 1 and "may not create project" in err
    assert store.projects("acme") == []


def test_project_list_show_and_change(repo, monkeypatch, capsys):
    root, store = repo
    spring(store)
    code, out, _ = run(capsys, "project", "list", "acme")
    assert code == 0 and "spring: Spring (active, v1)" in out
    assert json.loads(run(capsys, "project", "list", "acme", "--format", "json")[1])["projects"][0]["id"] == "spring"
    code, out, _ = run(capsys, "project", "show", "acme/spring")
    assert code == 0 and "goal: The spring launch" in out and "social-post" in out and "v1 created" in out
    change = ("project", "change", "acme/spring", "--as", "chirag", "--reason", "Waiting for stock", "--status", "paused",
              "--assign", "maya", "--unassign", "sam", "--due", "2027-04-01")
    typing(monkeypatch, None)
    assert run(capsys, *change)[0] == 2
    typing(monkeypatch, "spring")
    assert run(capsys, *change)[0] == 1 and store.project("acme", "spring").version == 1
    typing(monkeypatch, "acme/spring")
    code, out, _ = run(capsys, *change)
    assert code == 0 and "version 2" in out
    now = store.project("acme", "spring")
    assert (now.status, now.team, now.due) == ("paused", ["priya", "maya"], "2027-04-01")
    assert store.project_history("acme", "spring")[-1].changed == ["team", "due", "status"]
    assert run(capsys, "project", "change", "acme/spring", "--as", "chirag", "--reason", "x")[0] == 2   # nothing to change
    assert run(capsys, "project", "change", "acme/spring", "--as", "chirag", "--reason", "x", "--unassign", "sam")[0] == 2


# --- FR-P2-06, FR-P2-08, FR-P2-10: submit, submissions, submission show ------------------------------------------

def test_submit_needs_no_terminal_and_revises(repo, monkeypatch, capsys):
    """An agent may run `brandos submit` (as submit_work): no terminal, no typed path. --revise adds r2 after a
    person asked for changes; a revision of a final submission is refused with nothing written."""
    root, store = repo
    spring(store)
    typing(monkeypatch, None)
    made = submitted(capsys, root, "spring", "priya", "--note", "First go")
    assert (made["submission"]["id"], made["revision"]["id"], made["state"]) == ("s1", "r1", "open")
    assert made["revision"]["note"] == "First go" and made["revision"]["values"]["size"] == "1080x1080"
    code, out, _ = run(capsys, "submit", "acme/spring", work(root, "md"), "--pattern", "social-post", "--by", "priya")
    assert code == 0 and "Submitted acme/spring/s2 r1 (open)" in out and "brandos submission approve" in out
    assert "## Code checks" in out
    assert decided(monkeypatch, capsys, "request-changes", "acme/spring/s1/r1")[0] == 0
    typing(monkeypatch, None)
    code, out, _ = run(capsys, "submit", "acme/spring", work(root, "v2"), "--by", "priya", "--revise", "s1")
    assert code == 0 and "s1 r2 (open)" in out
    assert decided(monkeypatch, capsys, "approve", "acme/spring/s1/r2")[0] == 0
    before = tree(root / "brands")
    typing(monkeypatch, None)
    code, _, err = run(capsys, "submit", "acme/spring", work(root, "v3"), "--by", "priya", "--revise", "s1")
    assert code == 1 and "approved is final" in err and tree(root / "brands") == before


def test_submit_refuses_bad_input(repo, monkeypatch, capsys):
    root, store = repo
    spring(store)
    before = tree(root / "brands")
    (root / "values.yaml").write_text("colors: [nothex]\n", encoding="utf-8")
    assert run(capsys, "submit", "acme/spring", work(root), "--pattern", "social-post", "--by", "priya",
               "--values", "values.yaml")[0] == 1
    assert run(capsys, "submit", "acme", work(root), "--pattern", "social-post", "--by", "priya")[0] == 2
    assert run(capsys, "submit", "acme/spring", work(root), "--by", "priya")[0] == 1   # no pattern and no --revise
    assert run(capsys, "submit", "acme/spring", work(root, name="Poster.SVG"), "--pattern", "social-post",
               "--by", "priya")[0] == 1
    assert run(capsys, "submit", "acme/spring", work(root), "--pattern", "social-post", "--by", "maya")[0] == 1
    assert tree(root / "brands") == before


def test_submissions_and_submission_show(repo, monkeypatch, capsys):
    root, store = repo
    spring(store)
    spring(store, "autumn", ("priya",))
    submitted(capsys, root)
    submitted(capsys, root, "autumn")
    submitted(capsys, root, "spring", "sam")
    assert decided(monkeypatch, capsys, "reject", "acme/spring/s2/r1", ref="acme/spring/s2", reason="Too busy")[0] == 0
    listed = lambda *a: [f"{s['project']}/{s['id']} {s['state']}" for s in json.loads(  # noqa: E731
        run(capsys, "submissions", *a, "--format", "json")[1])["submissions"]]
    assert listed("acme") == ["autumn/s1 open", "spring/s1 open", "spring/s2 rejected"]
    assert listed("acme/spring", "--state", "rejected") == ["spring/s2 rejected"]
    assert listed("acme", "--by", "sam") == ["spring/s2 rejected"]
    code, out, _ = run(capsys, "submissions", "acme/spring")
    assert code == 0 and "spring/s2: rejected, pattern social-post, by sam" in out
    code, out, _ = run(capsys, "submission", "show", "acme/spring/s2")
    assert code == 0 and "acme/spring/s2: rejected" in out and "poster.svg" in out and "Too busy" in out
    assert "r1 rejected by chirag (founder" in out and "nothing more can happen" in out
    assert run(capsys, "submission", "show", "acme/spring/s9")[0] == 1
    assert run(capsys, "submission", "show", "acme/spring")[0] == 2


# --- FR-P2-11 to FR-P2-13: decisions ---------------------------------------------------------------------------

@pytest.mark.parametrize("action", ["approve", "request-changes", "reject", "withdraw"])
def test_a_decision_needs_a_terminal_and_the_latest_revisions_full_path(repo, monkeypatch, capsys, action):
    """ADR-017: the CLI shows the latest revision and the person types brand/project/s<n>/r<k>. No terminal exits 2;
    the submission path, a short id, an earlier revision or one that does not exist change nothing (exit 1)."""
    root, store = repo
    spring(store)
    submitted(capsys, root)
    assert decided(monkeypatch, capsys, "request-changes", "acme/spring/s1/r1", by="maya")[0] == 0
    typing(monkeypatch, None)
    assert run(capsys, "submit", "acme/spring", work(root, "v2"), "--by", "priya", "--revise", "s1")[0] == 0
    by = "priya" if action == "withdraw" else "chirag"
    before = tree(root / "brands")
    typing(monkeypatch, None)
    assert run(capsys, "submission", action, "acme/spring/s1", "--as", by, "--reason", "x")[0] == 2
    for typed in ("acme/spring/s1", "r2", "acme/spring/s1/r1", "acme/spring/s1/r3", "acme/spring/s2/r2"):
        code, out, _ = decided(monkeypatch, capsys, action, typed, by=by)
        assert code == 1 and "Nothing changed" in out, typed
    assert tree(root / "brands") == before
    code, out, _ = decided(monkeypatch, capsys, action, "acme/spring/s1/r2", by=by, reason="Final word.\nSecond line")
    assert code == 0 and "acme/spring/s1/r2" in out and "poster.svg" in out
    last = store.submission_decisions("acme", "spring", "s1")[-1]
    assert (last.revision, last.decided_by, last.reason) == ("r2", by, "Final word.\nSecond line")


def test_a_decision_by_a_person_who_may_not_is_refused(repo, monkeypatch, capsys):
    root, store = repo
    spring(store)
    submitted(capsys, root, "spring", "chirag")
    before = tree(root / "brands")
    for by in ("chirag", "priya"):   # own work; a designer
        code, _, err = decided(monkeypatch, capsys, "approve", "acme/spring/s1/r1", by=by)
        assert code == 1 and err.startswith("Error:")
    assert tree(root / "brands") == before


def test_request_changes_stores_the_feedback_file(repo, monkeypatch, capsys, tmp_path):
    root, store = repo
    spring(store)
    submitted(capsys, root)
    feedback = tmp_path / "feedback.md"
    feedback.write_text("Headline at least 64 px.\nKeep the corner mark.\n", encoding="utf-8")
    assert decided(monkeypatch, capsys, "request-changes", "acme/spring/s1/r1", "--feedback", str(tmp_path / "none"))[0] == 2
    code, out, _ = decided(monkeypatch, capsys, "request-changes", "acme/spring/s1/r1", "--feedback", str(feedback))
    assert code == 0 and "Headline at least 64 px." in out
    assert store.submission_decisions("acme", "spring", "s1")[0].feedback == "Headline at least 64 px.\nKeep the corner mark."


def test_a_stale_decision_is_refused_unless_accepted(repo, monkeypatch, capsys):
    """FR-P2-13: after a project change the screen warns, the decision is refused, and --accept-stale records it."""
    root, store = repo
    spring(store)
    submitted(capsys, root)
    store.change_project("acme", "spring", {"due": "2027-04-01"}, "chirag", "chirag", "Later launch")
    code, out, err = decided(monkeypatch, capsys, "approve", "acme/spring/s1/r1")
    assert code == 1 and "WARNING: changed since r1 was reviewed: project_version" in out and "project_version" in err
    assert store.submission_decisions("acme", "spring", "s1") == []
    assert decided(monkeypatch, capsys, "approve", "acme/spring/s1/r1", "--accept-stale")[0] == 0
    d = store.submission_decisions("acme", "spring", "s1")[0]
    assert d.current is not None and d.current.project_version == 2 and store.memory("acme")


# --- FR-P2-17 to FR-P2-19: exceptions ---------------------------------------------------------------------------

ADD = ("exception", "add", "acme/spring", "--rule", "follow-the-pattern", "--owner", "chirag", "--as", "chirag",
       "--reason", "Square test", "--until", "2026-12-31", "--pattern", "social-post")


def test_exception_add_list_and_end(repo, monkeypatch, capsys):
    root, store = repo
    spring(store)
    typing(monkeypatch, None)
    assert run(capsys, *ADD)[0] == 2
    typing(monkeypatch, "acme")
    assert run(capsys, *ADD)[0] == 1 and store.exception_log("acme", "spring") == []
    typing(monkeypatch, "acme/spring")
    code, out, _ = run(capsys, *ADD)
    assert code == 0 and "Added exception e1" in out and "scored" in out
    code, out, _ = run(capsys, "exception", "list", "acme/spring")
    assert code == 0 and "e1 active: rule follow-the-pattern, pattern social-post, owner chirag, until 2026-12-31" in out
    end = ("exception", "end", "acme/spring", "e1", "--as", "chirag", "--reason", "Test over")
    typing(monkeypatch, None)
    assert run(capsys, *end)[0] == 2
    typing(monkeypatch, "acme/spring")
    assert run(capsys, *end)[0] == 0
    [line] = json.loads(run(capsys, "exception", "list", "acme/spring", "--format", "json")[1])["exceptions"]
    assert line["status"] == "ended" and line["ended"]["reason"] == "Test over"


def test_an_exception_on_a_must_pass_rule_is_refused(repo, monkeypatch, capsys):
    root, store = repo
    spring(store)
    typing(monkeypatch, "acme/spring")
    code, _, err = run(capsys, "exception", "add", "acme/spring", "--rule", "readable-contrast", "--owner", "chirag",
                       "--as", "chirag", "--reason", "Print only", "--until", "2027-01-31")
    assert code == 1 and "must_pass" in err and store.exception_log("acme", "spring") == []


# --- BR-P2-07: what a freelancer sees ---------------------------------------------------------------------------

@pytest.mark.parametrize("how", ["--as", "BRANDOS_AS"])
def test_a_freelancer_sees_only_their_projects(repo, monkeypatch, capsys, how):
    """Sam (freelance, spring only) does not see the secret project in project list, submissions, the brief or the
    references of a review."""
    root, store = repo
    spring(store)
    spring(store, "secret", ("priya",))
    submitted(capsys, root, "secret")
    assert decided(monkeypatch, capsys, "approve", "acme/secret/s1/r1", ref="acme/secret/s1", reason="Secret look")[0] == 0
    who = ["--as", "sam"] if how == "--as" else []
    if how == "BRANDOS_AS":
        monkeypatch.setenv("BRANDOS_AS", "sam")
    code, out, _ = run(capsys, "project", "list", "acme", *who)
    assert code == 0 and "spring" in out and "secret" not in out
    code, out, _ = run(capsys, "submissions", "acme", *who)
    assert code == 0 and "secret" not in out and "No submissions." in out
    code, _, err = run(capsys, "project", "brief", "acme/secret", *who)
    assert code == 1 and "may not see a project 'secret'" in err
    assert run(capsys, "project", "brief", "acme/spring", *who)[0] == 0
    review = ["review", "acme", "--pattern", "social-post", "--project", "spring", "--format", "json",
              "--colors", *VALUES["colors"], "--fonts", *VALUES["fonts"]]
    assert json.loads(run(capsys, *review, *who)[1])["references"] == []
    monkeypatch.delenv("BRANDOS_AS", raising=False)
    assert [r["project"] for r in json.loads(run(capsys, *review)[1])["references"]] == ["secret"]   # nobody named


@pytest.mark.parametrize("how", ["--as", "BRANDOS_AS"])
def test_submission_show_leaves_out_references_a_freelancer_may_not_see(repo, monkeypatch, capsys, how):
    """BR-P2-07: priya's spring submission stores a review naming secret's approved work and its reason. As sam,
    `submission show` (Markdown and json) prints neither; named nobody, it does."""
    root, store = repo
    spring(store)
    spring(store, "secret", ("priya",))
    submitted(capsys, root, "secret")
    assert decided(monkeypatch, capsys, "approve", "acme/secret/s1/r1", ref="acme/secret/s1", reason="SECRET-REASON")[0] == 0
    submitted(capsys, root)
    who = ["--as", "sam"] if how == "--as" else []
    if how == "BRANDOS_AS":
        monkeypatch.setenv("BRANDOS_AS", "sam")
    for fmt in ("md", "json"):
        code, out, _ = run(capsys, "submission", "show", "acme/spring/s1", *who, "--format", fmt)
        assert code == 0 and "secret" not in out.lower(), fmt
    monkeypatch.delenv("BRANDOS_AS", raising=False)
    code, out, _ = run(capsys, "submission", "show", "acme/spring/s1")
    assert code == 0 and "reference: secret/s1 (approved): \"SECRET-REASON\"" in out


def test_an_unknown_as_name_lists_nobody(repo, capsys):
    root, store = repo
    spring(store)
    code, _, err = run(capsys, "project", "list", "acme", "--as", "nobody")
    assert code == 1 and "'nobody' is not a person in company.yaml" in err
    assert not any(p["id"] in err for p in PEOPLE)


def test_submit_refuses_a_file_from_the_brands_folder(repo, monkeypatch, capsys):
    """A stored file of a hidden project cannot be submitted into another project, by path or through a link."""
    root, store = repo
    spring(store)
    spring(store, "secret", ("priya",))
    submitted(capsys, root, "secret")
    stored = root / "brands/acme/projects/secret/submissions/s1/r1/poster.svg"
    (root / "linked").symlink_to(stored.parent)
    before = tree(root / "brands")
    for name in (str(stored), "linked/poster.svg"):
        code, _, err = run(capsys, "submit", "acme/spring", name, "--pattern", "social-post", "--by", "sam")
        assert code == 1 and "inside the brands folder" in err, name
    assert tree(root / "brands") == before


# --- FR-P2-04: the brief ----------------------------------------------------------------------------------------

def test_project_brief_on_screen_and_as_one_html_page(repo, capsys, tmp_path):
    root, store = repo
    spring(store)
    code, out, _ = run(capsys, "project", "brief", "acme/spring")
    assert code == 0 and out.startswith("# Designer brief: Spring") and "The spring launch" in out
    page = tmp_path / "brief.html"
    code, out, _ = run(capsys, "project", "brief", "acme/spring", "--out", str(page))
    assert code == 0 and page.read_text(encoding="utf-8").startswith("<!DOCTYPE html>") and "Wrote the brief" in out


def test_project_brief_out_has_the_books_refusals(repo, capsys, tmp_path):
    """FR-P2-04: no path in the brands folder, no link, no folder, no overwrite without --force (as book --out)."""
    root, store = repo
    spring(store)
    (tmp_path / "real.html").write_text("keep", encoding="utf-8")
    (tmp_path / "link.html").symlink_to(tmp_path / "real.html")
    (tmp_path / "taken.html").write_text("old", encoding="utf-8")
    for out, why in ((root / "brands/acme/brief.html", "inside the brands folder"), (tmp_path / "link.html", "is a link"),
                     (tmp_path, "is a folder"), (tmp_path / "taken.html", "--force"),
                     (tmp_path / "missing/brief.html", "is not a folder")):
        code, _, err = run(capsys, "project", "brief", "acme/spring", "--out", str(out))
        assert code == 2 and why in err, out
    assert (tmp_path / "real.html").read_text(encoding="utf-8") == "keep" and not (root / "brands/acme/brief.html").exists()
    assert run(capsys, "project", "brief", "acme/spring", "--out", str(tmp_path / "taken.html"), "--force")[0] == 0
    assert "<!DOCTYPE html>" in (tmp_path / "taken.html").read_text(encoding="utf-8")


@pytest.mark.parametrize("command", [("project", "brief", "acme/spring"), ("book", "acme")])
def test_brief_and_book_out_refuse_a_hard_link_to_a_brand_file(repo, capsys, tmp_path, command):
    """--out with --force must not write through a hard link: the other name may be core.yaml."""
    import os
    root, store = repo
    spring(store)
    core = root / "brands/acme/core.yaml"
    before = core.read_bytes()
    os.link(core, tmp_path / "out.html")
    code, _, err = run(capsys, *command, "--out", str(tmp_path / "out.html"), "--force")
    assert code == 2 and "hard link" in err and core.read_bytes() == before


# --- FR-P2-20, FR-P2-21: validate and migrate ------------------------------------------------------------------

def test_validate_prints_the_project_findings_and_fails_on_an_error(repo, monkeypatch, capsys):
    root, store = repo
    spring(store)
    submitted(capsys, root)
    code, out, _ = run(capsys, "validate")
    assert code == 0 and "Project checks:" in out and "Every project record checks out." in out
    store.add_exception("acme", "spring", "follow-the-pattern", "chirag", "Short", "2026-12-22", None, "chirag", "chirag")
    monkeypatch.setattr(Store, "today", lambda self: date(2027, 1, 5))
    code, out, _ = run(capsys, "validate")
    assert code == 0 and "WARNING expired-exception" in out and "e1" in out   # an expired exception only warns
    (root / "brands/acme/projects/spring/submissions/s1/r1/poster.svg").write_text("<svg/>", encoding="utf-8")
    code, out, _ = run(capsys, "validate", "acme")
    assert code == 1 and "ERROR" in out and "poster.svg" in out


def test_validate_reports_an_unreadable_record_and_checks_the_rest(repo, capsys):
    root, store = repo
    spring(store)
    spring(store, "autumn", ("priya",))
    (root / "brands/acme/projects/autumn/project.yaml").write_text("schema_version: 1\nid: autumn\n", encoding="utf-8")
    code, out, _ = run(capsys, "validate")
    assert code == 1 and "ERROR   project-record: projects/autumn" in out


def test_validate_checks_submissions_of_a_project_whose_exceptions_cannot_be_read(repo, monkeypatch, capsys):
    """An unreadable exceptions.yaml is reported, and the project's submissions are still checked: the edited
    file is an error, and the approved submission's memory entry is not reported as having no submission."""
    root, store = repo
    spring(store)
    submitted(capsys, root)
    assert decided(monkeypatch, capsys, "approve", "acme/spring/s1/r1")[0] == 0
    (root / "brands/acme/projects/spring/submissions/s1/r1/poster.svg").write_text("<svg/>", encoding="utf-8")
    (root / "brands/acme/projects/spring/exceptions.yaml").write_text("schema_version: 1\nentries: [{bad: 1}]\n",
                                                                       encoding="utf-8")
    code, out, _ = run(capsys, "validate", "acme")
    assert code == 1 and "ERROR   project-record: projects/spring/exceptions.yaml" in out
    assert "poster.svg" in out and "there is no submission" not in out


def test_migrate_lists_every_project_when_one_cannot_be_read(repo, monkeypatch, capsys):
    root, store = repo
    spring(store, "autumn", ("priya",))
    spring(store)
    submitted(capsys, root)
    assert decided(monkeypatch, capsys, "approve", "acme/spring/s1/r1")[0] == 0
    (root / "brands/acme/projects/autumn/history.yaml").write_text("schema_version: 2\n", encoding="utf-8")
    code, out, _ = run(capsys, "migrate", "acme")
    assert code == 1 and "ERROR   acme/autumn" in out
    assert "Current (schema_version 1): acme/spring" in out and "acme memory/index.yaml" in out


def test_migrate_lists_the_phase2_files_as_current(repo, monkeypatch, capsys):
    root, store = repo
    spring(store)
    submitted(capsys, root)
    assert decided(monkeypatch, capsys, "approve", "acme/spring/s1/r1")[0] == 0
    before = tree(root / "brands")
    code, out, _ = run(capsys, "migrate")
    assert code == 0 and "Current (schema_version 1): acme/spring" in out and "1 submissions with 1 revisions" in out
    assert "acme memory/index.yaml" in out and "Every file is current" in out and tree(root / "brands") == before
    history = root / "brands/acme/projects/spring/history.yaml"
    history.write_text(history.read_text(encoding="utf-8").replace("schema_version: 1", "schema_version: 2"),
                       encoding="utf-8")
    code, out, _ = run(capsys, "migrate", "acme")
    assert code == 1 and "ERROR   acme" in out and "history.yaml" in out


def test_init_ignores_the_staging_folder(tmp_path, monkeypatch, capsys):
    """ADR-016: `brandos init` writes .gitignore with .brandos-tmp/, so a killed submit leaves nothing git takes up."""
    target = tmp_path / "new-co"
    (target / ".git").mkdir(parents=True)
    monkeypatch.chdir(target)
    assert run(capsys, "init", "acme")[0] == 0
    assert (target / ".gitignore").read_text(encoding="utf-8").splitlines() == [".brandos-tmp/"]
