"""Regression tests for the audit findings (ids from brand-os-qa/BUG_REPORT.md), plus server and CLI coverage."""
import io
import os
import pty
import select
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import anyio
import pytest
import yaml
from mcp import Client

from brandos import cli
from brandos import server as srv
from brandos.art import Answers, suggest
from brandos.checks import check_design, font_family
from brandos.color import normalize
from brandos.store import BrandError, Store

PROJECT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def hermetic(monkeypatch, tmp_path_factory):
    for name in ("BRANDOS_HOME", "BRANDOS_BRANDS", "BRANDOS_PROJECT", "BRANDOS_CLI"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path_factory.mktemp("cwd"))


@pytest.fixture
def home(tmp_path):
    (tmp_path / "brands/sample").mkdir(parents=True)
    shutil.copy(PROJECT / "tests/core.yaml", tmp_path / "brands/sample/core.yaml")
    shutil.copytree(PROJECT / "rules", tmp_path / "rules")
    shutil.copytree(PROJECT / "art", tmp_path / "art")
    return tmp_path


@pytest.fixture
def store(home):
    return Store(home, brands=home / "brands")


def propose(store, value="#5B2A6E", path="colors.lead", evidence=("recognition test",), by="agent"):
    return store.propose("sample", path, value, "test", list(evidence), by)


# --- High
def test_arch1_proposal_ids_never_collide(store):
    a, b = propose(store), propose(store, "#6B2A3E")
    (store.brands_dir / "sample/proposals" / f"{a.id}.yaml").unlink()
    c = propose(store, "#7B2A3E")
    assert c.id not in (a.id, b.id)
    assert {p.id for p in store.proposals("sample")} == {b.id, c.id}


def test_arch1_concurrent_proposals_all_survive(store):
    ids, errors = [], []

    def worker(i):
        try:
            ids.append(propose(store, f"#5B2A{i:02X}").id)
        except BrandError as e:  # pragma: no cover - reported below
            errors.append(e)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(16)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors and len(set(ids)) == 16
    assert len(store.proposals("sample")) == 16


@pytest.mark.parametrize("bad", ["#5B2A6E\x1b[2K", "x\u0085y", "\u202eevil", "two\nlines", "   "])
def test_f2_control_and_invisible_characters_refused(store, bad):
    with pytest.raises(BrandError):
        store.propose("sample", "voice.tone", "Bold", bad, [], "agent")
    with pytest.raises(BrandError):
        store.propose("sample", "voice.tone", bad, "reason", [], "agent")
    with pytest.raises(BrandError):
        store.propose("sample", "voice.tone", "Bold", "reason", [], bad)


def test_f2_cli_escapes_whatever_is_on_disk():
    assert cli._safe("a\x1b[1Ab") == "a\\x1b[1Ab"
    assert "\x1b" not in cli._q("\x1b[2K")


@pytest.mark.parametrize("name", ["Café Lumière", "Back\\slash", "🙂 Smile", "Ünïcødé & Co: 'quoted'"])
def test_core03_new_brand_with_any_name(store, name):
    store.new("acme", name)
    assert store.core("acme").name == name


def test_core03_empty_name_refused(store):
    with pytest.raises(BrandError):
        store.new("acme", "   ")


# --- Medium
def test_arch2_suite_ignores_shell_settings(monkeypatch, home, tmp_path):
    monkeypatch.setenv("BRANDOS_BRANDS", str(tmp_path / "real"))
    s = Store(home, brands=home / "brands")  # explicit folder wins over the shell
    assert s.brands() == ["sample"]


def test_arch3_interrupted_approval_finishes_once(store, monkeypatch):
    p = propose(store)
    import brandos.store as st
    real = st._write
    calls = {"n": 0}

    def flaky(path, data, text=None):
        if path.name == "core.yaml" and calls["n"] == 0:
            calls["n"] += 1
            raise OSError("disk full")
        return real(path, data, text)

    monkeypatch.setattr(st, "_write", flaky)
    with pytest.raises(OSError):
        store.approve("sample", p.id, "person")
    assert store.core("sample").version == "1.0"
    core = store.approve("sample", p.id, "person")  # retry finishes the job
    assert core.version == "2.0" and store.core("sample").colors["lead"].value == "#5B2A6E"
    assert [d.proposal for d in store.decisions("sample")] == [p.id]
    with pytest.raises(BrandError, match="already approved"):
        store.approve("sample", p.id, "person")


def test_arch4_missing_rules_and_art_fail_loudly(tmp_path):
    s = Store(tmp_path, brands=tmp_path / "brands")
    with pytest.raises(BrandError, match="no rules folder"):
        s.rules()
    with pytest.raises(BrandError, match="no art folder"):
        s.art()


def test_arch5_brands_created_after_start_are_found(home, monkeypatch, tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    monkeypatch.chdir(project)
    s = Store(home)
    assert s.brands() == ["sample"]
    (project / ".brand-os/brands").mkdir(parents=True)
    Store(home, brands=project / ".brand-os/brands").new("acme", "Acme")
    assert s.brands() == ["acme"]  # same Store object, no restart


def test_arch6_brands_found_from_a_subfolder(home, monkeypatch, tmp_path):
    project = tmp_path / "proj"
    (project / "src/deep").mkdir(parents=True)
    Store(home, brands=project / ".brand-os/brands").new("acme", "Acme")
    monkeypatch.chdir(project / "src/deep")
    assert Store(home).brands() == ["acme"]


def test_arch6_plugin_never_falls_back_to_the_sample(home, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("BRANDOS_PROJECT", "1")
    assert Store(home).brands() == []


def test_arch7_validate_reports_every_broken_file(store, monkeypatch, capsys):
    monkeypatch.setattr(cli, "Store", lambda: store)
    folder = store.brands_dir / "sample"
    (folder / "decisions.yaml").write_text("- {proposal: p1}\n")
    (folder / "proposals").mkdir()
    (folder / "proposals/p0001.yaml").write_text("id: [\n")
    assert cli.main(["validate", "sample"]) == 1
    out = capsys.readouterr().out
    assert "ERROR   decisions" in out and "ERROR   proposals" in out and "line" in out


def test_core04_yaml_errors_name_file_and_line(store):
    (store.brands_dir / "sample/core.yaml").write_text("id: sample\nname: [unclosed\n")
    with pytest.raises(BrandError, match=r"core.yaml is not valid YAML at line \d+"):
        store.core("sample")


def test_core06_empty_rules_file_named(store):
    (store.root / "rules/zz.yaml").write_text("")
    with pytest.raises(BrandError, match=r"zz\.yaml must be a non-empty list"):
        store.rules()


def test_core07_duplicate_keys_refused(store):
    path = store.brands_dir / "sample/core.yaml"
    path.write_text(path.read_text() + "name: Second\n")
    with pytest.raises(BrandError, match="duplicate key 'name'"):
        store.core("sample")


def test_core07_yaml_tags_never_execute(store):
    (store.brands_dir / "sample/core.yaml").write_text("!!python/object/apply:os.system ['echo hi']\n")
    with pytest.raises(BrandError):
        store.core("sample")


def test_f7_get_rules_is_compact_by_default(store, monkeypatch):
    monkeypatch.setattr(srv, "store", store)
    compact = srv.get_rules()
    full = srv.get_rules(detail=True)
    assert len(str(compact)) < len(str(full)) / 2
    assert set(compact["rules"][0]) <= {"id", "kind", "level", "judge", "rule", "applies_when", "conflicts_with"}
    one = srv.get_rules(ids=["readable-contrast"])
    assert one["count"] == 1 and "check" in one["rules"][0]


def test_art02_ties_are_never_hidden(store):
    catalog, dialogue = store.art()
    out = suggest(catalog, dialogue, Answers(feel=["heritage", "premium"]))
    scores = [s["score"] for s in out["styles"]]
    every = sorted((s["score"] for s in suggest(catalog, dialogue, Answers(feel=["heritage", "premium"]), top=500)["styles"]), reverse=True)
    assert scores == every[:len(scores)] and (len(every) == len(scores) or every[len(scores)] < scores[-1])


# --- Low and test gaps
def test_core09_list_brands_matches_what_tools_accept(store):
    (store.brands_dir / "Upper").mkdir()
    (store.brands_dir / "Upper/core.yaml").write_text("x")
    (store.brands_dir / "dirbrand/core.yaml").mkdir(parents=True)
    assert store.brands() == ["sample"]


def test_rules_conflicts_are_two_sided_and_scoped(store):
    rules = {r.id: r for r in store.rules()}
    for r in rules.values():
        for other in r.conflicts_with:
            assert r.id in rules[other].conflicts_with
        if r.conflicts_with:
            assert r.applies_when
    assert store.conflicts() and all(c.sides for c in store.conflicts())
    data = yaml.safe_load((store.root / "rules/design.yaml").read_text())
    data[0]["conflicts_with"] = [data[0]["id"]]
    (store.root / "rules/design.yaml").write_text(yaml.safe_dump(data))
    with pytest.raises(BrandError, match="itself"):
        store.rules()


def test_rules08_label_matches_its_sources(store):
    rule = next(r for r in store.rules() if r.id == "recognizable-without-name")
    assert rule.evidence == "expert_opinion" and rule.why


def test_rules11_duplicate_notes_refused(store):
    path = next((store.root / "rules/evidence").glob("*.yaml"))
    notes = yaml.safe_load(path.read_text())
    path.write_text(yaml.safe_dump([*notes, notes[0]]))
    with pytest.raises(BrandError, match="used twice"):
        store.rules()


def test_des2_off_brand_fails(store):
    found = check_design(store.core("sample"), {}, ["#FF00FF"], [], ["Papyrus"])
    assert {f.severity for f in found} == {"error"}


def test_des3_every_bad_value_reported(store):
    with pytest.raises(ValueError, match=r"colors\[0\].*colors\[2\]"):
        check_design(store.core("sample"), {}, ["blue", "#1F5C4A", "#12345"], [], [])


def test_des5_font_stacks_and_quotes(store):
    assert font_family('"Inter", sans-serif') == "Inter"
    assert check_design(store.core("sample"), {}, [], [], ['"Inter", system-ui', "'Fraunces'"]) == []
    with pytest.raises(ValueError):
        check_design(store.core("sample"), {}, [], [], ["  "])


def test_des6_only_ascii_hex():
    with pytest.raises(ValueError):
        normalize("#\ufb00\ufb00\ufb00")
    with pytest.raises(ValueError):
        normalize(123)


def test_f11_path_shape_checked_first(store):
    with pytest.raises(BrandError, match="not a value path"):
        store.propose("sample", "colors.lead.status", "flexible", "r", ["e"], "agent")


def test_f13_file_permissions_kept(store):
    path = store.brands_dir / "sample/core.yaml"
    path.chmod(0o644)
    store.approve("sample", propose(store).id, "person")
    assert path.stat().st_mode & 0o777 == 0o644


def test_gov4_rollback_moves_forward_and_keeps_history(store):
    store.approve("sample", propose(store).id, "person")              # 2.0
    store.rollback("sample", "1.0", "person", "undo the test")         # 3.0, restored from 1.0
    core = store.core("sample")
    assert core.version == "3.0" and core.colors["lead"].value == "#1F5C4A"
    store.approve("sample", propose(store, "#6B2A3E").id, "person")    # 4.0
    assert store.core("sample").version == "4.0"
    assert set(store.history("sample")) >= {"1.0", "2.0", "3.0"}
    assert store.decisions("sample")[1].outcome == "rolled_back"


def test_gov6_hand_edits_detected(store):
    store.approve("sample", propose(store).id, "person")
    assert store.edited_by_hand("sample") is None
    path = store.brands_dir / "sample/core.yaml"
    path.write_text(path.read_text().replace("Fraunces", "Comic Sans"))
    assert "outside an approval" in store.edited_by_hand("sample")


def test_gov7_reverted_value_does_not_revive_stale_proposal(store):
    stale = propose(store, "#6B2A3E")
    store.approve("sample", propose(store).id, "person")
    store.approve("sample", propose(store, "#1F5C4A").id, "person")   # back to the old value
    with pytest.raises(BrandError, match="changed since"):
        store.approve("sample", stale.id, "person")


def test_gov8_rejections_recorded_with_proposer(store):
    p = propose(store, by="agent-7")
    store.reject("sample", p.id, "person", "not now")
    d = store.decisions("sample")[0]
    assert (d.outcome, d.proposed_by, d.decided_by, d.reason) == ("rejected", "agent-7", "person", "not now")
    assert store.retired_colors("sample") == {}


def test_art03_no_culture_means_no_living_traditions(store):
    catalog, dialogue = store.art()
    out = suggest(catalog, dialogue, Answers(feel=["heritage", "natural"], region=["none"]), top=500)
    cultural = {f.id for f in catalog.styles + catalog.mediums if "cultural" in f.flags}
    assert not cultural & {s["id"] for s in out["styles"] + out["mediums"]}


def test_art05_duplicates_count_once(store):
    catalog, dialogue = store.art()
    once = suggest(catalog, dialogue, Answers(feel=["warm"]), top=500)["mediums"]
    thrice = suggest(catalog, dialogue, Answers(feel=["warm", "warm", "warm"]), top=500)["mediums"]
    assert once == thrice


def test_art08_regional_forms_carry_safeguards(store):
    catalog, dialogue = store.art()
    out = suggest(catalog, dialogue, Answers(region=["japan"]), top=500)["styles"]
    for s in out:
        form = next(f for f in catalog.styles if f.id == s["id"])
        if form.region:
            assert {"respect-sacred-symbols", "no-stereotypes"} <= set(s["rules"])


def test_art09_none_is_exclusive_and_other_is_worded(store):
    catalog, dialogue = store.art()
    with pytest.raises(ValueError):
        Answers(region=["none", "india"])
    out = suggest(catalog, dialogue, Answers(region=["other"]), top=500)["styles"]
    warli = next(s for s in out if s["id"] == "warli")
    assert "different culture" in warli["watch_out"][0]


def test_art11_group_filter(store, monkeypatch):
    monkeypatch.setattr(srv, "store", store)
    out = srv.get_art_catalog(group="illustration")
    assert out["mediums"] and out["styles"]
    from mcp.server.mcpserver.exceptions import ToolError
    with pytest.raises(ToolError, match="unknown group"):
        srv.get_art_catalog(group="nonsense")


# --- the MCP server, in process (TEST-06)
def test_server_tools_in_process(store, monkeypatch):
    monkeypatch.setattr(srv, "store", store)

    async def session():
        async with Client(srv.mcp) as c:
            tools = {t.name: t for t in (await c.list_tools()).tools}
            writes = {"propose_change", "studio_start", "studio_claim", "studio_submit", "studio_review", "studio_respond",
                      "studio_resolve", "studio_propose", "propose_changes", "submit_work"}
            assert len(tools) == 42 and writes <= tools.keys()
            assert all(tools[n].annotations.read_only_hint is (n not in writes) for n in tools)
            assert (await c.call_tool("list_brands", {})).structured_content["brands"] == ["sample"]
            assert (await c.call_tool("get_brand", {"brand": "sample", "section": "colors"})).structured_content["colors"]
            assert (await c.call_tool("check_palette", {"brand": "sample"})).structured_content["passed"]
            ok = await c.call_tool("check_design", {"brand": "sample", "colors": ["#1F5C4A"], "fonts": ["Inter"]})
            assert ok.structured_content["passed"]
            bad = await c.call_tool("check_design", {"brand": "sample", "pairs": [{"foreground": "blue", "background": "#fff"}]})
            assert bad.is_error and "pairs[0]" in bad.content[0].text and "pydantic" not in bad.content[0].text
            missing = await c.call_tool("get_brand", {"brand": "../../etc"})
            assert missing.is_error and "not a valid brand id" in missing.content[0].text
            art = await c.call_tool("suggest_art", {"volume": "huge"})
            assert art.is_error and "volume" in art.content[0].text and "pydantic" not in art.content[0].text
            assert (await c.call_tool("get_art_dialogue", {})).structured_content["questions"]
            made = await c.call_tool("propose_change", {"brand": "sample", "path": "colors.glow", "new_value": "#F0B04A",
                                                         "reason": "warmer", "proposed_by": "agent"})
            assert not made.is_error
            listed = (await c.call_tool("list_proposals", {"brand": "sample"})).structured_content["proposals"]
            assert [p["id"] for p in listed] == [made.structured_content["id"]]
            (store.brands_dir / "sample/core.yaml").write_text("name: [\n")
            broken = await c.call_tool("get_tokens", {"brand": "sample"})
            assert broken.is_error and "line" in broken.content[0].text

    anyio.run(session)


# --- the CLI at a real terminal (TEST-06, F2)
def run_in_terminal(args, typed: str, env: dict) -> tuple[int, str]:
    master, slave = pty.openpty()
    proc = subprocess.Popen([sys.executable, "-m", "brandos.cli", *args], stdin=slave, stdout=slave, stderr=slave,
                            env={**os.environ, **env, "PYTHONPATH": str(PROJECT)}, close_fds=True)
    os.close(slave)
    out, sent = b"", False
    while True:
        ready, _, _ = select.select([master], [], [], 10)
        if not ready:
            proc.kill()
            break
        try:
            chunk = os.read(master, 4096)
        except OSError:
            break
        if not chunk:
            break
        out += chunk
        if not sent and b": " in out.splitlines()[-1] if out.splitlines() else False:
            os.write(master, typed.encode() + b"\n")
            sent = True
    proc.wait(10)
    os.close(master)
    return proc.returncode, out.decode(errors="replace")


@pytest.mark.skipif(sys.platform == "win32", reason="needs a POSIX terminal")
def test_cli_approve_and_reject_at_a_terminal(store, home):
    env = {"BRANDOS_HOME": str(home), "BRANDOS_BRANDS": str(store.brands_dir)}
    p = propose(store)
    code, out = run_in_terminal(["approve", "sample", p.id], "wrong", env)
    assert code == 1 and "Nothing changed" in out and store.core("sample").version == "1.0"
    code, out = run_in_terminal(["approve", "sample", p.id], p.id, env)
    assert code == 0 and "now v2.0" in out
    q = propose(store, "#F0B04A", "colors.glow", [])
    code, out = run_in_terminal(["reject", "sample", q.id], q.id, env)
    assert code == 0 and store.decisions("sample")[-1].outcome == "rejected"


def test_cli_commands_without_terminal(store, monkeypatch, capsys):
    monkeypatch.setattr(cli, "Store", lambda: store)
    propose(store)
    assert cli.main(["proposals", "sample"]) == 0 and "p0001" in capsys.readouterr().out
    assert cli.main(["validate", "sample"]) == 0
    assert cli.main(["history", "sample"]) == 0
    assert cli.main(["validate", "nope"]) == 1 and "no brand 'nope'" in capsys.readouterr().err
    monkeypatch.setattr(sys, "stdin", io.StringIO())
    assert cli.main(["reject", "sample", "p0001"]) == 2
    assert cli.main(["rollback", "sample", "1.0"]) == 2
    assert cli.main(["art"]) == 2


def test_core11_new_without_template(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("BRANDOS_BRANDS", str(tmp_path / "b"))
    monkeypatch.setattr(cli, "Store", lambda brands=None: Store(tmp_path / "empty", brands=brands))
    assert cli.main(["new", "acme", "Acme"]) == 1
    assert "template" in capsys.readouterr().err
