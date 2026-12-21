"""The command line (lane D): init, brand new, review, validate and migrate in a company repo.

FR-P0-05 (CLI side), FR-P0-10 (CLI side), FR-P0-11, FR-P0-12, FR-P0-13, FR-P0-14 (CLI side), BR-P0-01, BR-P0-02,
BR-P0-04. Every repo here is a temp folder and the program data is a temp copy, so no command can write into the
repo's brands/.
"""
import json
import re
import shutil
from pathlib import Path

import pytest
import yaml

import brandos.store as st
from brandos import cli, config
from brandos.models import Config
from brandos.review import review
from brandos.store import Store
from brandos.studio.engine import Studio
from brandos.studio.models import Submission

PROJECT = Path(__file__).resolve().parent.parent
SAMPLE = PROJECT / "brands" / "sample" / "core.yaml"
ROLES = ("founder", "creative-director", "brand-manager", "designer", "agency", "ai-agent")
HOSTILE = "Acme](javascript:alert(1)) <img src=x onerror=1>"  # the Wave 2 auditor's input
NON_BRAND_FILES = {"brandos.toml", "rules/README.md", ".github/workflows/brand.yml", "CODEOWNERS", "README.md", ".gitignore",
                   "brands/acme/projects/.gitkeep"}


@pytest.fixture(scope="session")
def program_copy(tmp_path_factory):
    home = tmp_path_factory.mktemp("program-home")
    for folder in ("rules", "art", "studio"):
        shutil.copytree(PROJECT / folder, home / folder, ignore=shutil.ignore_patterns("__pycache__", "*.py"))
    shutil.copytree(PROJECT / "brands" / "sample", home / "brands" / "sample")
    return home


@pytest.fixture(autouse=True)
def hermetic(monkeypatch, program_copy, tmp_path_factory):
    """No BRANDOS_* settings from the shell, the program data from a temp copy, and an empty current folder."""
    for name in ("BRANDOS_HOME", "BRANDOS_BRANDS", "BRANDOS_PROJECT", "BRANDOS_CLI", "BRANDOS_CONFIG"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("BRANDOS_HOME", str(program_copy))
    monkeypatch.setattr(st, "ROOT", program_copy)
    monkeypatch.setattr(Store.__init__, "__defaults__", (program_copy, None, None))
    monkeypatch.chdir(tmp_path_factory.mktemp("cwd"))
    config._cache.clear()


def files_in(folder: Path) -> dict[str, str]:
    return {p.relative_to(folder).as_posix(): p.read_text(encoding="utf-8") for p in folder.rglob("*")
            if p.is_file() and p.name != ".brandos.lock"}


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A company repo made by brandos init, with the current folder inside it."""
    target = tmp_path / "acme-brand"
    (target / ".git").mkdir(parents=True)  # git init first is the usual order; the discovery walk stops here
    monkeypatch.chdir(target)
    assert cli.main(["init", "acme", "--name", "Acme"]) == 0
    return target


def unescaped_markdown(text: str) -> list[str]:
    """Markdown-active characters in text that are not escaped with a backslash."""
    return re.findall(r"(?<!\\)[`*_\[\]<>#|!]", text)


def settings(root: Path, text: str) -> None:
    (root / "brandos.toml").write_text(text, encoding="utf-8")


def people(root: Path, entries: list[dict]) -> None:
    (root / "company.yaml").write_text(yaml.safe_dump({"schema_version": 1, "name": "Acme", "people": entries}),
                                       encoding="utf-8")


# --- FR-P0-11: brandos init ---------------------------------------------------------------------------------

def test_init_lays_out_a_company_repo(repo, capsys):
    """Every file init makes, and each one is what Brand OS reads back: settings, people, the brand."""
    assert set(files_in(repo)) == NON_BRAND_FILES | {"company.yaml", "brands/acme/core.yaml", "brands/acme/patterns.yaml"}
    assert [p.name for p in (repo / "brands/acme/projects").iterdir()] == [".gitkeep"]  # git keeps no empty folder
    assert (repo / "rules").is_dir()
    store = Store()
    assert store.company_root == repo and store.brands() == ["acme"]
    assert store.config == Config(rules={"folders": ["rules"]})  # today's defaults, plus the company rule folder
    company = store.company()
    assert company.name == "Acme" and [(p.id, p.role) for p in company.people] == [("founder", "founder")]
    core = store.core("acme")
    assert (core.id, core.name, core.version) == ("acme", "Acme", "0.1")
    assert store.patterns("acme").patterns == [] and store.projects("acme") == []


def test_init_names_the_brand_from_its_id_when_no_name_is_given(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["init", "acme-kids"]) == 0
    assert Store().core("acme-kids").name == "Acme Kids" and Store().company().name == "Acme Kids"


def test_init_refuses_a_non_empty_folder_and_writes_nothing(tmp_path, monkeypatch, capsys):
    (tmp_path / "notes.txt").write_text("mine", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert cli.main(["init", "acme"]) == 1
    assert "not empty" in capsys.readouterr().err
    assert files_in(tmp_path) == {"notes.txt": "mine"}


def test_init_twice_refuses_and_leaves_the_repo_as_it_was(repo, capsys):
    before = files_in(repo)
    assert cli.main(["init", "other"]) == 1
    assert "not empty" in capsys.readouterr().err and files_in(repo) == before


def test_init_refuses_a_folder_inside_a_company_repo(repo, monkeypatch, capsys):
    """A nested repo would take over discovery for everything below it, splitting one company's brands in two."""
    inner = repo / "work" / "new-co"
    inner.mkdir(parents=True)
    monkeypatch.chdir(inner)
    assert cli.main(["init", "other"]) == 1
    assert f"inside the company repo at {repo}" in capsys.readouterr().err and list(inner.iterdir()) == []


def test_init_refuses_while_brandos_config_names_another_repo(repo, tmp_path, monkeypatch, capsys):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.setenv("BRANDOS_CONFIG", str(repo / "brandos.toml"))
    monkeypatch.chdir(elsewhere)
    assert cli.main(["init", "other"]) == 1
    assert "BRANDOS_CONFIG" in capsys.readouterr().err and list(elsewhere.iterdir()) == []


@pytest.mark.parametrize("argv, message", [
    (["init", "Acme Co"], "not a valid brand id"),
    (["init", "a" * 81], "at most 80 characters"),  # passes store.SLUG, refused by the schema's Slug
    (["init", "acme", "--name", "A" * 501], "name"),  # over company.yaml's single-line name limit
    (["init", "acme", "--name", "Two\nlines"], "name"),
])
def test_init_refuses_a_bad_id_or_name_before_writing(tmp_path, monkeypatch, capsys, argv, message):
    """Audit finding: an 81-character id used to fail in Store.new after company.yaml was written, leaving a folder
    a second init refused."""
    monkeypatch.chdir(tmp_path)
    assert cli.main(argv) == 1
    assert message in capsys.readouterr().err and list(tmp_path.iterdir()) == []


def test_init_refuses_a_folder_below_a_company_repo_without_git(tmp_path, monkeypatch, capsys):
    """Discovery stops at the git root, but a nested repo is refused with or without one."""
    outer = tmp_path / "outer"
    inner = outer / "a" / "b"
    inner.mkdir(parents=True)
    settings(outer, "schema_version = 1\n")
    monkeypatch.chdir(inner)
    assert cli.main(["init", "acme"]) == 1
    assert f"inside the company repo at {outer}" in capsys.readouterr().err and list(inner.iterdir()) == []


def test_init_escapes_markdown_in_the_readme(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["init", "acme", "--name", HOSTILE]) == 0
    readme = (tmp_path / "README.md").read_text(encoding="utf-8")
    heading = readme.splitlines()[0]
    assert heading.startswith("# ") and unescaped_markdown(heading[2:]) == []
    assert "<img" not in readme.replace("\\<img", "") and not re.search(r"(?<!\\)\]\(", readme)
    assert Store().company().name == HOSTILE  # the YAML keeps the name exactly as given


def test_init_workflow_runs_brandos_validate_and_a_new_repo_passes_it(repo, capsys):
    """The CI workflow runs `brandos validate`, and that command passes on the repo init just made."""
    workflow = yaml.safe_load((repo / ".github/workflows/brand.yml").read_text(encoding="utf-8"))
    runs = [step.get("run") for job in workflow["jobs"].values() for step in job["steps"]]
    assert "brandos validate" in runs
    capsys.readouterr()
    assert cli.main(["validate"]) == 0
    out = capsys.readouterr().out
    assert "people: 1 in company.yaml" in out and "Acme v0.1: core.yaml is valid" in out


def test_codeowners_covers_brands_and_company_yaml(repo):
    rules = {}
    for line in (repo / "CODEOWNERS").read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            pattern, *owners = line.split()
            rules[pattern] = owners
    assert rules.get("/brands/**") and rules.get("/company.yaml")
    assert all(o.startswith("@") for owners in rules.values() for o in owners)


# --- FR-P0-12: brandos brand new ----------------------------------------------------------------------------

def test_brand_new_adds_a_sub_brand_holding_only_extends_and_name(repo, capsys):
    assert cli.main(["brand", "new", "acme-kids", "--extends", "acme", "--name", "Acme for Kids"]) == 0
    on_disk = yaml.safe_load((repo / "brands/acme-kids/core.yaml").read_text(encoding="utf-8"))
    assert on_disk == {"schema_version": 1, "id": "acme-kids", "name": "Acme for Kids", "version": "0.1", "extends": "acme"}
    assert [p.name for p in (repo / "brands/acme-kids/projects").iterdir()] == [".gitkeep"]
    assert not (repo / "brands/acme-kids/patterns.yaml").exists()  # the parent's patterns apply (FR-P0-08)
    assert Store().core("acme-kids").colors == Store().core("acme").colors


def test_brand_new_adds_a_main_brand_from_the_template(repo):
    assert cli.main(["brand", "new", "zest"]) == 0
    core = Store().core("zest")
    assert (core.name, core.extends) == ("Zest", None) and core.colors
    assert (repo / "brands/zest/projects/.gitkeep").is_file() and Store().projects("zest") == []


def test_brand_new_refuses_an_existing_id_and_leaves_it_alone(repo, capsys):
    assert cli.main(["brand", "new", "acme-kids", "--extends", "acme"]) == 0
    before = files_in(repo)
    for argv in (["brand", "new", "acme"], ["brand", "new", "acme-kids", "--extends", "acme", "--name", "Other"]):
        assert cli.main(argv) == 1
        assert "already exists" in capsys.readouterr().err and files_in(repo) == before


def test_brand_new_refuses_an_unknown_parent(repo, capsys):
    assert cli.main(["brand", "new", "acme-kids", "--extends", "nobody"]) == 1
    assert "nobody" in capsys.readouterr().err and not (repo / "brands/acme-kids").exists()


def test_brand_new_refuses_brandos_brands_inside_a_company_repo(repo, tmp_path, monkeypatch, capsys):
    """brand new writes only to <company root>/brands. BRANDOS_BRANDS alone hides the repo from the store; with
    BRANDOS_CONFIG too the store sees the repo but another brands folder. Both are refused naming both folders."""
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.setenv("BRANDOS_BRANDS", str(elsewhere))
    expected = (f"BRANDOS_BRANDS points to {elsewhere} but the company repo at {repo} keeps brands in "
                f"{repo / 'brands'}; unset it")
    assert cli.main(["brand", "new", "zest"]) == 1
    err = capsys.readouterr().err
    assert expected in err and "no company repo here" not in err
    monkeypatch.setenv("BRANDOS_CONFIG", str(repo / "brandos.toml"))
    assert cli.main(["brand", "new", "zest"]) == 1
    assert expected in capsys.readouterr().err
    assert list(elsewhere.iterdir()) == [] and not (repo / "brands/zest").exists()


def test_brand_new_outside_a_company_repo_refuses_and_writes_nothing(tmp_path, monkeypatch, capsys):
    """Without a company root the brands folder would be the bundled one: brand new must not write there."""
    monkeypatch.chdir(tmp_path)
    assert cli.main(["brand", "new", "acme"]) == 1
    assert "brandos init" in capsys.readouterr().err and list(tmp_path.iterdir()) == []


def test_new_refuses_inside_a_company_repo_and_points_to_brand_new(repo, monkeypatch, capsys):
    """`brandos new` is for one project's .brand-os/brands. In a company repo, even from a subfolder, it would write
    a second brands folder the repo never reads: it refuses with exit 1 and names `brandos brand new`."""
    before = files_in(repo)
    (repo / "docs").mkdir()
    monkeypatch.chdir(repo / "docs")
    assert cli.main(["new", "zest", "Zest"]) == 1
    assert "brandos brand new zest" in capsys.readouterr().err
    assert not (repo / "docs").joinpath(".brand-os").exists() and files_in(repo) == before


# --- FR-P0-13, BR-P0-02: brandos review ---------------------------------------------------------------------

@pytest.mark.parametrize("extra, options", [
    ({}, []),
    ({"engine": "ui"}, ["--engine", "ui"]),
    ({"stage": "define"}, ["--stage", "define"]),
    ({"engine": "advertising", "stage": "launch"}, ["--engine", "advertising", "--stage", "launch"]),
])
def test_review_json_is_exactly_the_library_result(repo, capsys, extra, options):
    """Every review_design input has a flag, so the CLI gives the library's result for each (BR-P0-02)."""
    args = dict(colors=["#1F5C4A", "#123456"], fonts=["Comic Sans", "Inter"], size="1080x1080")
    expected = review(Store(), "acme", **args, **extra)
    assert cli.main(["review", "acme", "--colors", "#1F5C4A", "#123456", "--fonts", "Comic Sans", "Inter", "--size", "1080x1080",
                     *options, "--format", "json"]) == 1  # #123456 is not a brand color: a code error
    assert json.loads(capsys.readouterr().out) == expected


def test_review_engine_and_stage_change_the_rules_to_judge(repo, capsys):
    """Without this the parametrized test above could pass with the flags ignored."""
    def judged(*options):
        assert cli.main(["review", "acme", "--colors", "#1F5C4A", *options, "--format", "json"]) == 0
        return {r["id"] for r in json.loads(capsys.readouterr().out)["judge_now"]}
    assert judged() != judged("--stage", "define") and judged("--stage", "launch") != judged("--stage", "launch", "--engine", "ui")


def test_review_parses_pairs_like_the_mcp_tool(repo, capsys):
    from brandos.models import DesignPair
    expected = review(Store(), "acme", pairs=[DesignPair(foreground="#E8A33D", background="#FAF6EE", use="ui")])
    assert cli.main(["review", "acme", "--pairs", "#E8A33D:#FAF6EE:ui", "--format", "json"]) == int(
        not expected["passed_code_checks"])
    assert json.loads(capsys.readouterr().out) == expected


def test_review_exit_code_follows_the_code_checks(repo, capsys):
    assert cli.main(["review", "acme", "--colors", "#1F5C4A"]) == 0
    assert cli.main(["review", "acme", "--pairs", "#E8A33D:#FAF6EE"]) == 1  # 2.0:1 for text
    out = capsys.readouterr().out
    assert "ERROR readable-contrast" in out and "Failed." in out


def test_review_markdown_names_the_lineage_findings_and_what_was_not_checked(repo, capsys):
    assert cli.main(["brand", "new", "acme-kids", "--extends", "acme"]) == 0
    capsys.readouterr()
    assert cli.main(["review", "acme-kids", "--colors", "#123456"]) == 1
    out = capsys.readouterr().out
    assert out.startswith("# Review of acme-kids v0.1")
    assert "Reads from: acme-kids v0.1, acme v0.1" in out
    assert "ERROR use-approved-values" in out
    assert "## Not checked" in out and "anything in the work itself" in out


def test_review_obeys_rules_switched_off_in_brandos_toml(repo, capsys):
    """The spec's acceptance example: with a rule off, no finding cites it, so the same input now passes."""
    settings(repo, 'schema_version = 1\n[rules]\noff = ["use-approved-values"]\n')
    assert cli.main(["review", "acme", "--colors", "#123456", "--format", "json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["code_findings"] == [] and "use-approved-values" not in json.dumps(result["judge_now"])


@pytest.mark.parametrize("args, message", [
    (["--pairs", "#E8A33D"], "FOREGROUND:BACKGROUND"),
    (["--pairs", "#E8A33D:nothex"], "pairs[0]"),
    (["--pattern", "nope"], "no pattern 'nope'"),
    (["--size", "big"], "width x height"),
])
def test_review_refuses_bad_input_with_a_message(repo, capsys, args, message):
    assert cli.main(["review", "acme", *args]) == 2
    assert message in capsys.readouterr().err


def test_review_exit_codes_tell_a_failed_check_from_an_error(repo, capsys):
    """1: a code check failed. 2: bad input or a Brand OS error (unknown brand, bad pair, bad settings)."""
    assert cli.main(["review", "acme", "--colors", "#1F5C4A"]) == 0
    assert cli.main(["review", "acme", "--colors", "#123456"]) == 1
    assert cli.main(["review", "nope", "--colors", "#1F5C4A"]) == 2
    assert cli.main(["review", "acme", "--pairs", "#E8A33D:#FAF6EE:headline"]) == 2
    settings(repo, 'schema_version = 1\n[rules]\noff = ["no-such-rule"]\n')
    assert cli.main(["review", "acme", "--colors", "#1F5C4A"]) == 2
    assert "no-such-rule" in capsys.readouterr().err
    with pytest.raises(SystemExit) as usage:
        cli.main(["review", "acme", "--engine", "radio"])
    assert usage.value.code == 2


def test_validate_exit_codes(repo, capsys):
    """1: a brand or the settings are invalid (the check failed). 2: a usage error."""
    assert cli.main(["validate", "acme"]) == 0
    (repo / "brands/acme/core.yaml").write_text("schema_version: 1\nid: acme\n", encoding="utf-8")
    assert cli.main(["validate", "acme"]) == 1 and cli.main(["validate"]) == 1
    with pytest.raises(SystemExit) as usage:
        cli.main(["validate", "acme", "extra"])
    assert usage.value.code == 2


def test_help_lists_the_exit_codes(capsys):
    for argv in (["--help"], ["review", "--help"]):
        with pytest.raises(SystemExit):
            cli.main(argv)
        out = capsys.readouterr().out
        assert "exit codes:" in out and "1  a check failed" in out and "2  usage error or bad input" in out


def test_review_markdown_escapes_brand_supplied_text(repo, capsys):
    """Pattern text and values read from a design cannot become a link, an image or HTML in the Markdown."""
    (repo / "brands/acme/patterns.yaml").write_text(yaml.safe_dump({"schema_version": 1, "version": "0.1", "patterns": [
        {"id": "post", "name": HOSTILE, "engine": "advertising", "tasks": ["post"], "channels": ["web"], "status": "flexible",
         "reason": "Test", "colors": ["lead"], "fonts": ["display"], "must": [HOSTILE]}]}), encoding="utf-8")
    assert cli.main(["review", "acme", "--pattern", "post", "--fonts", HOSTILE]) == 1
    out = capsys.readouterr().out
    hostile = [line for line in out.splitlines() if "javascript" in line]
    assert len(hostile) >= 3  # the pattern's name, its must line and the unknown-font finding
    assert not [line for line in hostile if re.search(r"(?<!\\)(\]\(|<img)", line)]


# --- FR-P0-05, FR-P0-03: brandos validate -------------------------------------------------------------------

def test_validate_without_a_brand_reads_company_yaml(repo, capsys):
    people(repo, [{"id": "chirag", "name": "Chirag", "role": "founder"},
                  {"id": "priya", "name": "Priya", "role": "designer", "brands": ["acme"]}])
    assert cli.main(["validate"]) == 0
    assert "people: 2 in company.yaml" in capsys.readouterr().out
    people(repo, [{"id": "priya", "name": "Priya", "role": "designer", "brands": ["acme-shoes"]}])
    assert cli.main(["validate"]) == 1
    assert "acme-shoes" in capsys.readouterr().out
    people(repo, [{"id": "priya", "name": "Priya", "role": "boss"}])
    assert cli.main(["validate"]) == 1
    out = capsys.readouterr().out
    assert all(role in out for role in ROLES)


def test_validate_with_a_brand_does_not_need_company_yaml(repo, capsys):
    people(repo, [{"id": "priya", "name": "Priya", "role": "boss"}])
    assert cli.main(["validate", "acme"]) == 0
    assert "people" not in capsys.readouterr().out


def test_validate_fails_on_an_unknown_rule_id_in_brandos_toml(repo, capsys):
    """Carry-in from the Wave 1 audit: validate loads the rules, so a typo in rules.off fails loudly."""
    settings(repo, 'schema_version = 1\n[rules]\noff = ["use-aproved-values"]\n')
    for argv in (["validate"], ["validate", "acme"]):
        assert cli.main(argv) == 1
        assert "use-aproved-values" in capsys.readouterr().out


def test_validate_fails_on_a_bad_company_rule(repo, capsys):
    (repo / "rules" / "ours.yaml").write_text("- id: Not A Slug\n", encoding="utf-8")
    assert cli.main(["validate"]) == 1
    assert "ERROR   settings" in capsys.readouterr().out


def test_validate_checks_the_palette_with_the_company_thresholds(repo, capsys):
    """alert on paper is 6.06:1: it passes WCAG AA text (4.5) and fails a company minimum of 7."""
    assert cli.main(["validate", "acme"]) == 0
    settings(repo, "schema_version = 1\n[thresholds.contrast]\ntext = 7.0\n")
    assert cli.main(["validate", "acme"]) == 1
    assert "readable-contrast" in capsys.readouterr().out


def test_validate_names_the_parent_of_a_sub_brand(repo, capsys):
    assert cli.main(["brand", "new", "acme-kids", "--extends", "acme"]) == 0
    capsys.readouterr()
    assert cli.main(["validate", "acme-kids"]) == 0
    assert "Acme Kids v0.1, extends acme v0.1: core.yaml is valid" in capsys.readouterr().out


def test_validate_every_brand_reports_each_broken_one_and_goes_on(repo, capsys):
    (repo / "brands/broken").mkdir()
    (repo / "brands/broken/core.yaml").write_text("schema_version: 1\nid: broken\n", encoding="utf-8")
    assert cli.main(["brand", "new", "zest"]) == 0
    capsys.readouterr()
    assert cli.main(["validate"]) == 1
    out = capsys.readouterr().out
    assert "ERROR   broken:" in out and "Acme v0.1: core.yaml is valid" in out and "Zest v0.1: core.yaml is valid" in out


# --- FR-P0-14: brandos migrate ------------------------------------------------------------------------------

def test_migrate_is_a_no_op_on_current_files(repo, capsys):
    before = files_in(repo)
    assert cli.main(["migrate"]) == 0 and cli.main(["migrate", "acme"]) == 0
    assert "nothing changed" in capsys.readouterr().out and files_in(repo) == before


@pytest.mark.parametrize("version, message", [(2, "newer than this Brand OS reads"), (0, "cannot upgrade")])
def test_migrate_refuses_versions_it_cannot_upgrade_and_changes_nothing(repo, capsys, version, message):
    data = yaml.safe_load((repo / "company.yaml").read_text(encoding="utf-8"))
    (repo / "company.yaml").write_text(yaml.safe_dump({**data, "schema_version": version}), encoding="utf-8")
    before = files_in(repo)
    assert cli.main(["migrate"]) == 1
    assert message in capsys.readouterr().err and files_in(repo) == before


# --- FR-P0-03 in the studio: an art flag never cites a switched-off rule ------------------------------------

def art_flags(store: Store) -> list[str]:
    """warli is a living tradition (flag cultural) and the deliverable names no culture."""
    return Studio(store)._art_flags(None, Submission(sections={"summary": "Art"}, art={"style": "warli"}))


def test_studio_art_flags_drop_a_switched_off_tradition_rule(repo):
    assert any("work-with-tradition-makers" in f for f in art_flags(Store()))
    settings(repo, 'schema_version = 1\n[rules]\noff = ["work-with-tradition-makers"]\n')
    assert art_flags(Store()) == []


# --- FR-BB-09: approve shows every change of a change set (lane E's screen, replacing CR-7 Amendment 1's) --------

def test_approve_shows_every_change_of_a_change_set_before_the_typed_id(repo, monkeypatch, capsys):
    """Audit item 10: a person sees op, path, old, new, reason and evidence of each change before typing the id, and
    which changes touch a locked item. Preview is replaced with a fixed set of every op; nothing is approved.
    tests/test_cli_builder.py approves a real set through the same screen."""
    from brandos.models import ChangeSet
    cs = ChangeSet.model_validate({
        "kind": "change_set", "id": "p0007", "reason": "New palette", "proposed_by": "agent",
        "created": "2026-12-19T12:00:00+00:00", "base_version": "1.0", "changes": [
            {"op": "set", "path": "colors.lead", "value": "#2A6F4E", "old": "#1F5C4A", "evidence": ["Founder's answers"],
             "reason": "Deeper green"},
            {"op": "remove", "path": "colors.glow",
             "old": {"value": "#E8A33D", "role": "support", "status": "flexible", "reason": "Lamplight"}},
            {"op": "add", "path": "colors.sky",
             "item": {"value": "#DCE9F2", "role": "support", "status": "flexible", "reason": "Air"}},
            {"op": "replace", "path": "pairs", "value": [{"foreground": "ink", "background": "sky", "use": "text"}],
             "old": [{"foreground": "ink", "background": "glow", "use": "text"}]},
            {"op": "set", "path": "name", "value": "Lumen", "old": "Acme"}]})
    store = Store()
    monkeypatch.setattr(Store, "preview", lambda self, b, pid: (cs, store.core("acme"), "locked", []))
    monkeypatch.setattr(Store, "approve", lambda *a, **k: pytest.fail("approve must wait for the typed id"))
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt="": "no")
    assert cli.main(["approve", "acme", "p0007"]) == 1
    out = capsys.readouterr().out
    shown = out[: out.index("Nothing changed.")]
    for text in ("5 changes", "set     colors.lead", '"#1F5C4A"', '"#2A6F4E"', "Founder's answers",
                 "remove  colors.glow", '"#E8A33D" (support, flexible)', "(removed)",
                 "add     colors.sky", '"#DCE9F2" (support, flexible)',
                 "replace pairs", "ink on glow (text)", "ink on sky (text)",
                 "set     name", '"Acme"', '"Lumen"', "New palette",
                 "colors.lead (locked)", 'reason    "Deeper green"', 'reason    "Air"'):
        assert text in shown, text
    assert "colors.glow (locked)" not in shown and shown.count("reason    ") == 2  # a set without a reason keeps it
