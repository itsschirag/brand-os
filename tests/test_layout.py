"""The company repo layout: where the company root and the brands are found (FR-P0-06, ADR-003), projects
(FR-P0-07), file versions (FR-P0-14, store side) and company.yaml written by the store (BR-P0-04). Lane C.

Every test runs in its own temp folder, with HOME pointed into it where the $HOME bound matters.
"""
from pathlib import Path

import pytest
import yaml

import brandos.config
import brandos.store as st
from brandos import layout
from brandos.models import Company, Person
from brandos.review import review
from brandos.store import BrandError, Store

PROJECT = Path(__file__).resolve().parent.parent
SAMPLE = PROJECT / "brands" / "sample"


@pytest.fixture(autouse=True)
def hermetic(monkeypatch, tmp_path):
    for name in ("BRANDOS_HOME", "BRANDOS_BRANDS", "BRANDOS_PROJECT", "BRANDOS_CLI", "BRANDOS_CONFIG"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))  # no real home folder takes part
    monkeypatch.chdir(tmp_path)


def company_repo(root: Path, git: bool = True) -> Path:
    """A company repo with brandos.toml, a .git marker and one brand, acme, holding the sample's values."""
    root.mkdir(parents=True, exist_ok=True)
    if git:
        (root / ".git").mkdir(exist_ok=True)
    (root / "brandos.toml").write_text("schema_version = 1\n", encoding="utf-8")
    data = yaml.safe_load((SAMPLE / "core.yaml").read_text(encoding="utf-8"))
    data.update(id="acme", name="Acme")
    (root / "brands" / "acme").mkdir(parents=True, exist_ok=True)
    (root / "brands" / "acme" / "core.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return root


def below(root: Path, *parts: str) -> Path:
    folder = root.joinpath(*parts)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


# --- the upward walk (FR-P0-06, OQ-P0-02) ----------------------------------------------------------------

def test_the_walk_finds_the_nearest_root_from_below(tmp_path, monkeypatch):
    repo = company_repo(tmp_path / "repo")
    monkeypatch.chdir(below(repo, "work", "deep"))
    assert layout.find_company_root() == repo
    store = Store()
    assert store.company_root == repo and store.brands_dir == repo / "brands" and store.brands() == ["acme"]
    (repo / "work" / "brandos.toml").write_text("", encoding="utf-8")
    assert layout.find_company_root() == repo / "work"                     # nearest wins


def test_the_walk_stops_at_the_git_root(tmp_path, monkeypatch):
    outer = company_repo(tmp_path / "outer", git=False)
    inner = below(outer, "inner")
    (inner / ".git").write_text("gitdir: elsewhere\n", encoding="utf-8")   # a worktree's .git is a file
    monkeypatch.chdir(below(inner, "src"))
    assert layout.find_company_root() is None                              # outer's brandos.toml is past the git root
    (inner / "brandos.toml").write_text("", encoding="utf-8")
    assert layout.find_company_root() == inner                             # the git root itself is checked


def test_without_a_git_root_only_the_start_folder_is_checked(tmp_path, monkeypatch):
    company_repo(tmp_path / "co", git=False)
    monkeypatch.chdir(below(tmp_path, "co", "sub"))
    assert layout.find_company_root() is None
    assert layout.find_company_root(tmp_path / "co") == (tmp_path / "co").resolve()
    monkeypatch.chdir(tmp_path / "co")
    assert layout.find_company_root() == (tmp_path / "co").resolve()


def test_the_walk_never_looks_above_home(tmp_path, monkeypatch):
    """A brandos.toml above $HOME is never found, even inside a git repo that reaches above $HOME."""
    company_repo(tmp_path)                                                  # .git and brandos.toml above home
    home = below(tmp_path, "home")
    monkeypatch.chdir(below(home, "projects", "site"))
    assert layout.find_company_root() is None
    (home / "brandos.toml").write_text("", encoding="utf-8")
    assert layout.find_company_root() == home                              # $HOME itself is checked
    monkeypatch.chdir(tmp_path)                                             # starting above home checks nothing
    assert layout.find_company_root() is None


def test_discovery_follows_the_real_path_of_a_linked_folder(tmp_path, monkeypatch):
    """Recorded behaviour (ADR-003): the walk starts from the real folder, so a link inside a company repo that points
    outside it finds no root, and a link from outside into a repo finds the repo."""
    repo = company_repo(tmp_path / "repo")
    outside = below(tmp_path, "outside")
    (repo / "linked-out").symlink_to(outside, target_is_directory=True)
    (tmp_path / "linked-in").symlink_to(below(repo, "work"), target_is_directory=True)
    monkeypatch.chdir(repo / "linked-out")
    assert layout.find_company_root() is None
    assert layout.find_company_root(repo / "linked-out") is None
    monkeypatch.chdir(tmp_path / "linked-in")
    assert layout.find_company_root() == repo


# --- BRANDOS_CONFIG (FR-P0-06) -----------------------------------------------------------------------------

def test_brandos_config_wins_over_the_walk(tmp_path, monkeypatch):
    repo = company_repo(tmp_path / "repo")
    other = company_repo(tmp_path / "other")
    monkeypatch.chdir(below(repo, "work"))
    monkeypatch.setenv("BRANDOS_CONFIG", str(other / "brandos.toml"))
    assert layout.find_company_root() == other
    assert Store().brands_dir == other / "brands"


@pytest.mark.parametrize("name,match", [("settings.toml", "must be the path of a brandos.toml"),
                                        ("brandos.toml", "does not exist")])
def test_brandos_config_must_name_an_existing_brandos_toml(tmp_path, monkeypatch, name, match):
    """Lane B note 2: config.load_config reads <root>/brandos.toml, so a differently named file is an error, never
    silently ignored; a missing one too."""
    folder = below(tmp_path, "settings")
    if name != "brandos.toml":
        (folder / name).write_text("schema_version = 1\n", encoding="utf-8")
    monkeypatch.setenv("BRANDOS_CONFIG", str(folder / name))
    with pytest.raises(BrandError, match=match):
        layout.find_company_root()
    with pytest.raises(BrandError, match=match):
        layout.company_root_beside(tmp_path / "brands")


# --- a named brands folder (CEO decision: settings come from where the brands are) ------------------------------

def test_brandos_brands_still_wins_and_cwd_is_never_searched(tmp_path, monkeypatch):
    repo = company_repo(tmp_path / "repo")
    monkeypatch.chdir(below(repo, "work"))
    elsewhere = below(tmp_path, "elsewhere", "brands")
    monkeypatch.setenv("BRANDOS_BRANDS", str(elsewhere))
    store = Store()
    assert store.brands_dir == elsewhere and store.company_root is None
    assert Store(brands=elsewhere).company_root is None


def test_a_named_brands_folder_takes_its_parents_settings(tmp_path, monkeypatch):
    repo = company_repo(tmp_path / "repo")
    monkeypatch.setenv("BRANDOS_BRANDS", str(repo / "brands"))
    assert Store().company_root == repo.resolve()
    monkeypatch.delenv("BRANDOS_BRANDS")
    assert Store(brands=repo / "brands").company_root == repo.resolve()


def test_a_named_brands_folder_takes_brandos_config_when_set(tmp_path, monkeypatch):
    settings = company_repo(tmp_path / "settings")
    monkeypatch.setenv("BRANDOS_CONFIG", str(settings / "brandos.toml"))
    store = Store(brands=below(tmp_path, "brands"))
    assert store.company_root == settings and store.brands_dir == tmp_path / "brands"


# --- no company root: today's order (BR-P0-03) -----------------------------------------------------------------

def test_without_a_root_the_lookup_is_todays(tmp_path, monkeypatch):
    root = below(tmp_path, "program")
    work = below(tmp_path, "proj", "src")
    monkeypatch.chdir(work)
    assert Store(root=root).brands_dir == root / "brands"                   # bundled
    monkeypatch.setenv("BRANDOS_PROJECT", "1")
    assert Store(root=root).brands_dir == work / ".brand-os" / "brands"     # the plugin's project folder
    local = below(tmp_path, "proj", ".brand-os", "brands")
    assert Store(root=root).brands_dir == local.resolve()                   # nearest .brand-os/brands wins
    assert st.brands_dir(root) == local.resolve() and Store(root=root).company_root is None


# --- one discovery walk per review (spec Part 2, lane C exit) ------------------------------------------------------

def test_one_review_walks_for_the_company_root_once(tmp_path, monkeypatch):
    repo = company_repo(tmp_path / "repo")
    monkeypatch.chdir(below(repo, "work"))
    calls = []
    real = st.find_company_root

    def counted(*args, **kwargs):
        calls.append(args)
        return real(*args, **kwargs)
    monkeypatch.setattr(st, "find_company_root", counted)
    monkeypatch.setattr(layout, "find_company_root", counted)
    result = review(Store(), "acme", colors=["#1F5C4A"])
    assert result["brand"] == "acme" and result["lineage"] == [{"id": "acme", "version": "1.0"}]
    assert len(calls) == 1


# --- rule files named by their root (FR-P0-04; lane B note 1) ---------------------------------------------------------

def test_a_company_rule_clashing_with_a_built_in_one_names_both_files(tmp_path, monkeypatch):
    repo = company_repo(tmp_path / "repo")
    builtin = PROJECT / "rules" / "design.yaml"
    (below(repo, "rules") / "design.yaml").write_text(builtin.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(brandos.config, "company_rule_files", lambda root, config: [root / "rules" / "design.yaml"])
    with pytest.raises(BrandError, match=r"in rules/design.yaml \(built-in\) and repo/rules/design.yaml"):
        Store(company=repo).rules()


def switch_off(repo: Path, *ids: str) -> None:
    """Write the company's brandos.toml with these rules off."""
    (repo / "brandos.toml").write_text(f"schema_version = 1\n[rules]\noff = {list(ids)!r}\n".replace("'", '"'),
                                       encoding="utf-8")


def mentions(store: Store, rule: str) -> tuple[bool, bool]:
    return (any(rule in r.conflicts_with for r in store.rules()),
            any(side.rule == rule for c in store.conflicts() for side in c.sides))


def test_a_rule_that_is_off_is_named_by_no_other_rule_or_conflict(tmp_path):
    """Lane B audit item 4: get_rules output never names an off rule through conflicts_with or a conflict topic."""
    repo = company_repo(tmp_path / "repo")
    store = Store(company=repo)
    assert mentions(store, "one-sentence-position") == (True, True)          # the built-in rules do name it
    switch_off(repo, "one-sentence-position")
    assert mentions(store, "one-sentence-position") == (False, False)
    assert not any(side.rule == "one-sentence-position" for c in store.conflicts({"stand-apart"}) for side in c.sides)
    assert mentions(store, "stand-apart")[0]                                  # other conflicts stay


def test_an_unknown_off_rule_is_an_error_on_every_check_path(tmp_path):
    """Lane B audit item 5, FR-P0-03: a typo in rules.off fails propose, preview, rollback_preview and review,
    not only get_rules, naming the id and brandos.toml."""
    repo = company_repo(tmp_path / "repo")
    store = Store(company=repo)
    p = store.propose("acme", "voice.tone", "Plain", "Shorter", [], "test")
    store.approve("acme", p.id, "tester")                                     # a temp repo; gives a saved version
    open_one = store.propose("acme", "voice.avoid", "Blame", "Clearer", [], "test")
    switch_off(repo, "use-approved-values")                                   # a real id: everything works
    store.preview("acme", open_one.id)
    switch_off(repo, "use-aproved-values")
    for step in (lambda: store.propose("acme", "voice.tone", "Warm", "x", [], "test"),
                 lambda: store.preview("acme", open_one.id),
                 lambda: store.rollback_preview("acme", "1.0"),
                 lambda: review(store, "acme", colors=["#1F5C4A"]),
                 lambda: store.rules()):
        with pytest.raises(BrandError, match="brandos.toml.*unknown rule ids: use-aproved-values"):
            step()


def test_one_review_loads_brandos_toml_once(tmp_path, monkeypatch):
    """ADR-005: one review() asks config.py for the settings once, however many checks read them."""
    repo = company_repo(tmp_path / "repo")
    switch_off(repo, "use-approved-values")
    loads = []
    real = brandos.config.load_config
    monkeypatch.setattr(brandos.config, "load_config", lambda root: loads.append(root) or real(root))
    result = review(Store(company=repo), "acme", colors=["#123456"])
    assert len(loads) == 1
    assert not [f for f in result["code_findings"] if f["rule"] == "use-approved-values"]  # the file was really read


# --- projects (FR-P0-07) ---------------------------------------------------------------------------------------

def test_projects_are_the_slug_folders_under_projects(tmp_path):
    repo = company_repo(tmp_path / "repo")
    store = Store(company=repo)
    assert store.projects("acme") == []
    for name in ("spring-2027", "autumn", "Not A Slug"):
        below(repo, "brands", "acme", "projects", name)
    (repo / "brands" / "acme" / "projects" / "notes.txt").write_text("x", encoding="utf-8")
    assert store.projects("acme") == ["autumn", "spring-2027"]
    with pytest.raises(BrandError, match="no brand"):
        store.projects("nobody")


# --- company.yaml through the store (FR-P0-11 store side, BR-P0-04) -------------------------------------------------

def test_new_company_writes_company_yaml_once(tmp_path):
    root = below(tmp_path, "co")
    company = Company(schema_version=1, name="Acme", people=[Person(id="chirag", name="Your name", role="founder")])
    path = Store(company=root).new_company(root, company)
    assert path == root / "company.yaml"
    assert Company.model_validate(yaml.safe_load(path.read_text(encoding="utf-8"))) == company
    with pytest.raises(BrandError, match="already exists"):
        Store(company=root).new_company(root, company)


# --- schema versions (FR-P0-14, store side) -------------------------------------------------------------------------

def test_migrate_is_a_no_op_on_current_files(tmp_path):
    repo = company_repo(tmp_path / "repo")
    (repo / "brands" / "acme" / "patterns.yaml").write_text((SAMPLE / "patterns.yaml").read_text(encoding="utf-8"),
                                                            encoding="utf-8")
    (repo / "company.yaml").write_text(yaml.safe_dump({"schema_version": 1, "name": "Acme"}), encoding="utf-8")
    before = {p: p.read_bytes() for p in repo.rglob("*.yaml")}
    store = Store(company=repo)
    assert store.migrate() == [] and store.migrate("acme") == []
    assert {p: p.read_bytes() for p in repo.rglob("*.yaml")} == before
    assert not (repo / "brands" / "acme" / "history").exists()


@pytest.mark.parametrize("file", ["brands/acme/core.yaml", "brands/acme/patterns.yaml", "company.yaml"])
def test_migrate_refuses_a_newer_schema_version_and_changes_nothing(tmp_path, file):
    repo = company_repo(tmp_path / "repo")
    (repo / "brands" / "acme" / "patterns.yaml").write_text((SAMPLE / "patterns.yaml").read_text(encoding="utf-8"),
                                                            encoding="utf-8")
    (repo / "company.yaml").write_text(yaml.safe_dump({"schema_version": 1, "name": "Acme"}), encoding="utf-8")
    path = repo / file
    path.write_text(path.read_text(encoding="utf-8").replace("schema_version: 1", "schema_version: 2"), encoding="utf-8")
    before = {p: p.read_bytes() for p in repo.rglob("*.yaml")}
    with pytest.raises(BrandError, match="schema_version 2, newer than this Brand OS"):
        Store(company=repo).migrate()
    assert {p: p.read_bytes() for p in repo.rglob("*.yaml")} == before


def test_migrate_validates_every_file_before_writing_any(tmp_path, monkeypatch):
    """Audit LOW: two brands at schema 0, the second invalid after its step: migrate raises and the first file is
    unchanged with no history copy."""
    repo = company_repo(tmp_path / "repo")
    acme = repo / "brands" / "acme" / "core.yaml"
    acme.write_text(acme.read_text(encoding="utf-8").replace("schema_version: 1", "schema_version: 0"), encoding="utf-8")
    (repo / "brands" / "zeta").mkdir()
    (repo / "brands" / "zeta" / "core.yaml").write_text(yaml.safe_dump(
        {"schema_version": 0, "id": "zeta", "name": "Zeta", "version": "1.0"}), encoding="utf-8")  # no strategy
    before = acme.read_bytes()
    monkeypatch.setattr(st, "MIGRATIONS", {0: lambda data: data})
    with pytest.raises(BrandError, match="zeta"):
        Store(company=repo).migrate()
    assert acme.read_bytes() == before and not (repo / "brands" / "acme" / "history").exists()
    (repo / "brands" / "zeta" / "core.yaml").unlink()
    assert Store(company=repo).migrate() == [acme]                          # with zeta gone, acme upgrades


def test_reading_a_newer_core_names_the_upgrade(tmp_path):
    repo = company_repo(tmp_path / "repo")
    path = repo / "brands" / "acme" / "core.yaml"
    path.write_text(path.read_text(encoding="utf-8").replace("schema_version: 1", "schema_version: 2"), encoding="utf-8")
    with pytest.raises(BrandError, match="upgrade Brand OS"):
        Store(company=repo).core("acme")


def test_migrate_upgrades_an_old_file_and_keeps_the_old_text(tmp_path, monkeypatch):
    """The upgrade path, with an invented version-0 format: the step runs, the old text is kept in history/,
    and the result loads. Without a step, an old version is refused."""
    repo = company_repo(tmp_path / "repo")
    path = repo / "brands" / "acme" / "core.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    old = {**data, "schema_version": 0, "title": data.pop("name")}
    path.write_text(yaml.safe_dump(old), encoding="utf-8")
    old_text = path.read_text(encoding="utf-8")
    store = Store(company=repo)
    with pytest.raises(BrandError, match="cannot upgrade"):
        store.migrate("acme")
    monkeypatch.setattr(st, "MIGRATIONS", {0: lambda d: {**{k: v for k, v in d.items() if k != "title"}, "name": d["title"]}})
    assert store.migrate("acme") == [path]
    assert store.core("acme").name == "Acme"
    assert (repo / "brands" / "acme" / "history" / "schema-0-core.yaml").read_text(encoding="utf-8") == old_text
    assert store.history("acme") == [] and store.migrate("acme") == []
