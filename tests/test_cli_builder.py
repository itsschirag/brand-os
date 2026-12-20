"""The Brand Builder at the command line (lane E, Phase 0.5): `brandos builder`, the person commands (`rival`, `logo`,
`patterns start`), `brandos book`, and the approve, reject, proposals and validate screens for change sets.

FR-BB-07, 08, 10, 13, 14 (CLI side), FR-BB-09 (the screens), BR-BB-01, BR-P0-02. Every repo is a temp folder made by
`brandos init`, the program data is a temp copy, and a person's typing is fed on stdin, so no command here writes
into the repo's brands/ or approves anything real.
"""
import io
import json
import re
import shutil
import sys
from pathlib import Path

import pytest
import yaml

import brandos.store as st
from brandos import cli, config, service
from brandos.builder.contracts import PaletteAnswers, StrategyDraft, TypeAnswers, VoiceGuide
from brandos.models import ChangeSet, Rival
from brandos.store import Store

PROJECT = Path(__file__).resolve().parent.parent
EVIDENCE = "The founder's answers in the builder dialogue, 2026-12-20"
SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10" fill="{}"/></svg>'


@pytest.fixture(scope="session")
def program_copy(tmp_path_factory):
    home = tmp_path_factory.mktemp("program-home")
    for folder in ("rules", "art", "studio", "builder"):
        shutil.copytree(PROJECT / folder, home / folder, ignore=shutil.ignore_patterns("__pycache__", "*.py"))
    shutil.copytree(PROJECT / "brands" / "sample", home / "brands" / "sample")
    return home


@pytest.fixture(autouse=True)
def hermetic(monkeypatch, program_copy, tmp_path_factory):
    for name in ("BRANDOS_HOME", "BRANDOS_BRANDS", "BRANDOS_PROJECT", "BRANDOS_CLI", "BRANDOS_CONFIG"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("BRANDOS_HOME", str(program_copy))
    monkeypatch.setattr(st, "ROOT", program_copy)
    monkeypatch.setattr(Store.__init__, "__defaults__", (program_copy, None, None))
    monkeypatch.chdir(tmp_path_factory.mktemp("cwd"))
    config._cache.clear()


@pytest.fixture
def repo(tmp_path, monkeypatch, capsys):
    target = tmp_path / "acme-brand"
    (target / ".git").mkdir(parents=True)
    monkeypatch.chdir(target)
    assert cli.main(["init", "acme", "--name", "Acme"]) == 0
    capsys.readouterr()
    return target


class Terminal(io.StringIO):
    """A person at a terminal, typing the given lines."""
    def isatty(self):
        return True


def typed(monkeypatch, *lines: str) -> None:
    monkeypatch.setattr(sys, "stdin", Terminal("".join(f"{line}\n" for line in lines)))


def no_terminal(monkeypatch) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO("acme\n"))  # the id is there, but nobody is at a terminal


def tree(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*"))
            if p.is_file() and p.name != ".brandos.lock"}


def write(folder: Path, name: str, data) -> Path:
    path = folder / name
    path.write_text(yaml.safe_dump(data) if not isinstance(data, str) else data, encoding="utf-8")
    return path


def run_json(capsys, argv: list[str]) -> tuple[int, dict]:
    code = cli.main([*argv, "--format", "json"])
    out = capsys.readouterr()
    assert out.err == "", out.err
    return code, json.loads(out.out)


# --- FR-BB-14, BR-P0-02: `brandos builder` gives the MCP tools' results ---------------------------------------

DRAFT = {"audience": "Small cafes that roast their own beans",
         "positioning": "For small roasters, the only scale that logs every batch for them.",
         "promise": "Every batch is logged without typing", "proof": "The scale writes the log itself"}
GUIDE = {"tone": ["plain", "warm"], "use": ["fix"], "avoid": ["revolutionary"],
         "examples": ["Your scale keeps the log.", "Every batch, written down.", "Weigh it once."]}


def test_every_builder_command_gives_the_service_result_as_json(repo, tmp_path, capsys):
    """One result however it is reached (BR-P0-02): the json of each `brandos builder` command equals the service
    function the MCP tool returns, for the same input."""
    store = Store()
    draft, guide = write(tmp_path, "draft.yaml", DRAFT), write(tmp_path, "guide.json", json.dumps(GUIDE))
    answers = write(tmp_path, "colors.yaml", {"hues": ["green"], "seed": 7})
    type_answers = write(tmp_path, "type.yaml", {"feel": ["warm"]})
    cases = {
        ("steps", "acme"): service.builder_steps_view(store, "acme"),
        ("dialogue", "voice"): service.dialogue_view(store, "voice"),
        ("strategy", "--draft", str(draft)): service.strategy_report(store, StrategyDraft(**DRAFT)),
        ("strategy", "--draft", str(draft), "--brand", "acme"): service.strategy_report(store, StrategyDraft(**DRAFT), "acme"),
        ("names", "acme", "Moorlamp", "Rivala"): service.names_report(store, "acme", ["Moorlamp", "Rivala"]),
        ("voice", "--guide", str(guide), "--brand", "acme"): service.voice_report(store, VoiceGuide(**GUIDE), "acme"),
        ("colors", "acme", "--answers", str(answers), "--count", "2"):
            service.palette_suggestions(store, "acme", PaletteAnswers(hues=["green"], seed=7), 2),
        ("type", "acme", "--answers", str(type_answers)): service.type_suggestions(store, "acme", TypeAnswers(feel=["warm"])),
        ("logo-brief", "acme"): service.logo_brief_view(store, "acme"),
        ("logo-check", "acme"): service.logo_report(store, "acme"),
        ("starter", "acme"): service.starter_view(store, "acme"),
    }
    for argv, expected in cases.items():
        _, got = run_json(capsys, ["builder", *argv])
        assert got == json.loads(json.dumps(expected)), argv
    assert len(cases["colors", "acme", "--answers", str(answers), "--count", "2"]["palettes"]) == 2


def test_builder_markdown_shows_the_result_for_a_person(repo, tmp_path, capsys):
    assert cli.main(["builder", "steps", "acme"]) == 0
    out = capsys.readouterr().out
    assert "1. strategy: not started  <- next" in out and "3. name: approved" in out and "brandos rival add" in out
    assert cli.main(["builder", "colors", "acme", "--answers", str(write(tmp_path, "a.yaml", {"hues": ["green"]}))]) == 0
    out = capsys.readouterr().out
    assert "## palette-1" in out and "(lead)" in out and "passed readable-contrast" in out
    assert "needs its own evidence (locked): colors.lead" in out
    assert cli.main(["builder", "starter", "acme"]) == 0
    assert "id: social-post" in capsys.readouterr().out


def test_builder_check_exit_codes(repo, tmp_path, capsys):
    """Exit 0 when a check passes, 1 when it fails, 2 when the input cannot be read."""
    assert cli.main(["builder", "strategy", "--draft", str(write(tmp_path, "ok.yaml", DRAFT))]) == 0
    two = {**DRAFT, "positioning": "For small roasters. The scale that logs every batch."}
    assert cli.main(["builder", "strategy", "--draft", str(write(tmp_path, "two.yaml", two))]) == 1
    bad = {**GUIDE, "examples": [*GUIDE["examples"], "A revolutionary scale."]}
    assert cli.main(["builder", "voice", "--guide", str(write(tmp_path, "bad.yaml", bad))]) == 1
    assert cli.main(["builder", "names", "acme", "Moorlamp"]) == 0
    assert cli.main(["builder", "names", "acme", "Moorlamp", "X9"]) == 1
    assert cli.main(["builder", "logo-check", "acme"]) == 1  # no logo yet: the three versions are missing
    capsys.readouterr()
    for argv, message in ((["strategy", "--draft", str(write(tmp_path, "short.yaml", {"audience": "x"}))], "positioning"),
                          (["strategy", "--draft", str(tmp_path / "missing.yaml")], "missing.yaml"),
                          (["voice", "--guide", str(write(tmp_path, "list.yaml", "- a\n- b\n"))], "mapping"),
                          (["colors", "acme", "--count", "0"], "count"),
                          (["steps", "nope"], "nope")):
        assert cli.main(["builder", *argv]) == 2, argv
        assert message in capsys.readouterr().err, argv


def test_builder_reads_answers_from_stdin(repo, monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(DRAFT)))
    code, got = run_json(capsys, ["builder", "strategy", "--draft", "-"])
    assert code == 0 and got["passed"]


# --- FR-BB-13, FR-BB-07, FR-BB-08, BR-BB-01: person commands need a terminal and the typed brand id ------------

def _person_commands(tmp_path: Path) -> dict[str, list[str]]:
    (tmp_path / "ad.png").write_bytes(b"\x89PNG\r\n\x1a\nnot really an image")
    (tmp_path / "mark.svg").write_text(SVG.format("#1F5C4A"))
    return {
        "rival add": ["rival", "add", "acme", "northlight", "--name", "Northlight", "--lead-color", "#1D3F8F"],
        "rival example": ["rival", "example", "acme", "northlight", "--file", str(tmp_path / "ad.png"), "--kind", "ad",
                          "--source", "https://northlight.example/spring", "--seen", "2026-12-01"],
        "logo add": ["logo", "add", "acme", "main", "--kind", "full-color", "--file", str(tmp_path / "mark.svg"),
                     "--colors", "lead"],
        "logo size": ["logo", "size", "acme", "--min-px", "24", "--clear-space", "0.25"],
        "patterns start": ["patterns", "start", "acme"],
    }


def _ready(store: Store, command: str, tmp_path: Path) -> None:
    """What each command needs first: a rival before its example, a logo before its sizes."""
    if command == "rival example":
        store.add_rival("acme", Rival(schema_version=1, id="northlight", name="Northlight", lead_color="#1D3F8F"))
    if command == "logo size":
        from brandos.models import LogoVersion
        store.add_logo_version("acme", LogoVersion(id="main", kind="full-color", file="mark.svg"), tmp_path / "mark.svg")


@pytest.mark.parametrize("command", ["rival add", "rival example", "logo add", "logo size", "patterns start"])
def test_person_commands_exit_2_without_a_terminal_and_change_nothing(repo, tmp_path, monkeypatch, capsys, command):
    argv = _person_commands(tmp_path)[command]
    _ready(Store(), command, tmp_path)
    before = tree(repo / "brands")
    no_terminal(monkeypatch)
    assert cli.main(argv) == 2
    assert "needs a person at a terminal" in capsys.readouterr().err
    assert tree(repo / "brands") == before


@pytest.mark.parametrize("answer", ["", "acme-kids", "ACME", "yes"])
@pytest.mark.parametrize("command", ["rival add", "rival example", "logo add", "logo size", "patterns start"])
def test_person_commands_change_nothing_without_the_typed_brand_id(repo, tmp_path, monkeypatch, capsys, command, answer):
    argv = _person_commands(tmp_path)[command]
    _ready(Store(), command, tmp_path)
    before = tree(repo / "brands")
    typed(monkeypatch, answer)
    assert cli.main(argv) == 1
    out = capsys.readouterr().out
    assert "Type acme to write it" in out and "Nothing changed." in out
    assert tree(repo / "brands") == before


def test_person_commands_write_through_the_store_with_the_typed_id(repo, tmp_path, monkeypatch, capsys):
    """The whole person path: a rival and a file example, three logo versions and their sizes, then the starter
    patterns. Each shows what it writes before asking."""
    commands = _person_commands(tmp_path)
    store = Store()
    for name in ("rival add", "rival example", "logo add"):
        typed(monkeypatch, "acme")
        assert cli.main(commands[name]) == 0, name
    for kind, key in (("one-color", "ink"), ("reversed", "paper")):
        (tmp_path / f"{kind}.svg").write_text(SVG.format(store.core("acme").colors[key].value))
        typed(monkeypatch, "acme")
        assert cli.main(["logo", "add", "acme", kind, "--kind", kind, "--file", str(tmp_path / f"{kind}.svg"),
                         "--colors", key]) == 0
    typed(monkeypatch, "acme")
    assert cli.main(commands["logo size"]) == 0
    typed(monkeypatch, "acme")
    assert cli.main(commands["patterns start"]) == 0
    out = capsys.readouterr().out
    assert "Add rival northlight to acme" in out and "#1D3F8F" in out and "never a template" in out
    assert "copied in as mark.svg" in out and "minimum size  24 px" in out and "id: social-post" in out
    rival = store.rivals("acme")[0]
    assert rival.examples[0].file == "ad.png" and rival.examples[0].added_by  # who typed it, from the terminal
    assert (repo / "brands/acme/rivals/northlight/ad.png").read_bytes() == (tmp_path / "ad.png").read_bytes()
    assert service.logo_report(store, "acme")["passed"]
    assert {p.id for p in store.patterns("acme").patterns} == {"social-post", "website-hero", "business-card"}
    assert cli.main(["builder", "logo-check", "acme"]) == 0


def test_rival_example_link_must_be_http(repo, tmp_path, monkeypatch, capsys):
    """Spec acceptance: a rival example link file:///etc/passwd is refused as bad input (exit 2), and nothing is
    written."""
    Store().add_rival("acme", Rival(schema_version=1, id="northlight", name="Northlight", lead_color="#1D3F8F"))
    before = tree(repo / "brands")
    typed(monkeypatch, "acme")
    assert cli.main(["rival", "example", "acme", "northlight", "--link", "file:///etc/passwd", "--kind", "page",
                     "--source", "https://northlight.example/", "--seen", "2026-12-01"]) == 2
    assert "link" in capsys.readouterr().err and tree(repo / "brands") == before


def test_patterns_start_refuses_a_brand_with_patterns(repo, monkeypatch, capsys):
    typed(monkeypatch, "acme")
    assert cli.main(["patterns", "start", "acme"]) == 0
    before = tree(repo / "brands")
    typed(monkeypatch, "acme")
    assert cli.main(["patterns", "start", "acme"]) == 1
    assert "already has patterns" in capsys.readouterr().err and tree(repo / "brands") == before


# --- FR-BB-09: change sets on the approve, reject and proposals screens -----------------------------------------

def _palette_set(store: Store) -> ChangeSet:
    pick = service.palette_suggestions(store, "acme", PaletteAnswers(hues=["green"], seed=7))["palettes"][0]
    changes = [{**c, "evidence": [EVIDENCE]} if c["path"] in pick["needs_evidence"] else c for c in pick["changes"]]
    return store.propose_changes("acme", changes, "The palette the founder chose", ["Founder session"], "test-agent")


def test_approve_shows_every_change_of_a_real_set_then_approves_it(repo, monkeypatch, capsys):
    """The final approve screen: each change with op, path, old and new, its reason and its own evidence, the
    locked one marked, before the typed id; then one decision for the whole set."""
    store = Store()
    old = store.core("acme")
    cs = _palette_set(store)
    typed(monkeypatch, cs.id)
    assert cli.main(["approve", "acme", cs.id]) == 0
    out = capsys.readouterr().out
    screen = out[: out.index(f"Type {cs.id} to approve it")]
    assert f"Change set: {len(cs.changes)} changes" in screen
    for c in cs.changes:
        assert f"{c.op:7} {c.path}" in screen, c.path
        if c.op == "set":
            assert f'"{c.value}"' in screen and f'"{old.colors[c.path.split(".")[1]].value}"' in screen
            assert f'reason    "{c.reason}"' in screen
    assert "colors.lead (locked)" in screen and f'evidence  "{EVIDENCE}"' in screen
    assert 'Reason:   "The palette the founder chose"' in screen and '"Founder session"' in screen
    assert "Approved." in out
    assert store.decisions("acme")[-1].proposal == cs.id and store.proposals("acme") == []


def test_reject_shows_every_change_of_a_set(repo, monkeypatch, capsys):
    store = Store()
    cs = _palette_set(store)
    typed(monkeypatch, cs.id)
    assert cli.main(["reject", "acme", cs.id]) == 0
    out = capsys.readouterr().out
    screen = out[: out.index(f"Type {cs.id} to reject it")]
    assert all(f"{c.op:7} {c.path}" in screen for c in cs.changes) and "colors.lead (locked)" in screen
    assert store.decisions("acme")[-1].outcome == "rejected"


def test_proposals_lists_a_set_as_one_line(repo, capsys):
    store = Store()
    cs = _palette_set(store)
    single = store.propose("acme", "voice.tone", "Calm", "Calmer", [], "test-agent")
    assert cli.main(["proposals", "acme"]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 2 and lines[0].startswith(f"{cs.id}  +:") and f"{len(cs.changes)} changes" in lines[0]
    assert lines[1].startswith(f"{single.id}  voice.tone:")


# --- FR-BB-11, FR-BB-07: validate warns about rivals and checks the logo ----------------------------------------

def test_validate_prints_rival_warnings_and_passes_without_a_logo(repo, capsys):
    assert cli.main(["validate", "acme"]) == 0
    out = capsys.readouterr().out
    assert "WARNING competitor Rival A has no rival folder" in out and "logo: none yet" in out


def _logo(store: Store, brand: str, tmp_path: Path, fills: dict[str, str], sizes: bool) -> None:
    """Logo versions added as a person would (store writers), one SVG per kind with the given fill."""
    from brandos.models import LogoVersion
    for kind, fill in fills.items():
        (tmp_path / f"{brand}-{kind}.svg").write_text(SVG.format(fill))
        store.add_logo_version(brand, LogoVersion(id=kind, kind=kind, file=f"{brand}-{kind}.svg"), tmp_path / f"{brand}-{kind}.svg")
    if sizes:
        store.set_logo_size(brand, 24, 0.25)


def _logo_lines(out: str) -> list[str]:
    return out[out.index("Logo checks"): out.index("Palette checks")].splitlines()[1:]


def test_validate_fails_on_a_complete_logo_whose_only_problem_is_a_colour(repo, tmp_path, capsys):
    """Spec acceptance, and the audit's finding 9: every required version and both sizes are there, so the one
    error, and the only reason validate fails, is the #123456 fill."""
    store = Store()
    colors = store.core("acme").colors
    _logo(store, "acme", tmp_path, {"full-color": "#123456", "one-color": colors["ink"].value,
                                    "reversed": colors["paper"].value}, sizes=True)
    assert cli.main(["validate", "acme"]) == 1
    lines = _logo_lines(capsys.readouterr().out)
    errors = [line for line in lines if line.strip().startswith("ERROR")]
    assert len(errors) == 1 and "#123456" in errors[0] and not [line for line in lines if "WARNING" in line]


def test_validate_warns_on_a_logo_still_being_added(repo, tmp_path, capsys):
    """CEO ruling: missing versions and unset sizes are warnings, so a half-added logo is not red in CI."""
    store = Store()
    _logo(store, "acme", tmp_path, {"full-color": store.core("acme").colors["lead"].value}, sizes=False)
    assert cli.main(["validate", "acme"]) == 0
    lines = _logo_lines(capsys.readouterr().out)
    assert len(lines) == 4 and all(line.strip().startswith("WARNING") for line in lines)
    assert any("no one-color version" in line for line in lines) and any("clear space" in line for line in lines)


def test_validate_only_warns_about_a_logo_a_sub_brand_inherits(repo, tmp_path, capsys):
    """The audit's r8 case: kids changes the lead, so the parent's logo (filled with the parent's lead, and
    unfinished) has a colour kids does not hold. Every finding is a warning naming the parent; kids passes. The
    parent's own logo is still checked as its own."""
    store = Store()
    from brandos import scaffold
    scaffold.new_brand(store, "kids", "Acme Kids", "acme")
    store.approve("kids", store.propose("kids", "colors.lead", "#7A2E8C", "Kids purple", ["Founder, 2026-12-20"],
                                        "test-agent").id, "test-person")
    _logo(store, "acme", tmp_path, {"full-color": "#1F5C4A"}, sizes=False)
    assert cli.main(["validate", "kids"]) == 0
    out = capsys.readouterr().out
    lines = _logo_lines(out)
    assert "Logo checks (logo inherited from acme):" in out and lines
    assert all(line.strip().startswith("WARNING") and "logo inherited from acme: " in line for line in lines)
    assert any("#1F5C4A" in line for line in lines)
    assert cli.main(["validate", "acme"]) == 0  # acme's own unfinished logo: warnings only, its colour is acme's


# --- FR-BB-10: the brand book ---------------------------------------------------------------------------------

@pytest.mark.parametrize("target", ["brands/acme/core.yaml", "brands/acme/book.html", "brands/new.html",
                                    "via-link/core.yaml"])
def test_book_never_writes_inside_the_brands_folder(repo, capsys, target):
    """The audit's input: `--out brands/acme/core.yaml` overwrote the approved core. Any target inside the brands
    folder, also reached through a linked folder, exits 2 and leaves every brand file byte for byte."""
    (repo / "via-link").symlink_to(repo / "brands" / "acme")
    before = tree(repo / "brands")
    for extra in ([], ["--force"]):
        assert cli.main(["book", "acme", "--out", target, *extra]) == 2
        assert "brands folder" in capsys.readouterr().err
    assert tree(repo / "brands") == before


def test_book_refuses_a_link_a_folder_and_an_existing_file_without_force(repo, tmp_path, capsys):
    out = tmp_path / "out"
    out.mkdir()
    (out / "elsewhere.txt").write_text("keep me")
    (out / "link.html").symlink_to(out / "elsewhere.txt")
    (out / "old.html").write_text("old book")
    for target, message in (("link.html", "is a link"), ("", "is a folder"), ("old.html", "--force")):
        assert cli.main(["book", "acme", "--out", str(out / target) if target else str(out)]) == 2, target
        assert message in capsys.readouterr().err, target
    assert (out / "elsewhere.txt").read_text() == "keep me" and (out / "old.html").read_text() == "old book"
    assert cli.main(["book", "acme", "--out", str(out / "old.html"), "--force"]) == 0
    assert (out / "old.html").read_text().startswith("<!DOCTYPE html>")
    assert sorted(p.name for p in out.iterdir()) == ["elsewhere.txt", "link.html", "old.html"]  # no temp file left


def test_book_writes_only_the_target_and_never_a_temp_file(repo, tmp_path, monkeypatch):
    """CR-12 rejected: the book is one plain write to the target. Every file opened for writing is the target, and
    the folder holds only it afterwards, also when replacing an old book with --force."""
    import builtins
    (tmp_path / "out").mkdir()
    target = tmp_path / "out" / "book.html"
    target.write_text("old book")
    opened = []
    real_open = builtins.open

    def spy(file, mode="r", *args, **kwargs):
        if set(str(mode)) & set("wax+"):
            opened.append(Path(file))
        return real_open(file, mode, *args, **kwargs)
    monkeypatch.setattr(builtins, "open", spy)
    assert cli.main(["book", "acme", "--out", str(target), "--force"]) == 0
    assert opened == [target.resolve()] and [p.name for p in target.parent.iterdir()] == ["book.html"]
    assert target.read_text().startswith("<!DOCTYPE html>")


def test_book_does_not_follow_a_link_made_after_the_checks(repo, tmp_path, monkeypatch, capsys):
    """The link check runs again right before opening: a link put at the target meanwhile is refused."""
    (tmp_path / "out").mkdir()
    target, victim = tmp_path / "out" / "book.html", tmp_path / "out" / "victim.txt"
    victim.write_text("keep me")
    real = service.brand_book

    def racing(store, brand):
        target.symlink_to(victim)  # appears after _book_target passed
        return real(store, brand)
    monkeypatch.setattr(service, "brand_book", racing)
    assert cli.main(["book", "acme", "--out", str(target)]) == 2
    assert "is a link" in capsys.readouterr().err and victim.read_text() == "keep me"


def test_book_out_writes_one_self_contained_file(repo, tmp_path, monkeypatch, capsys):
    store = Store()
    pending = store.propose_changes("acme", [{"op": "set", "path": "colors.glow", "value": "#E9A43E"}], "Warmer", [], "a")
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    before = tree(repo)
    assert cli.main(["book", "acme", "--out", str(out_dir / "book.html")]) == 0
    assert [p.name for p in out_dir.iterdir()] == ["book.html"] and tree(repo) == before
    html = (out_dir / "book.html").read_text(encoding="utf-8")
    assert all(c.value in html for c in store.core("acme").colors.values()) and pending.id in html
    assert "://" not in html.replace('xmlns="http://www.w3.org/2000/svg"', "")
    capsys.readouterr()
    assert cli.main(["book", "acme"]) == 0
    assert capsys.readouterr().out == html


def test_new_commands_show_help():
    """The golden test's surface: each new top-level command exists and shows its help."""
    for argv in (["builder", "--help"], ["rival", "--help"], ["logo", "--help"], ["patterns", "--help"], ["book", "--help"]):
        with pytest.raises(SystemExit) as e:
            cli.main(argv)
        assert e.value.code == 0, argv


def test_builder_markdown_escapes_brand_and_agent_text(repo, capsys):
    """A name the agent passes is shown as itself: it cannot become a link, an image, HTML or a heading, and a
    control character cannot move the cursor. Hex colours stay copyable."""
    hostile = "Acme](javascript:alert(1)) <img src=x onerror=1>\x1b[2K"
    assert cli.main(["builder", "names", "acme", hostile]) == 1
    out = capsys.readouterr().out
    assert "\x1b" not in out and r"\](javascript" in out and r"\<img" in out
    assert not re.search(r"(?<!\\)\]\(|(?<!\\)<img", out)  # nothing unescaped
    assert cli.main(["builder", "colors", "acme", "--count", "1"]) == 0
    assert "- set colors.lead: #" in capsys.readouterr().out


# --- audit finding 5: a person's file is checked before they are asked for the brand id ------------------------

@pytest.mark.parametrize("name, content, message", [
    ("My Logo.svg", SVG.format("#1F5C4A"), "rename the file to a plain lower-case name ending in .svg/.png"),
    ("logo.gif", "GIF89a", "rename the file to a plain lower-case name ending in .svg/.png"),
    ("logo.SVG", SVG.format("#1F5C4A"), "ending in .svg/.png"),
    ("empty.svg", "", "is empty"),
    ("big.svg", "x" * 2048, "the largest file Brand OS copies in"),
    ("missing.svg", None, "is not a file"),
])
def test_logo_add_refuses_a_bad_file_before_asking(repo, tmp_path, monkeypatch, capsys, name, content, message):
    monkeypatch.setattr(cli, "MAX_ASSET_BYTES", 1024)
    if content is not None:
        (tmp_path / name).write_text(content)
    before = tree(repo / "brands")
    typed(monkeypatch, "acme")  # the id is ready to type: the command must not get that far
    assert cli.main(["logo", "add", "acme", "main", "--kind", "full-color", "--file", str(tmp_path / name)]) == 2
    out = capsys.readouterr()
    assert message in out.err and "Type acme" not in out.out
    assert tree(repo / "brands") == before


def test_rival_example_refuses_a_bad_file_name_before_asking(repo, tmp_path, monkeypatch, capsys):
    Store().add_rival("acme", Rival(schema_version=1, id="northlight", name="Northlight", lead_color="#1D3F8F"))
    (tmp_path / "Spring Ad.PNG").write_bytes(b"\x89PNG\r\n\x1a\nx")
    before = tree(repo / "brands")
    typed(monkeypatch, "acme")
    assert cli.main(["rival", "example", "acme", "northlight", "--file", str(tmp_path / "Spring Ad.PNG"), "--kind", "ad",
                     "--source", "https://northlight.example/", "--seen", "2026-12-01"]) == 2
    out = capsys.readouterr()
    assert "rename the file to a plain lower-case name ending in .png/" in out.err and "Type acme" not in out.out
    assert tree(repo / "brands") == before


# --- audit finding 6: bounded input ---------------------------------------------------------------------------

def test_answer_files_must_be_small_regular_files(repo, tmp_path, capsys):
    """/dev/zero would be read forever; a folder or a file over 1 MB is refused before it is read."""
    import time
    big = tmp_path / "big.yaml"
    big.write_text("audience: " + "x" * (1024 * 1024) + "\n")
    for path, message in (("/dev/zero", "not a regular file"), (str(tmp_path), "not a regular file"),
                          (str(big), "larger than 1 MB")):
        start = time.monotonic()
        assert cli.main(["builder", "strategy", "--draft", path]) == 2, path
        assert message in capsys.readouterr().err and time.monotonic() - start < 5, path


def test_check_names_is_bounded_for_the_cli_and_the_service(repo, capsys):
    store = Store()
    for names, message in ((["Moorlamp"] * 51, "at most 50 names"), (["M" * 201], "at most 200 characters")):
        with pytest.raises(ValueError, match=message):
            service.names_report(store, "acme", names)
        assert cli.main(["builder", "names", "acme", *names]) == 2
        assert message in capsys.readouterr().err
    assert service.names_report(store, "acme", ["Moorlamp"] * 50)["names"]  # the limits themselves pass


# --- audit finding 7: a long run of spaces cannot fake a line on a decision screen -----------------------------

WRAP = "line1\nline2   " + " " * 200 + "  3. set     colors.ink"  # the auditor's input


def test_approve_shows_long_space_runs_as_a_count_on_both_screens(repo, monkeypatch, capsys):
    store = Store()
    cs = store.propose_changes("acme", [{"op": "set", "path": "voice.tone", "value": WRAP},
                                        {"op": "set", "path": "colors.glow", "value": "#E9A43E"}], "Wrap", [], "agent")
    single = store.propose("acme", "voice.avoid", WRAP.split("\n")[1], "Wrap", [], "agent")  # a single path is one line
    for pid in (cs.id, single.id):
        typed(monkeypatch, "no")
        assert cli.main(["approve", "acme", pid]) == 1
        out = capsys.readouterr().out
        assert "line2␠×205" in out and "3. set␠×5colors.ink" in out, pid
        assert "set     colors.ink" not in out and "\nline2" not in out, pid
