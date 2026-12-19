"""Brand assets in the kernel: rival and logo records, logo bytes, starter patterns, and change sets shown where
only proposals were known (FR-BB-07, 08, 11, 12, 13 store side; BR-BB-01, BR-BB-06; ADR-009; lane A).

Every brand lives in a temp folder; the program data is read from the repo and never written.
"""
import ast
import os
import shutil
from pathlib import Path

import pytest
import yaml

import brandos.store as st
from brandos import cli
from brandos.models import Logo, LogoVersion, Patterns, Rival, RivalExample
from brandos.store import BrandError, Store
from brandos.studio.dashboard import render
from brandos.studio.engine import Studio

PROJECT = Path(__file__).resolve().parent.parent
BRANDS = pytest.mark.parametrize("brand", ["sample", "kids"])
PNG = b"\x89PNG\r\n\x1a\nnot really an image"
SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10" fill="#1F5C4A"/></svg>'


@pytest.fixture(autouse=True)
def hermetic(monkeypatch, tmp_path):
    for name in ("BRANDOS_HOME", "BRANDOS_BRANDS", "BRANDOS_PROJECT", "BRANDOS_CLI", "BRANDOS_CONFIG"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)


@pytest.fixture
def store(tmp_path) -> Store:
    """sample (a main brand) and kids, a sub-brand of it holding nothing of its own."""
    brands = tmp_path / "brands"
    (brands / "sample").mkdir(parents=True)
    shutil.copy(PROJECT / "brands" / "sample" / "core.yaml", brands / "sample" / "core.yaml")
    s = Store(root=PROJECT, brands=brands)
    s.new("kids", "Kids", extends="sample")
    return s


@pytest.fixture
def incoming(tmp_path) -> Path:
    """A person's own folder of files to copy in."""
    folder = tmp_path / "incoming"
    folder.mkdir()
    (folder / "ad.png").write_bytes(PNG)
    (folder / "logo.svg").write_bytes(SVG)
    return folder


def files(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*")
            if p.is_file() and p.name != ".brandos.lock"}


def rival(rid: str = "northlight", **kw) -> Rival:
    return Rival(**{"schema_version": 1, "id": rid, "name": rid.title(), "lead_color": "#1D3F8F", **kw})


def example(**kw) -> RivalExample:
    fields = {"kind": "ad", "source": "https://northlight.example/spring", "seen": "2026-12-01", "added_by": "person"}
    return RivalExample(**{**fields, **kw})


def version(vid: str = "full", file: str = "logo.svg", **kw) -> LogoVersion:
    return LogoVersion(id=vid, kind=kw.pop("kind", "full-color"), file=file, **kw)


# --- rivals: writers ----------------------------------------------------------------------------------------

@BRANDS
def test_add_rival_writes_the_record_in_the_brands_own_folder(store, brand):
    path = store.add_rival(brand, rival(site="https://northlight.example"))
    assert path == store.folder(brand) / "rivals" / "northlight" / "rival.yaml"
    assert Rival.model_validate(yaml.safe_load(path.read_text(encoding="utf-8"))) == rival(site="https://northlight.example")
    assert [r.id for r in store.rivals(brand)] == ["northlight"]


@BRANDS
def test_add_rival_refuses_an_existing_id(store, brand):
    store.add_rival(brand, rival())
    before = files(store.folder(brand))
    with pytest.raises(BrandError, match="already exists"):
        store.add_rival(brand, rival(lead_color="#000000"))
    assert files(store.folder(brand)) == before


def test_add_rival_refuses_a_file_example_it_cannot_copy(store):
    with pytest.raises(BrandError, match="add_rival_example"):
        store.add_rival("sample", rival(examples=[example(file="ad.png")]))
    assert not (store.folder("sample") / "rivals").exists()


@BRANDS
def test_add_rival_example_copies_a_file_and_a_link_needs_none(store, brand, incoming):
    store.add_rival(brand, rival())
    by_file = example(file="ad.png")
    by_link = example(link="https://northlight.example/post/1", kind="post")
    store.add_rival_example(brand, "northlight", by_file, incoming / "ad.png")
    updated = store.add_rival_example(brand, "northlight", by_link)
    assert updated.examples == [by_file, by_link] == store.rivals(brand)[0].examples
    assert (store.folder(brand) / "rivals" / "northlight" / "ad.png").read_bytes() == PNG


def test_add_rival_example_refuses_to_overwrite_a_file(store, incoming):
    store.add_rival("sample", rival())
    store.add_rival_example("sample", "northlight", example(file="ad.png"), incoming / "ad.png")
    (incoming / "ad.png").write_bytes(b"\x89PNG other bytes")
    before = files(store.folder("sample"))
    with pytest.raises(BrandError, match="same file"):  # another example naming the same file
        store.add_rival_example("sample", "northlight", example(file="ad.png", kind="page"), incoming / "ad.png")
    assert files(store.folder("sample")) == before


def test_add_rival_example_refuses_a_stray_file_already_in_the_folder(store, incoming):
    """A file nobody recorded is still never overwritten."""
    store.add_rival("sample", rival())
    stray = store.folder("sample") / "rivals" / "northlight" / "ad.png"
    stray.write_bytes(b"left by hand")
    with pytest.raises(BrandError, match="never overwritten"):
        store.add_rival_example("sample", "northlight", example(file="ad.png"), incoming / "ad.png")
    assert stray.read_bytes() == b"left by hand" and store.rivals("sample")[0].examples == []


def test_add_rival_example_refuses_a_file_above_the_limit(store, incoming, monkeypatch):
    monkeypatch.setattr(st, "MAX_ASSET_BYTES", len(PNG) - 1)
    store.add_rival("sample", rival())
    before = files(store.folder("sample"))
    with pytest.raises(BrandError, match="larger than"):
        store.add_rival_example("sample", "northlight", example(file="ad.png"), incoming / "ad.png")
    assert files(store.folder("sample")) == before


def test_add_rival_example_takes_a_file_at_the_limit(store, incoming, monkeypatch):
    monkeypatch.setattr(st, "MAX_ASSET_BYTES", len(PNG))
    store.add_rival("sample", rival())
    store.add_rival_example("sample", "northlight", example(file="ad.png"), incoming / "ad.png")


@pytest.mark.parametrize("ex, source, match", [
    (dict(file="ad.png"), None, "needs the file"),
    (dict(link="https://northlight.example/a"), "ad.png", "takes no file"),
    (dict(file="ad.png"), "missing.png", "is not a file"),
], ids=["file without source", "link with source", "missing source"])
def test_add_rival_example_refuses_a_mismatched_source(store, incoming, ex, source, match):
    store.add_rival("sample", rival())
    with pytest.raises(BrandError, match=match):
        store.add_rival_example("sample", "northlight", example(**ex), incoming / source if source else None)
    assert store.rivals("sample")[0].examples == []


def test_add_rival_example_refuses_an_empty_file(store, incoming):
    (incoming / "empty.png").write_bytes(b"")
    store.add_rival("sample", rival())
    with pytest.raises(BrandError, match="empty"):
        store.add_rival_example("sample", "northlight", example(file="empty.png"), incoming / "empty.png")


def test_rival_folder_whose_name_differs_from_the_record_id_is_refused(store, incoming):
    store.add_rival("sample", rival())
    folder = store.folder("sample") / "rivals"
    os.rename(folder / "northlight", folder / "ember")
    with pytest.raises(BrandError, match="in folder 'ember'"):
        store.rivals("sample")
    with pytest.raises(BrandError, match="in folder 'ember'"):
        store.add_rival_example("sample", "ember", example(link="https://x.example/a"))


def test_a_rival_folder_without_its_record_is_an_error(store):
    (store.folder("sample") / "rivals" / "ember").mkdir(parents=True)
    with pytest.raises(BrandError, match="no rival.yaml"):
        store.rivals("sample")


def test_a_rival_writer_failure_leaves_no_copied_file(store, incoming, monkeypatch):
    store.add_rival("sample", rival())
    before = files(store.folder("sample"))
    real = st._write

    def failing(path, data, text=None):
        if Path(path).name == "rival.yaml":
            raise OSError("disk full")
        return real(path, data, text)

    monkeypatch.setattr(st, "_write", failing)
    with pytest.raises(OSError):
        store.add_rival_example("sample", "northlight", example(file="ad.png"), incoming / "ad.png")
    assert files(store.folder("sample")) == before


# --- rivals: inheritance (FR-BB-12) -----------------------------------------------------------------------

def test_a_sub_brand_reads_its_parents_rivals_until_it_has_its_own(store):
    assert store.rivals("kids") == []
    store.add_rival("sample", rival("northlight"))
    store.add_rival("sample", rival("ember"))
    assert [r.id for r in store.rivals("kids")] == ["ember", "northlight"]  # whole folder, sorted
    with pytest.raises(BrandError, match="parent brand's"):  # a parent's rival is not the child's to change
        store.add_rival_example("kids", "ember", example(link="https://x.example/a"))
    store.add_rival("kids", rival("playco"))
    assert [r.id for r in store.rivals("kids")] == ["playco"]  # its own folder replaces the parent's
    assert [r.id for r in store.rivals("sample")] == ["ember", "northlight"]


# --- logo: writers ------------------------------------------------------------------------------------------

@BRANDS
def test_add_logo_version_copies_the_file_and_creates_logo_yaml(store, brand, incoming):
    v = version(colors=["lead"], background="paper")
    logo = store.add_logo_version(brand, v, incoming / "logo.svg")
    folder, record = store.logo(brand)
    assert folder == store.folder(brand) / "logo" and record == logo == Logo(schema_version=1, versions=[v])
    assert (folder / "logo.svg").read_bytes() == SVG


@BRANDS
@pytest.mark.parametrize("bad", [dict(colors=["nope"]), dict(background="nope"), dict(colors=["lead", "sky"])])
def test_add_logo_version_refuses_colours_that_are_not_core_keys(store, brand, incoming, bad):
    with pytest.raises(BrandError, match="color keys"):
        store.add_logo_version(brand, version(**bad), incoming / "logo.svg")
    assert not (store.folder(brand) / "logo").exists()


def test_add_logo_version_refuses_to_overwrite(store, incoming):
    store.add_logo_version("sample", version(), incoming / "logo.svg")
    before = files(store.folder("sample"))
    with pytest.raises(BrandError, match="already exists"):  # same id
        store.add_logo_version("sample", version(file="other.svg"), incoming / "logo.svg")
    with pytest.raises(BrandError, match="never overwritten|same file"):  # same file, new id
        store.add_logo_version("sample", version("mono", kind="one-color"), incoming / "logo.svg")
    assert files(store.folder("sample")) == before


def test_add_logo_version_refuses_a_file_above_the_limit(store, incoming, monkeypatch):
    monkeypatch.setattr(st, "MAX_ASSET_BYTES", len(SVG) - 1)
    with pytest.raises(BrandError, match="larger than"):
        store.add_logo_version("sample", version(), incoming / "logo.svg")
    assert not (store.folder("sample") / "logo").exists()


def test_a_logo_writer_failure_leaves_no_folder_behind(store, incoming, monkeypatch):
    real = st._write

    def failing(path, data, text=None):
        if Path(path).name == "logo.yaml":
            raise OSError("disk full")
        return real(path, data, text)

    monkeypatch.setattr(st, "_write", failing)
    with pytest.raises(OSError):
        store.add_logo_version("sample", version(), incoming / "logo.svg")
    assert not (store.folder("sample") / "logo").exists() and store.logo("sample") is None


@BRANDS
def test_set_logo_size_writes_the_own_logo_yaml(store, brand, incoming):
    store.add_logo_version(brand, version(), incoming / "logo.svg")
    logo = store.set_logo_size(brand, 24, 0.25)
    assert (logo.min_size_px, logo.clear_space) == (24, 0.25) and store.logo(brand)[1] == logo
    with pytest.raises(BrandError):
        store.set_logo_size(brand, 4, 0.25)  # below the model's floor
    assert store.logo(brand)[1] == logo


def test_set_logo_size_needs_an_own_logo(store, incoming):
    store.add_logo_version("sample", version(), incoming / "logo.svg")
    with pytest.raises(BrandError, match="no logo of its own"):
        store.set_logo_size("kids", 24, 0.25)  # it would hide the parent's logo behind an empty one
    assert not (store.folder("kids") / "logo").exists()


# --- logo: inheritance and bytes (FR-BB-07, OQ-BB-08) ---------------------------------------------------------

def test_a_sub_brand_reads_its_parents_logo_until_it_has_its_own(store, incoming):
    assert store.logo("kids") is None and store.logo_files("kids") == {}
    store.add_logo_version("sample", version(), incoming / "logo.svg")
    folder, record = store.logo("kids")
    assert folder == store.folder("sample") / "logo" and store.logo_files("kids") == {"logo.svg": SVG}
    (incoming / "kids.svg").write_bytes(SVG.replace(b"#1F5C4A", b"#E8A33D"))
    store.add_logo_version("kids", version("kids", file="kids.svg"), incoming / "kids.svg")
    folder, record = store.logo("kids")
    assert folder == store.folder("kids") / "logo" and [v.id for v in record.versions] == ["kids"]
    assert set(store.logo_files("kids")) == {"kids.svg"}


def test_logo_files_returns_each_listed_file_and_only_those(store, incoming):
    (incoming / "mono.png").write_bytes(PNG)
    store.add_logo_version("sample", version(), incoming / "logo.svg")
    store.add_logo_version("sample", version("mono", file="mono.png", kind="one-color"), incoming / "mono.png")
    (store.folder("sample") / "logo" / "unlisted.svg").write_bytes(SVG)
    assert store.logo_files("sample") == {"logo.svg": SVG, "mono.png": PNG}


def test_logo_files_leaves_out_a_missing_file_so_check_logo_reports_it(store, incoming):
    store.add_logo_version("sample", version(), incoming / "logo.svg")
    (store.folder("sample") / "logo" / "logo.svg").unlink()
    assert store.logo_files("sample") == {}


def test_logo_files_never_skips_an_unreadable_file_silently(store, incoming, monkeypatch, tmp_path):
    store.add_logo_version("sample", version(), incoming / "logo.svg")
    path = store.folder("sample") / "logo" / "logo.svg"
    monkeypatch.setattr(st, "MAX_ASSET_BYTES", len(SVG) - 1)
    with pytest.raises(BrandError, match="larger than"):
        store.logo_files("sample")
    monkeypatch.undo()
    path.unlink()
    (tmp_path / "elsewhere.svg").write_bytes(SVG)
    path.symlink_to(tmp_path / "elsewhere.svg")
    with pytest.raises(BrandError, match="is a link"):
        store.logo_files("sample")


def test_a_logo_folder_without_logo_yaml_is_an_error(store):
    (store.folder("sample") / "logo").mkdir()
    with pytest.raises(BrandError, match="no logo.yaml"):
        store.logo("sample")


# --- starter patterns (FR-BB-08) ----------------------------------------------------------------------------

def draft(pid: str = "social-post", colors=("lead", "paper"), fonts=("display", "body")) -> Patterns:
    return Patterns.model_validate({"schema_version": 1, "version": "0.1", "patterns": [
        {"id": pid, "name": "Social post", "engine": "advertising", "tasks": ["post"], "channels": ["instagram"],
         "status": "flexible", "reason": "Starter draft", "colors": list(colors), "fonts": list(fonts)}]})


@BRANDS
def test_start_patterns_writes_over_an_empty_patterns_file(store, brand):
    store.new_patterns(brand)  # what brandos init leaves
    path = store.start_patterns(brand, draft())
    assert path == store.folder(brand) / "patterns.yaml"
    assert [p.id for p in store.patterns(brand).patterns] == ["social-post"]


@BRANDS
def test_start_patterns_writes_a_missing_patterns_file(store, brand):
    store.start_patterns(brand, draft())
    assert [p.id for p in store.patterns(brand).patterns] == ["social-post"]


@BRANDS
def test_start_patterns_refuses_a_file_that_holds_patterns(store, brand):
    store.start_patterns(brand, draft())
    before = files(store.folder(brand))
    with pytest.raises(BrandError, match="already holds patterns"):
        store.start_patterns(brand, draft("website-hero"))
    assert files(store.folder(brand)) == before


@BRANDS
@pytest.mark.parametrize("bad", [dict(colors=["lead", "nope"]), dict(fonts=["mono"])])
def test_start_patterns_checks_the_draft_against_the_core(store, brand, bad):
    with pytest.raises(BrandError, match="not in the brand"):
        store.start_patterns(brand, draft(**bad))
    assert not (store.folder(brand) / "patterns.yaml").exists()


def test_start_patterns_refuses_a_sub_brand_pattern_its_parent_has(store):
    store.start_patterns("sample", draft())
    with pytest.raises(BrandError, match="cannot replace its parent's"):
        store.start_patterns("kids", draft())
    assert not (store.folder("kids") / "patterns.yaml").exists()


def test_start_patterns_refuses_an_empty_draft(store):
    with pytest.raises(BrandError, match="no patterns"):
        store.start_patterns("sample", Patterns(schema_version=1, version="0.1", patterns=[]))


# --- change sets where only proposals were known (spec Part 2 hazards) -----------------------------------------

def _a_change_set(store: Store):
    return store.propose_changes("sample", [{"op": "set", "path": "colors.glow", "value": "#F2C14E"},
                                            {"op": "remove", "path": "voice.avoid"}], "Brighter", [], "test-agent")


def test_the_studio_dashboard_renders_a_change_set(store):
    cs = _a_change_set(store)
    studio = Studio(store)
    run = studio.start("A lamp brand", "dash", agents=["market-research"], brand="sample").id
    html = render(studio, run)
    assert cs.id in html and "2 changes: set colors.glow, remove voice.avoid" in html


def test_the_cli_proposals_list_shows_a_change_set_as_one_line(store, monkeypatch, capsys):
    cs = _a_change_set(store)
    monkeypatch.setenv("BRANDOS_BRANDS", str(store.brands_dir))
    monkeypatch.setenv("BRANDOS_HOME", str(PROJECT))
    assert cli.main(["proposals", "sample"]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 1 and lines[0].startswith(f"{cs.id}  +:") and "2 changes" in lines[0] and "Brighter" in lines[0]


# --- the kernel is complete --------------------------------------------------------------------------------

def test_no_store_method_is_a_stub():
    """Lane A's seam: no Store method raises NotImplementedError (the waist's stubs are all filled)."""
    tree = ast.parse((PROJECT / "brandos" / "store.py").read_text(encoding="utf-8"))
    stubs = [n.lineno for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id == "NotImplementedError"]
    assert stubs == []


# --- F1: a failed write leaves nothing it created behind -------------------------------------------------------

@pytest.fixture
def disk_full(monkeypatch):
    """The auditor's failure: _tmp creates the target folder, then the disk is full."""
    def failing_tmp(path, text):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        raise OSError("No space left on device")
    return lambda: monkeypatch.setattr(st, "_tmp", failing_tmp)


@BRANDS
def test_f1_a_failed_add_rival_leaves_no_folder_and_can_be_retried(store, brand, disk_full, monkeypatch):
    before = files(store.folder(brand))
    disk_full()
    with pytest.raises(OSError):
        store.add_rival(brand, rival())
    monkeypatch.undo()
    assert files(store.folder(brand)) == before and not (store.folder(brand) / "rivals").exists()
    store.add_rival(brand, rival())
    assert [r.id for r in store.rivals(brand)] == ["northlight"]


@BRANDS
def test_f1_a_failed_add_rival_keeps_what_existed_before(store, brand, disk_full, monkeypatch):
    store.add_rival(brand, rival("ember"))
    disk_full()
    with pytest.raises(OSError):
        store.add_rival(brand, rival())
    monkeypatch.undo()
    assert [r.id for r in store.rivals(brand)] == ["ember"]
    assert sorted(p.name for p in (store.folder(brand) / "rivals").iterdir()) == ["ember"]


@BRANDS
def test_f1_a_failed_add_rival_example_leaves_no_file(store, brand, incoming, disk_full, monkeypatch):
    store.add_rival(brand, rival())
    before = files(store.folder(brand))
    disk_full()
    with pytest.raises(OSError):
        store.add_rival_example(brand, "northlight", example(file="ad.png"), incoming / "ad.png")
    monkeypatch.undo()
    assert files(store.folder(brand)) == before
    store.add_rival_example(brand, "northlight", example(file="ad.png"), incoming / "ad.png")


@BRANDS
def test_f1_a_failed_first_logo_version_leaves_no_folder_and_can_be_retried(store, brand, incoming, disk_full, monkeypatch):
    if brand == "kids":  # the sub-brand still reads its parent's logo afterwards
        store.add_logo_version("sample", version(), incoming / "logo.svg")
    before = files(store.folder(brand))
    disk_full()
    with pytest.raises(OSError):
        store.add_logo_version(brand, version("own", file="own.svg"), incoming / "logo.svg")
    monkeypatch.undo()
    assert files(store.folder(brand)) == before
    assert (brand == "kids") == (store.logo(brand) is not None)
    if brand == "kids":
        assert store.logo(brand)[0] == store.folder("sample") / "logo"
    else:
        assert not (store.folder(brand) / "logo").exists()
    store.add_logo_version(brand, version("own", file="own.svg"), incoming / "logo.svg")
    assert [v.id for v in store.logo(brand)[1].versions] == ["own"]


def test_f1_a_failed_later_logo_version_keeps_the_existing_logo(store, incoming, disk_full, monkeypatch):
    store.add_logo_version("sample", version(), incoming / "logo.svg")
    before = files(store.folder("sample"))
    disk_full()
    with pytest.raises(OSError):
        store.add_logo_version("sample", version("mono", file="mono.svg", kind="one-color"), incoming / "logo.svg")
    monkeypatch.undo()
    assert files(store.folder("sample")) == before


# --- F4: no links anywhere in a brand's asset folders ----------------------------------------------------------

def test_f4_a_linked_rival_folder_is_refused_and_nothing_is_written_outside(store, tmp_path, incoming):
    store.add_rival("sample", rival("r1"))
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "rival.yaml").write_text("schema_version: 1\nid: r2\nname: R\nlead_color: '#123456'\n", encoding="utf-8")
    (store.folder("sample") / "rivals" / "r2").symlink_to(outside, target_is_directory=True)
    with pytest.raises(BrandError, match="is a link"):
        store.add_rival_example("sample", "r2", example(file="ad.png"), incoming / "ad.png")
    with pytest.raises(BrandError, match="is a link"):
        store.rivals("sample")
    assert sorted(p.name for p in outside.iterdir()) == ["rival.yaml"]


def test_f4_a_linked_rivals_folder_is_refused(store, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (store.folder("sample") / "rivals").symlink_to(outside, target_is_directory=True)
    with pytest.raises(BrandError, match="is a link"):
        store.rivals("kids")  # also when read through a sub-brand
    with pytest.raises(BrandError, match="is a link"):
        store.add_rival("sample", rival())
    assert list(outside.iterdir()) == []


def test_f4_a_linked_logo_folder_is_refused_for_reading_and_writing(store, tmp_path, incoming):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "logo.yaml").write_text("schema_version: 1\nversions:\n- {id: v1, kind: full-color, file: secret.png}\n",
                                       encoding="utf-8")
    (outside / "secret.png").write_bytes(b"SECRET-BYTES-OUTSIDE")
    (store.folder("kids") / "logo").symlink_to(outside, target_is_directory=True)
    for call in (lambda: store.logo_files("kids"), lambda: store.logo("kids"),
                 lambda: store.add_logo_version("kids", version("v2", file="new.svg"), incoming / "logo.svg"),
                 lambda: store.set_logo_size("kids", 24, 0.25)):
        with pytest.raises(BrandError, match="is a link"):
            call()
    assert sorted(p.name for p in outside.iterdir()) == ["logo.yaml", "secret.png"]


def test_f4_a_linked_logo_yaml_is_refused(store, tmp_path, incoming):
    store.add_logo_version("sample", version(), incoming / "logo.svg")
    path = store.folder("sample") / "logo" / "logo.yaml"
    (tmp_path / "elsewhere.yaml").write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    path.unlink()
    path.symlink_to(tmp_path / "elsewhere.yaml")
    with pytest.raises(BrandError, match="is a link"):
        store.logo("sample")


def test_f4_a_linked_patterns_file_is_refused(store, tmp_path):
    victim = tmp_path / "victim.yaml"
    victim.write_text("schema_version: 1\nversion: '0.1'\npatterns: []\n", encoding="utf-8")
    (store.folder("sample") / "patterns.yaml").symlink_to(victim)
    with pytest.raises(BrandError, match="is a link"):
        store.start_patterns("sample", draft())
    assert "social-post" not in victim.read_text(encoding="utf-8")


def test_f7_a_linked_source_file_is_followed_like_cp(store, tmp_path, incoming):
    """CEO ruling F7: the person chose the path, so a source that is a link is copied as its target's bytes."""
    (incoming / "linked.png").symlink_to(incoming / "ad.png")
    store.add_rival("sample", rival())
    store.add_rival_example("sample", "northlight", example(file="copy.png"), incoming / "linked.png")
    copied = store.folder("sample") / "rivals" / "northlight" / "copy.png"
    assert copied.read_bytes() == PNG and not copied.is_symlink()
