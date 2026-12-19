"""Phase 0.5 golden path: a new company builds its brand step by step, from `brandos init` to the brand book.

Integrator-owned (the CEO merges changes to it). It uses only the waist: models, builder contracts, the builder
functions' pinned signatures and Store's public methods. Approvals are made through Store methods in the test, as a
person's terminal would, never through the CLI or an MCP tool. Each test carries the lanes it needs; the CEO removes
a test's `@pending` marker when those lanes are merged and it passes. Phase 0.5 exits with no `@pending` marker left.
"""
import ast
import shutil
from pathlib import Path

import pytest
import yaml
from pydantic import TypeAdapter

import brandos.store as st
from brandos import scaffold
from brandos.builder import book, contracts, fonts, logo, names, palettes, rivals, starter, steps, strategy, voice
from brandos.builder.contracts import PaletteAnswers, StrategyDraft, TypeAnswers, VoiceGuide
from brandos.color import contrast, distance
from brandos.models import (
    CHANGE_SET_PATH,
    Change,
    DIALOGUE_STEPS,
    REQUIRED_LOGO_KINDS,
    STEP_ORDER,
    ChangeSet,
    Core,
    FontCatalog,
    LogoVersion,
    Rival,
    RivalExample,
    SubBrand,
)
from brandos.store import BrandError, Store

PROJECT = Path(__file__).resolve().parent.parent
SAMPLE = PROJECT / "brands" / "sample" / "core.yaml"
RIVAL_LEADS = {"northlight": ("Northlight", "#1D3F8F"), "ember": ("Ember", "#D9482B")}  # the spec's acceptance leads
EVIDENCE = "The founder's answers in the builder dialogue, 2026-12-19"
CHANGES = TypeAdapter(list[Change])


def pending(*lanes: str):
    return pytest.mark.xfail(reason=f"needs lane(s) {', '.join(lanes)}", strict=False)


def _tree(folder: Path) -> dict[str, tuple[int, int]]:
    return {p.relative_to(folder).as_posix(): (p.stat().st_mtime_ns, p.stat().st_size)
            for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.name != ".brandos.lock"}


@pytest.fixture(scope="session")
def program_copy(tmp_path_factory):
    """A temp copy of the program's data: rules, art, studio data, builder data and the sample template."""
    home = tmp_path_factory.mktemp("program-home")
    for folder in ("rules", "art", "studio", "builder"):
        shutil.copytree(PROJECT / folder, home / folder, ignore=shutil.ignore_patterns("__pycache__", "*.py"))
    shutil.copytree(PROJECT / "brands" / "sample", home / "brands" / "sample")
    return home


@pytest.fixture(autouse=True)
def hermetic(monkeypatch, program_copy):
    """Every fallback lands in a temp copy, never the repo: a regression cannot write into brands/ or builder/."""
    for name in ("BRANDOS_HOME", "BRANDOS_BRANDS", "BRANDOS_PROJECT", "BRANDOS_CLI", "BRANDOS_CONFIG"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("BRANDOS_HOME", str(program_copy))
    monkeypatch.setattr(st, "ROOT", program_copy)
    monkeypatch.setattr(Store.__init__, "__defaults__", (program_copy, None, None))
    before = {f: _tree(PROJECT / f) for f in ("brands", "builder")}
    yield
    assert {f: _tree(PROJECT / f) for f in ("brands", "builder")} == before, "a golden test wrote into the repo"


@pytest.fixture
def repo(tmp_path, monkeypatch) -> tuple[Path, Store]:
    """`brandos init acme` in an empty folder: the sample's invented values, an empty patterns.yaml."""
    root = tmp_path / "acme-brand"
    (root / ".git").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    scaffold.init(root, "acme", "Acme")
    store = Store(company=root)
    assert store.brands_dir.resolve().is_relative_to(root.resolve())
    return root, store


def evidenced(changes):
    """The agent cites the person's answers as evidence on every change that can carry it; locked sample values need
    it (OQ-BB-04, OQ-BB-09)."""
    return [c.model_copy(update={"evidence": [EVIDENCE]}) if "evidence" in type(c).model_fields else c
            for c in CHANGES.validate_python(changes)]


def approved(store: Store, brand: str, changes, reason: str = "Chosen in the builder") -> ChangeSet:
    """Propose a change set as the agent would, then approve it as the person would (Store method, not the CLI)."""
    cs = store.propose_changes(brand, evidenced(changes), reason, [], "golden-agent")
    assert isinstance(cs, ChangeSet) and cs.status == "open"
    store.approve(brand, cs.id, "golden-person")
    return cs


def state(store: Store, brand: str = "acme"):
    found = store.logo(brand)
    return steps.builder_steps(store.core(brand), Store(brands=st.ROOT / "brands").core("sample"),
                               store.proposals(brand, None), store.decisions(brand), store.rivals(brand),
                               found[1] if found else None, store.patterns(brand))


def with_rivals(store: Store) -> None:
    for rid, (name, lead) in RIVAL_LEADS.items():
        store.add_rival("acme", Rival(schema_version=1, id=rid, name=name, lead_color=lead))
    approved(store, "acme", [{"op": "replace", "path": "competitors",
                              "value": [{"name": n, "lead_color": c} for n, c in RIVAL_LEADS.values()]}])


# --- FR-BB-01: steps and dialogues -------------------------------------------------------------------------

@pending("B")
def test_dialogues_load_and_cite_real_rules(repo):
    _, store = repo
    known = {r.id for r in store.rules()}
    for step in DIALOGUE_STEPS:
        d = store.builder_dialogue(step)
        assert d.step == step and set(d.rules) <= known, step


@pending("B")
def test_dialogue_answers_match_contracts(repo):
    """The colours and type questions are the suggesters' inputs, so an agent passes answers straight through."""
    _, store = repo
    assert {q.id for q in store.builder_dialogue("colors").questions} == set(PaletteAnswers.model_fields) - {"seed"}
    assert {q.id for q in store.builder_dialogue("type").questions} == set(TypeAnswers.model_fields)


@pending("A", "B")
def test_a_new_brand_starts_at_strategy(repo):
    _, store = repo
    found = state(store)
    assert [s.step for s in found.steps] == list(STEP_ORDER)
    assert {s.status for s in found.steps} == {"not_started"} and found.next == "strategy"
    # init named the brand Acme, not the sample's Moorlamp: a differing name is not an approved name step. Only a
    # decision on `name` approves it (steps.builder_steps, CR-7 Amendment 1).
    assert store.core("acme").name != Store(brands=st.ROOT / "brands").core("sample").name


# --- FR-BB-02, FR-BB-09: strategy as one change set ----------------------------------------------------------

DRAFT = StrategyDraft(audience="Small cafes that roast their own beans",
                      positioning="For small roasters, the only scale that logs every batch for them.",
                      promise="Every batch is logged without typing", proof="The scale writes the log itself")


@pending("A", "B")
def test_strategy_step_is_one_approved_change_set(repo):
    root, store = repo
    check = strategy.check_strategy(DRAFT)
    assert check.passed and "keep-the-promise" in check.judge
    before = len(store.decisions("acme"))
    cs = approved(store, "acme", strategy.strategy_changes(store.core("acme"), DRAFT))
    core = store.core("acme")
    assert (core.strategy["audience"].value, core.strategy["positioning"].value, core.strategy["promise"].value) == (
        DRAFT.audience, DRAFT.positioning, DRAFT.promise)
    decisions = store.decisions("acme")
    assert len(decisions) == before + 1 and decisions[-1].proposal == cs.id and decisions[-1].path == CHANGE_SET_PATH
    assert decisions[-1].changes and all(c.old is not None for c in decisions[-1].changes)
    assert core.version == "2.0"  # the sample's strategy is locked: a major version (ADR-008)
    found = state(store)
    assert found.steps[0].status == "approved" and found.next == "rivals"


# --- FR-BB-11 to 13: rivals ---------------------------------------------------------------------------------

@pending("A")
def test_rivals_are_person_records_and_feed_the_colour_check(repo, tmp_path):
    root, store = repo
    with_rivals(store)
    assert [r.id for r in store.rivals("acme")] == ["ember", "northlight"]
    assert [c.lead_color for c in store.core("acme").competitors] == ["#1D3F8F", "#D9482B"]
    ad = tmp_path / "incoming" / "spring-ad.png"
    ad.parent.mkdir()
    ad.write_bytes(b"\x89PNG\r\n\x1a\nnot really an image")
    example = RivalExample(file="spring-ad.png", kind="ad", source="https://northlight.example/spring",
                           seen="2026-12-01", added_by="golden-person")
    updated = store.add_rival_example("acme", "northlight", example, ad)
    assert updated.examples == [example]
    assert (root / "brands" / "acme" / "rivals" / "northlight" / "spring-ad.png").read_bytes() == ad.read_bytes()
    with pytest.raises(BrandError):
        store.add_rival_example("acme", "northlight", example, ad)  # never overwrites
    with pytest.raises(ValueError):
        RivalExample(link="file:///etc/passwd", kind="page", source="https://x.example/a", seen="2026-12-01", added_by="p")
    scaffold.new_brand(store, "acme-kids", "Acme Kids", "acme")
    assert [r.id for r in store.rivals("acme-kids")] == ["ember", "northlight"]  # inherited whole (FR-BB-12)


# --- FR-BB-03: name -----------------------------------------------------------------------------------------

@pending("A", "B")
def test_name_step(repo):
    _, store = repo
    report = names.check_names(["Moorlamp", "Rivala", "X9"], [c.name for c in store.core("acme").competitors],
                               store.brands())
    by = {n.name: n for n in report.names}
    assert by["Moorlamp"].passed and not by["Rivala"].passed and not by["X9"].passed
    assert all(contracts.PERSON_NAME_CHECK in n.person for n in report.names)
    version = store.core("acme").version
    assert {s.step: s.status for s in state(store).steps}["name"] == "not_started"
    approved(store, "acme", [{"op": "set", "path": "name", "value": "Moorlamp"}])
    core = store.core("acme")
    assert core.name == "Moorlamp" and core.version == f"{int(version.split('.')[0]) + 1}.0"  # OQ-BB-05
    # the name now equals the template's, yet the step is approved: by the decision on `name`, not by the value
    assert {s.step: s.status for s in state(store).steps}["name"] == "approved"


# --- FR-BB-04: voice ----------------------------------------------------------------------------------------

GUIDE = VoiceGuide(tone=["plain", "warm"], use=["fix", "log"], avoid=["revolutionary"],
                   examples=["Your scale keeps the log.", "Every batch, written down.", "Weigh it once."])


@pending("A", "B")
def test_voice_step(repo):
    _, store = repo
    assert voice.check_voice(GUIDE).passed
    bad = GUIDE.model_copy(update={"examples": [*GUIDE.examples, "A revolutionary scale."]})
    assert not voice.check_voice(bad).passed
    approved(store, "acme", voice.voice_changes(store.core("acme"), GUIDE))
    assert voice.voice_guide(store.core("acme")) == GUIDE


# --- FR-BB-05, FR-BB-09: palette as a change set, one decision, rollback ----------------------------------

@pending("A", "C")
def test_palette_change_set_replaces_the_palette_and_rolls_back(repo):
    _, store = repo
    with_rivals(store)
    core, config = store.core("acme"), store.config
    found = palettes.suggest_palettes(core, PaletteAnswers(hues=["green"], seed=7), config)
    assert found.palettes and found == palettes.suggest_palettes(core, PaletteAnswers(hues=["green"], seed=7), config)
    pick = found.palettes[0]
    by_key = {c.key: c.value for c in pick.colors}
    lead = next(c.value for c in pick.colors if c.role == "lead")
    assert all(distance(lead, rival) >= config.thresholds.rival_distance for _, rival in RIVAL_LEADS.values())
    for p in pick.pairs:
        assert contrast(by_key[p.foreground], by_key[p.background]) >= getattr(config.thresholds.contrast, p.use)
    old = store.core("acme")
    before = len(store.decisions("acme"))
    approved(store, "acme", palettes.palette_changes(old, pick))
    new = store.core("acme")
    assert {k: c.value for k, c in new.colors.items()} == by_key and new.pairs == pick.pairs
    assert len(store.decisions("acme")) == before + 1
    store.rollback("acme", old.version, "golden-person", "back to the old palette")
    restored = store.core("acme")
    assert restored.colors == old.colors and restored.pairs == old.pairs


@pending("A")
def test_a_change_set_with_an_unknown_pair_colour_saves_nothing(repo):
    root, store = repo
    folder = root / "brands" / "acme"
    before = _tree(folder)
    with pytest.raises(BrandError):
        store.propose_changes("acme", [{"op": "replace", "path": "pairs",
                                        "value": [{"foreground": "nope", "background": "paper", "use": "text"}]}],
                              "Bad pair", [], "golden-agent")
    assert _tree(folder) == before


@pending("A")
def test_a_sub_brand_change_set_writes_only_the_child(repo):
    """ADR-004, ADR-008: an override, an added key and a replaced list land in the child's file; nothing else."""
    root, store = repo
    scaffold.new_brand(store, "acme-kids", "Acme Kids", "acme")
    parent_text = (root / "brands" / "acme" / "core.yaml").read_text(encoding="utf-8")
    approved(store, "acme-kids", [
        {"op": "set", "path": "colors.glow", "value": "#F2C14E"},
        {"op": "add", "path": "colors.spark", "item": {"value": "#FFD23F", "role": "support", "status": "flexible",
                                                      "reason": "Play"}},
        {"op": "replace", "path": "pairs", "value": [{"foreground": "ink", "background": "spark", "use": "text"}]}])
    own = store.own("acme-kids")
    assert isinstance(own, SubBrand) and own.extends == "acme"
    assert set(own.colors) == {"glow", "spark"} and own.strategy == {} and own.pairs is not None
    assert (root / "brands" / "acme" / "core.yaml").read_text(encoding="utf-8") == parent_text
    with pytest.raises(BrandError):  # a child cannot remove its parent's key (OQ-P0-08)
        store.propose_changes("acme-kids", [{"op": "remove", "path": "colors.alert"}], "Drop alert", [], "golden-agent")


@pending("A")
def test_single_path_proposals_still_work_beside_change_sets(repo):
    """BR-BB-05: a single path proposes, approves and records as before; a later change set on its path makes it
    stale (ADR-008 rule 8)."""
    root, store = repo
    p = store.propose("acme", "colors.glow", "#E9A43E", "Warmer", [], "golden-agent")
    store.approve("acme", p.id, "golden-person")
    raw = yaml.safe_load((root / "brands" / "acme" / "decisions.yaml").read_text(encoding="utf-8"))
    assert raw[-1]["path"] == "colors.glow" and "changes" not in raw[-1]
    stale = store.propose("acme", "colors.ink", "#111111", "Darker", [], "golden-agent")
    approved(store, "acme", [{"op": "set", "path": "colors.ink", "value": "#121212"}])
    with pytest.raises(BrandError, match="changed since"):
        store.approve("acme", stale.id, "golden-person")


@pending("A")
def test_a_value_changed_away_and_back_still_makes_older_proposals_stale(repo):
    """ADR-008 rule 8: staleness is judged by later decisions, not by comparing values. glow goes A -> B -> A; a
    proposal (single path or change set) made while it was A is stale although the value is A again."""
    _, store = repo
    a = store.core("acme").colors["glow"].value
    single = store.propose("acme", "colors.glow", "#E9A43E", "Warmer", [], "golden-agent")
    as_set = store.propose_changes("acme", [{"op": "set", "path": "colors.glow", "value": "#EBA640"}], "Warmer still",
                                   [], "golden-agent")
    approved(store, "acme", [{"op": "set", "path": "colors.glow", "value": "#D9963A"}])   # A -> B
    approved(store, "acme", [{"op": "set", "path": "colors.glow", "value": a}])           # B -> A
    assert store.core("acme").colors["glow"].value == a
    for p in (single, as_set):
        with pytest.raises(BrandError, match="changed since"):
            store.approve("acme", p.id, "golden-person")


# --- FR-BB-06: type -----------------------------------------------------------------------------------------

# Invented families for the test only: the shipped catalogue holds only families someone verified (ADR-010).
CATALOG = FontCatalog.model_validate({"schema_version": 1, "fonts": [
    {"family": f"Testfont {name}", "category": cat, "voice": ["plain", "warm"], "scripts": ["latin"],
     "license": "OFL-1.1", "license_source": f"https://fonts.example/{name.lower()}/OFL.txt", "checked": "2026-12-19",
     "checked_by": "golden"} for name, cat in (("Serif", "serif"), ("Sans", "sans"), ("Slab", "slab"), ("Mono", "mono"))]})


@pending("A", "C")
def test_type_step(repo):
    _, store = repo
    found = fonts.suggest_type(store.core("acme"), TypeAnswers(feel=["warm"]), CATALOG)
    assert 2 <= len(found.pairs) <= 4 and contracts.PERSON_FONT_CHECK in found.person
    assert all(note.license_source.startswith("https://") for p in found.pairs for note in p.licenses)
    pick = found.pairs[0]
    approved(store, "acme", fonts.type_changes(store.core("acme"), pick))
    core = store.core("acme")
    assert (core.type["display"].value, core.type["body"].value) == (pick.display, pick.body)
    assert store.fonts().schema_version == 1


# --- art: the existing dialogue, recorded as a change set ---------------------------------------------------

@pending("A")
def test_art_step(repo):
    _, store = repo
    catalog, _ = store.art()
    medium, style = catalog.mediums[0].id, catalog.styles[0].id
    item = {"status": "flexible", "reason": "Chosen from suggest_art"}
    assert store.core("acme").art == {}
    # art values are catalogue ids, for set and add alike (ADR-008 rule 1, CR-7 Amendment 1); checked while the
    # brand has no art yet, so the only reason to refuse is the id
    for bad in ({"op": "set", "path": "art.medium", "value": "not-a-medium"},
                {"op": "add", "path": "art.medium", "item": {"value": "not-a-medium", **item}},
                {"op": "add", "path": "art.style", "item": {"value": "not-a-style", **item}}):
        with pytest.raises(BrandError, match="art"):
            store.propose_changes("acme", [bad], "x", [], "golden-agent")
    approved(store, "acme", [{"op": "add", "path": "art.medium", "item": {"value": medium, **item}},
                             {"op": "add", "path": "art.style", "item": {"value": style, **item}}])
    assert (store.core("acme").art["medium"].value, store.core("acme").art["style"].value) == (medium, style)


# --- FR-BB-07: logo -----------------------------------------------------------------------------------------

def _svg(fill: str) -> bytes:
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10" fill="{fill}"/></svg>'.encode()


@pending("A", "D")
def test_logo_step(repo, tmp_path):
    root, store = repo
    with_rivals(store)
    core = store.core("acme")
    brief = logo.logo_brief(core, store.rivals("acme"))
    assert core.name in brief and all(name in brief for name, _ in RIVAL_LEADS.values())
    assert all(kind in brief for kind in REQUIRED_LOGO_KINDS)
    incoming = tmp_path / "logo-files"
    incoming.mkdir()
    for kind, key in zip(REQUIRED_LOGO_KINDS, ("lead", "ink", "paper"), strict=True):
        (incoming / f"{kind}.svg").write_bytes(_svg(core.colors[key].value))
        store.add_logo_version("acme", LogoVersion(id=kind, kind=kind, file=f"{kind}.svg", colors=[key]), incoming / f"{kind}.svg")
    store.set_logo_size("acme", 24, 0.25)
    folder, record = store.logo("acme")
    assert folder == root / "brands" / "acme" / "logo" and len(record.versions) == 3
    assert set(store.logo_files("acme")) == {f"{kind}.svg" for kind in REQUIRED_LOGO_KINDS}
    assert logo.check_logo(core, record, store.logo_files("acme")).passed
    (incoming / "stray.svg").write_bytes(_svg("#123456"))
    store.add_logo_version("acme", LogoVersion(id="stray", kind="full-color", file="stray.svg"), incoming / "stray.svg")
    folder, record = store.logo("acme")
    result = logo.check_logo(core, record, store.logo_files("acme"))
    assert not result.passed and any("#123456" in f.message for f in result.findings)


# --- FR-BB-08, FR-BB-10: starter patterns, then the book ----------------------------------------------------

@pending("A", "D")
def test_starter_patterns_then_the_book(repo):
    root, store = repo
    core = store.core("acme")
    draft = starter.starter_patterns(core)
    assert {p.id for p in draft.patterns} == {"social-post", "website-hero", "business-card"}
    store.start_patterns("acme", draft)              # replaces init's empty patterns.yaml
    assert len(store.patterns("acme").patterns) == len(draft.patterns)
    with pytest.raises(BrandError):
        store.start_patterns("acme", draft)          # only when the brand has no patterns
    pending_set = store.propose_changes("acme", [{"op": "set", "path": "colors.glow", "value": "#E9A43E"}], "Warmer",
                                        [], "golden-agent")
    html = book.book_html(store.core("acme"), store.lineage("acme"), store.proposals("acme"), store.patterns("acme"),
                          None, {}, store.rules())
    for c in core.colors.values():
        assert c.value in html
    assert "://" not in html.replace('xmlns="http://www.w3.org/2000/svg"', "")  # no network URL
    assert pending_set.id in html  # pending proposals are listed, apart from the approved values


@pending("D")
def test_the_book_escapes_brand_text(repo):
    _, store = repo
    core = store.core("acme")
    hostile = core.model_copy(update={"name": "<script>alert(1)</script>"})
    html = book.book_html(hostile, store.lineage("acme"), [], None, None, {}, store.rules())
    assert "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html


@pending("D")
def test_validate_warnings_name_unmatched_rivals(repo):
    _, store = repo
    core = store.core("acme")  # competitors Rival A, B, C from the sample
    warnings = rivals.rival_warnings(core, [Rival(schema_version=1, id="northlight", name="Northlight", lead_color="#1D3F8F")])
    assert any("Northlight" in w for w in warnings) and any("Rival A" in w for w in warnings)


# --- FR-BB-14: the connector surface ------------------------------------------------------------------------

BUILDER_TOOLS = {"get_builder_steps", "get_builder_dialogue", "check_strategy", "check_names", "check_voice",
                 "suggest_palettes", "suggest_type", "get_logo_brief", "check_logo", "get_starter_patterns", "get_rivals",
                 "propose_changes"}


@pending("E")
def test_mcp_builder_tools_are_named_and_only_propose_changes_writes():
    tree = ast.parse((PROJECT / "brandos" / "adapters" / "mcp.py").read_text(encoding="utf-8"))
    tools = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.FunctionDef):
            for d in n.decorator_list:
                if isinstance(d, ast.Call) and getattr(d.func, "id", None) == "tool":
                    tools[n.name] = bool(d.args) and getattr(d.args[0], "id", None) == "WRITE"
    assert BUILDER_TOOLS <= set(tools)
    assert {name for name in BUILDER_TOOLS if tools[name]} == {"propose_changes"}


@pending("E")
def test_cli_builder_commands_exist():
    from brandos import cli
    for argv in (["builder", "--help"], ["rival", "--help"], ["logo", "--help"], ["patterns", "--help"], ["book", "--help"]):
        with pytest.raises(SystemExit) as e:
            cli.main(argv)
        assert e.value.code == 0, argv


def test_golden_fixture_is_a_fresh_company_repo(repo):
    """Not pending: the starting point every test above shares works today."""
    root, store = repo
    assert store.brands() == ["acme"] and isinstance(store.core("acme"), Core)
    assert (root / "brands" / "acme" / "patterns.yaml").is_file() and store.patterns("acme").patterns == []
