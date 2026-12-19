"""Wave 1 golden path: a company repo with a brand and a sub-brand, used without MCP, end to end.

Integrator-owned (the CEO merges changes to it). It uses only the waist: models, Store's public methods,
review(), layout, and the CLI contract pinned in the spec (Part 2, "CLI contract"). Each test carries the lanes it
needs; the CEO removes a test's xfail marker when those lanes are merged and it passes. Wave 1 exits with no
xfail marker left in this file.
"""
import json
import shutil
from pathlib import Path

import pytest
import yaml

import brandos.store as st
from brandos import cli, layout
from brandos.models import BrandRef
from brandos.review import review
from brandos.store import BrandError, Store

PROJECT = Path(__file__).resolve().parent.parent
SAMPLE = PROJECT / "brands" / "sample" / "core.yaml"
KIDS_GLOW = "#F2C14E"


def pending(*lanes: str):
    return pytest.mark.xfail(reason=f"needs lane(s) {', '.join(lanes)}", strict=False)


def _tree(folder: Path) -> dict[str, tuple[int, int]]:
    return {p.relative_to(folder).as_posix(): (p.stat().st_mtime_ns, p.stat().st_size)
            for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.name != ".brandos.lock"}


@pytest.fixture(scope="session")
def program_copy(tmp_path_factory):
    """A temp copy of the program's data: rules, art, studio data and the sample template."""
    home = tmp_path_factory.mktemp("program-home")
    for folder in ("rules", "art", "studio"):
        shutil.copytree(PROJECT / folder, home / folder, ignore=shutil.ignore_patterns("__pycache__", "*.py"))
    shutil.copytree(PROJECT / "brands" / "sample", home / "brands" / "sample")
    return home


@pytest.fixture(autouse=True)
def hermetic(monkeypatch, program_copy):
    """Every fallback lands in a temp copy, never the repo: a discovery regression cannot write into brands/."""
    for name in ("BRANDOS_HOME", "BRANDOS_BRANDS", "BRANDOS_PROJECT", "BRANDOS_CLI", "BRANDOS_CONFIG"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("BRANDOS_HOME", str(program_copy))
    monkeypatch.setattr(st, "ROOT", program_copy)
    monkeypatch.setattr(Store.__init__, "__defaults__", (program_copy, None, None))
    before = _tree(PROJECT / "brands")
    yield
    assert _tree(PROJECT / "brands") == before, "a golden test wrote into the repo's brands/"


def inside(store: Store, folder: Path) -> Store:
    """Refuse to go on unless the store's brands are under the test's own folder."""
    assert store.brands_dir.resolve().is_relative_to(folder.resolve()), store.brands_dir
    return store


@pytest.fixture
def acme(tmp_path, monkeypatch):
    """A company repo: brandos.toml, company.yaml, acme (the sample's values) and acme-kids extending it."""
    root = tmp_path / "acme-brand"
    (root / ".git").mkdir(parents=True)          # the walk upward stops here
    (root / "brandos.toml").write_text('schema_version = 1\n[rules]\noff = ["use-approved-values"]\n', encoding="utf-8")
    (root / "company.yaml").write_text(yaml.safe_dump({"schema_version": 1, "name": "Acme", "people": [
        {"id": "chirag", "name": "Chirag", "role": "founder"},
        {"id": "priya", "name": "Priya", "role": "designer", "type": "freelance", "brands": ["acme-kids"]}]}), encoding="utf-8")
    parent = yaml.safe_load(SAMPLE.read_text(encoding="utf-8"))
    parent.update(id="acme", name="Acme")
    (root / "brands" / "acme").mkdir(parents=True)
    (root / "brands" / "acme" / "core.yaml").write_text(yaml.safe_dump(parent, sort_keys=False), encoding="utf-8")
    child = {"schema_version": 1, "id": "acme-kids", "name": "Acme Kids", "version": "0.1", "extends": "acme",
             "colors": {"glow": {"value": KIDS_GLOW, "role": "support", "status": "flexible", "reason": "Brighter for kids"}}}
    (root / "brands" / "acme-kids").mkdir(parents=True)
    (root / "brands" / "acme-kids" / "core.yaml").write_text(yaml.safe_dump(child, sort_keys=False), encoding="utf-8")
    (root / "brands" / "acme" / "projects" / "spring-2027").mkdir(parents=True)
    (root / "work").mkdir()
    monkeypatch.chdir(root / "work")
    return root


@pending("C")
def test_company_root_is_found_from_below(acme):
    """FR-P0-06: the nearest folder upward holding brandos.toml; its brands/ folder holds the brands."""
    assert layout.find_company_root() == acme
    store = Store()
    assert store.company_root == acme and store.brands_dir == acme / "brands"
    assert store.brands() == ["acme", "acme-kids"]
    assert store.projects("acme") == ["spring-2027"]                 # FR-P0-07


@pending("B", "C")
def test_company_settings_and_people_load(acme):
    """FR-P0-03, FR-P0-05."""
    store = Store()
    assert store.config.rules.off == ["use-approved-values"]
    assert "use-approved-values" not in {r.id for r in store.rules()}
    people = store.company().people
    assert [p.role for p in people] == ["founder", "designer"]


@pending("C")
def test_sub_brand_reads_resolved_and_file_stays_partial(acme):
    """FR-P0-08, FR-P0-10, and the spec's acceptance example for get_tokens acme-kids."""
    store = Store()
    kids = store.core("acme-kids")
    assert kids.colors["lead"].value == "#1F5C4A" and kids.colors["glow"].value == KIDS_GLOW
    assert kids.extends == "acme" and kids.version == "0.1"
    assert store.lineage("acme-kids") == [BrandRef(id="acme-kids", version="0.1"), BrandRef(id="acme", version="1.0")]
    on_disk = yaml.safe_load((acme / "brands" / "acme-kids" / "core.yaml").read_text(encoding="utf-8"))
    assert "lead" not in on_disk["colors"] and "strategy" not in on_disk


@pending("C")
def test_sub_brand_changes_touch_only_the_child(acme):
    """FR-P0-09: an inherited locked item stays locked; an approved change lands in the child file only."""
    store = inside(Store(), acme)
    with pytest.raises(BrandError, match="locked"):
        store.propose("acme-kids", "colors.lead", "#225F4D", "Softer for kids", [], "test")
    p = store.propose("acme-kids", "voice.tone", "Playful and kind", "Kids", [], "test")
    store.approve("acme-kids", p.id, "tester")                        # a temp repo: no real brand is approved
    on_disk = yaml.safe_load((acme / "brands" / "acme-kids" / "core.yaml").read_text(encoding="utf-8"))
    assert on_disk["extends"] == "acme" and set(on_disk["voice"]) == {"tone"} and "lead" not in on_disk["colors"]
    assert store.core("acme").voice["tone"].value != "Playful and kind"


@pending("B", "C")
def test_review_uses_resolved_view_and_company_settings(acme):
    """FR-P0-03, FR-P0-10, BR-P0-02: the library and the CLI give one result, and no finding cites an off rule."""
    store = Store()
    result = review(store, "acme-kids", colors=["#123456", KIDS_GLOW])
    assert not [f for f in result["code_findings"] if f["rule"] == "use-approved-values"]
    assert result["lineage"] == [{"id": "acme-kids", "version": "0.1"}, {"id": "acme", "version": "1.0"}]


@pending("B", "C", "D")
def test_cli_review_matches_the_library(acme, capsys):
    """FR-P0-13, BR-P0-02."""
    store = Store()
    expected = review(store, "acme-kids", colors=["#123456"])
    assert cli.main(["review", "acme-kids", "--colors", "#123456", "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out) == expected


@pending("B", "C", "D")
def test_validate_names_cycles_and_bad_roles(acme, capsys):
    """FR-P0-05, FR-P0-08 and the spec's acceptance examples."""
    inside(Store(), acme)
    for a, b in (("loop-a", "loop-b"), ("loop-b", "loop-a")):
        (acme / "brands" / a).mkdir()
        (acme / "brands" / a / "core.yaml").write_text(yaml.safe_dump(
            {"schema_version": 1, "id": a, "name": a, "version": "0.1", "extends": b}), encoding="utf-8")
    assert cli.main(["validate", "loop-a"]) == 1
    err = capsys.readouterr()
    assert "loop-a" in err.out + err.err and "loop-b" in err.out + err.err
    data = yaml.safe_load((acme / "company.yaml").read_text(encoding="utf-8"))
    data["people"][0]["role"] = "boss"
    (acme / "company.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
    assert cli.main(["validate"]) == 1
    assert "creative-director" in "".join(capsys.readouterr())


@pending("B", "C", "D")
def test_init_then_validate_in_an_empty_folder(tmp_path, monkeypatch):
    """FR-P0-11, FR-P0-12, FR-P0-14: a new company repo validates, a sub-brand can be added, migrate is a no-op."""
    target = tmp_path / "new-co"
    target.mkdir()
    monkeypatch.chdir(target)
    assert cli.main(["init", "acme", "--name", "Acme"]) == 0
    inside(Store(), target)
    for path in ("brandos.toml", "company.yaml", "brands/acme/core.yaml", "brands/acme/patterns.yaml",
                 "brands/acme/projects", "rules/README.md", ".github/workflows/brand.yml", "CODEOWNERS", "README.md"):
        assert (target / path).exists(), path
    assert cli.main(["validate", "acme"]) == 0
    assert cli.main(["brand", "new", "acme-kids", "--extends", "acme"]) == 0
    assert cli.main(["validate", "acme-kids"]) == 0
    assert Store().migrate() == []
    assert cli.main(["init", "acme"]) != 0                            # refuses a non-empty target


BRAND_FILES = ("core.yaml", "patterns.yaml", "decisions.yaml", "company.yaml")


@pending("C", "D")
def test_init_writes_brand_files_only_through_the_store(tmp_path, monkeypatch):
    """BR-P0-04, ADR-006: every file init and brand new write is listed; brand files and company.yaml come only
    from store.py's writers, scaffold.py writes the rest."""
    written: list[Path] = []
    for name in ("_write", "_write_new"):
        real = getattr(st, name)

        def record(path, *args, _real=real, **kwargs):
            written.append(Path(path).resolve())
            return _real(path, *args, **kwargs)
        monkeypatch.setattr(st, name, record)
    target = tmp_path / "new-co"
    target.mkdir()
    monkeypatch.chdir(target)
    assert cli.main(["init", "acme", "--name", "Acme"]) == 0
    assert cli.main(["brand", "new", "acme-kids", "--extends", "acme"]) == 0
    files = {p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file() and p.name != ".brandos.lock"}
    by_store = {p.relative_to(target.resolve()).as_posix() for p in written}
    brand = {f for f in files if f.endswith(BRAND_FILES) or "/history/" in f or "/proposals/" in f}
    assert brand == {"company.yaml", "brands/acme/core.yaml", "brands/acme/patterns.yaml", "brands/acme-kids/core.yaml"}
    assert brand <= by_store
    assert files - by_store == {"brandos.toml", "rules/README.md", ".github/workflows/brand.yml", "CODEOWNERS",
                                "README.md"}
    assert (target / "brands" / "acme" / "projects").is_dir()
