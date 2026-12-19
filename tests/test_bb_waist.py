"""Phase 0.5 narrow waist: the shapes and seams every Brand Builder lane builds on (ADR-007 to ADR-011).

Integrator-owned. A lane that needs one of these to change files a CR; it never edits this file.
"""
import ast
import hashlib
import importlib.util
import inspect
import shutil
from pathlib import Path
from typing import get_args

import pytest
import yaml
from pydantic import TypeAdapter, ValidationError

from brandos import models
from brandos.builder import book, contracts, fonts, logo, names, palettes, rivals, starter, steps, strategy, voice
from brandos.models import (
    CHANGE_SET_PATH,
    DIALOGUE_STEPS,
    MAX_CHANGES,
    REQUIRED_LOGO_KINDS,
    STEP_ORDER,
    BuilderDialogue,
    Change,
    ChangeSet,
    Decision,
    FontCatalog,
    Logo,
    Proposal,
    Rival,
    RivalExample,
    change_summary,
)
from brandos.store import Store, _core_text, _dump, _record

PROJECT = Path(__file__).resolve().parent.parent
FIXTURES = PROJECT / "tests" / "fixtures" / "bb"
CHANGES = TypeAdapter(list[Change])


@pytest.fixture(autouse=True)
def hermetic(monkeypatch, tmp_path):
    for name in ("BRANDOS_HOME", "BRANDOS_BRANDS", "BRANDOS_PROJECT", "BRANDOS_CLI", "BRANDOS_CONFIG"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)


# --- BR-BB-05: today's records load and dump byte for byte ----------------------------------------------

# Written by main at 4c48ac5 (before Phase 0.5) with Store.propose / approve / reject / rollback on the sample and a
# sub-brand. A changed hash means someone regenerated the evidence; that is a CR, never a test fix.
FIXTURE_SHA256 = {
    "kids/core.yaml": "5deb796a98324ffa412d53e5196ad541f8b1122ae342d9765ee38e16743003eb",
    "kids/decisions.yaml": "03024118658ae0b705e0ad4c09058b5d497fc1be27fcb0e77c6ad97f1a2567e2",
    "kids/history/core-0.1.yaml": "828c6090e37f9d446717bb98823671fe0f7c1b023dbbf360dc2d15ceb71a5e99",
    "kids/proposals/p0001.yaml": "82703daf33c17bd7a570f035cd1f5c7b75031939a6573edacf9efac83fdeb733",
    "sample/core.yaml": "a93c5cbc9efc735b4571b935800e8e57d7fe46efbb0efe2b5511a66b8e26b150",
    "sample/decisions.yaml": "ee60728b75ae17bd5b1b896d85e3448e2a1f28b02a7c309e8e49ca2f473614d7",
    "sample/history/core-1.0.yaml": "f9663c057f102c7e824ad0343f3d00211bfba0a219813d0ee87d2fa325a50184",
    "sample/history/core-1.1.yaml": "6d5d72ad50b5c430546709cae5b4ee3bcddb94f1da8b6036429742db99fcd277",
    "sample/proposals/p0001.yaml": "707f177d4eaff52b74bb44602aac9e59672a60b8898c252a7d01a2376ec9c715",
    "sample/proposals/p0002.yaml": "7733c9ea8c816883a4d1382c974fc13189a0c7fb3d9d71e5572717ed0dca3830",
    "sample/proposals/p0003.yaml": "327e9ef7c01b4d3158e72392d2ba29a766196dd0faca69da9711879f879f14e6",
}


def _text(rel: str) -> str:
    return (FIXTURES / rel).read_text(encoding="utf-8")


def test_fixtures_are_mains_records():
    found = {p.relative_to(FIXTURES).as_posix() for p in FIXTURES.rglob("*.yaml")}
    assert found == set(FIXTURE_SHA256)
    for rel, sha in FIXTURE_SHA256.items():
        assert hashlib.sha256((FIXTURES / rel).read_bytes()).hexdigest() == sha, rel


@pytest.mark.parametrize("rel", sorted(r for r in FIXTURE_SHA256 if "/proposals/" in r))
def test_existing_proposals_load_and_dump_unchanged(rel):
    """A proposal file without `kind` is a Proposal and dumps exactly as Store.propose wrote it (ADR-007)."""
    data = yaml.safe_load(_text(rel))
    assert "kind" not in data
    p = Proposal.model_validate(data)
    assert _dump(p.model_dump()) == _text(rel)
    with pytest.raises(ValidationError):
        ChangeSet.model_validate(data)


@pytest.mark.parametrize("rel", ["sample/decisions.yaml", "kids/decisions.yaml"])
def test_existing_decisions_load_and_dump_unchanged(rel):
    """Decision.changes defaults to None and decisions are dumped with exclude_none, so old entries keep their bytes."""
    decisions = [Decision.model_validate(d) for d in yaml.safe_load(_text(rel))]
    assert all(d.changes is None for d in decisions)
    assert _dump([d.model_dump(exclude_none=True) for d in decisions]) == _text(rel)


@pytest.mark.parametrize("rel", sorted(r for r in FIXTURE_SHA256 if "/history/" in r or r.endswith("core.yaml")))
def test_existing_core_and_history_load_and_dump_unchanged(rel):
    assert _core_text(_record(yaml.safe_load(_text(rel)), rel)) == _text(rel)


def test_the_store_reads_old_records_and_appends_without_changing_them(tmp_path):
    """Through the store: old proposals read as Proposal, history and decisions read, and a new decision appended
    after them leaves every earlier byte in place (decisions.yaml is rewritten whole on each append)."""
    brands = tmp_path / "brands"
    shutil.copytree(FIXTURES, brands)
    store = Store(brands=brands)
    for brand in ("sample", "kids"):
        assert all(type(p) is Proposal for p in store.proposals(brand, None))
        assert store.decisions(brand) and store.history(brand)
    assert store.core("kids").extends == "sample"
    before = (brands / "sample" / "decisions.yaml").read_text(encoding="utf-8")
    store.reject("sample", "p0003", "fixture-person", "not now")
    after = (brands / "sample" / "decisions.yaml").read_text(encoding="utf-8")
    assert after.startswith(before) and "changes" not in after


def test_replaying_mains_scenario_writes_the_same_bytes(tmp_path, monkeypatch):
    """BR-BB-05 for the kernel: the scenario that wrote the fixtures, replayed through today's Store with the clock
    pinned to the fixtures' timestamps, writes every proposal, decision, history and core file byte for byte. Lane A
    refactors the single-path code (ADR-008 rule 1) under this test."""
    import brandos.store as st
    stamps = iter([yaml.safe_load(_text("sample/proposals/p0001.yaml"))["created"],
                   *[d["date"] for d in yaml.safe_load(_text("sample/decisions.yaml"))[:1]],
                   yaml.safe_load(_text("sample/proposals/p0002.yaml"))["created"],
                   yaml.safe_load(_text("sample/decisions.yaml"))[1]["date"],
                   yaml.safe_load(_text("sample/proposals/p0003.yaml"))["created"],
                   yaml.safe_load(_text("sample/decisions.yaml"))[2]["date"],
                   yaml.safe_load(_text("kids/proposals/p0001.yaml"))["created"],
                   yaml.safe_load(_text("kids/decisions.yaml"))[0]["date"]])
    monkeypatch.setattr(st, "_now", lambda: next(stamps))
    brands = tmp_path / "brands"
    (brands / "sample").mkdir(parents=True)
    (brands / "sample" / "core.yaml").write_text((PROJECT / "brands" / "sample" / "core.yaml").read_text(encoding="utf-8"),
                                                 encoding="utf-8")
    (brands / "kids").mkdir()
    (brands / "kids" / "core.yaml").write_text(_text("kids/history/core-0.1.yaml"), encoding="utf-8")
    s = Store(root=PROJECT, brands=brands)
    s.approve("sample", s.propose("sample", "colors.glow", "#E9A43E", "Warmer lamplight", [], "fixture-agent").id, "fixture-person")
    s.reject("sample", s.propose("sample", "colors.ink", "#000000", "Pure black", [], "fixture-agent").id, "fixture-person",
             "too harsh")
    s.propose("sample", "colors.lead", "#1F5C4B", "A shade lighter", ["Print proofs looked darker than screen"], "fixture-agent")
    s.rollback("sample", "1.0", "fixture-person", "back to the first lamp colour")
    s.approve("kids", s.propose("kids", "colors.glow", "#F2C14E", "Brighter for kids", [], "fixture-agent").id, "fixture-person")
    written = {p.relative_to(brands).as_posix(): p.read_text(encoding="utf-8") for p in brands.rglob("*.yaml")}
    assert written == {rel: _text(rel) for rel in FIXTURE_SHA256}


def test_proposal_and_decision_fields_are_pinned():
    """Proposal is unchanged; Decision only gains `changes` (CR-7)."""
    assert list(Proposal.model_fields) == ["id", "path", "old_value", "new_value", "reason", "evidence", "proposed_by",
                                           "created", "base_version", "status", "findings"]
    assert list(Decision.model_fields) == ["proposal", "outcome", "path", "old_value", "new_value", "reason", "evidence",
                                           "proposed_by", "decided_by", "date", "version", "core_sha256", "changes"]


# --- change sets (FR-BB-09, ADR-007) ---------------------------------------------------------------------

ITEM = {"value": "Warm and plain", "status": "flexible", "reason": "Fits the promise"}
COLOR = {"value": "#2a6f97", "role": "support", "status": "flexible", "reason": "Calm second colour"}
PAIR = {"foreground": "ink", "background": "paper", "use": "text"}
EVERY_OP = [
    {"op": "set", "path": "colors.lead", "value": "#1F5C4A", "evidence": ["Tested in print"]},
    {"op": "set", "path": "name", "value": "Lumen"},
    {"op": "add", "path": "colors.sky", "item": COLOR},
    {"op": "add", "path": "voice.examples", "item": ITEM},
    {"op": "remove", "path": "colors.glow"},
    {"op": "replace", "path": "pairs", "value": [PAIR]},
    {"op": "replace", "path": "competitors", "value": [{"name": "Rival A", "lead_color": "#1D3F8F"}]},
]


def change_set(changes=EVERY_OP, **extra) -> dict:
    return {"kind": "change_set", "id": "p0004", "changes": changes, "reason": "New palette", "proposed_by": "agent",
            "created": "2026-12-19T10:00:00+00:00", "base_version": "1.0", **extra}


def test_change_set_round_trips():
    cs = ChangeSet.model_validate(change_set())
    assert [type(c).__name__ for c in cs.changes] == ["SetValue", "SetValue", "AddItem", "AddItem", "RemoveItem",
                                                      "ReplacePairs", "ReplaceCompetitors"]
    assert cs.changes[2].item.value == "#2A6F97"  # colours are normalized like every brand colour
    dumped = yaml.safe_load(_dump(cs.model_dump(exclude_none=True)))
    assert ChangeSet.model_validate(dumped) == cs
    assert "old" not in dumped["changes"][0]  # absent until the store fills it


def test_every_change_op_is_known():
    """A sixth op is a CR against models.py and an ADR-008 rule; this fails until both exist."""
    tags = {a.__metadata__[0].tag for a in get_args(get_args(Change)[0])}
    assert tags == {"set", "add", "remove", "replace-pairs", "replace-competitors"}


def test_change_set_reads_as_one_line_where_a_proposal_is_expected():
    """The CLI list and the studio dashboard read p.path, p.old_value and p.new_value (ADR-007)."""
    cs = ChangeSet.model_validate(change_set())
    assert cs.path == CHANGE_SET_PATH == "+" and cs.old_value == "1.0"
    assert cs.new_value == ("7 changes: set colors.lead, set name, add colors.sky, add voice.examples, remove colors.glow, "
                            "replace pairs, replace competitors")
    assert "path" not in cs.model_dump()


def test_change_summary_fits_a_line():
    many = CHANGES.validate_python([{"op": "remove", "path": f"voice.key-with-a-long-name-{i}"} for i in range(MAX_CHANGES)])
    text = change_summary(many)
    assert len(text) <= 500 and text.endswith(" ...") and text.startswith("60 changes: ")
    assert change_summary(many[:1]) == "1 change: remove voice.key-with-a-long-name-0"


@pytest.mark.parametrize("bad", [
    [{"op": "rename", "path": "colors.lead", "value": "x"}],                  # unknown op
    [{"op": "replace", "path": "colors", "value": []}],                       # only pairs or competitors replace
    [{"op": "set", "path": "colors.lead", "value": "#000000"},
     {"op": "remove", "path": "colors.lead"}],                                # one change per path
    [{"op": "add", "path": "colors.sky", "item": ITEM}],                      # a colour needs a role
    [{"op": "add", "path": "voice.sky", "item": COLOR}],                      # a role only under colors
    [{"op": "add", "path": "name", "item": ITEM}],                            # name is set, never added
    [{"op": "remove", "path": "name"}],
    [{"op": "set", "path": "pairs", "value": "x"}],                           # lists are replaced whole
    [{"op": "set", "path": "logo.full", "value": "x"}],                       # not a core section
    [{"op": "set", "path": "colors.Lead", "value": "#000000"}],               # keys are slugs
    [{"op": "replace", "path": "pairs", "value": []}],                        # a brand needs a pair
    [{"op": "set", "path": "colors.lead", "value": "#000000", "colour": 1}],  # unknown key
    [],                                                                        # nothing to change
    [{"op": "remove", "path": f"voice.k{i}"} for i in range(MAX_CHANGES + 1)],  # too many
])
def test_change_set_rejects(bad):
    with pytest.raises(ValidationError):
        ChangeSet.model_validate(change_set(bad))


def test_change_set_and_proposal_never_read_as_each_other():
    """An older Brand OS refuses a change-set file by name, never misreads it (ADR-007)."""
    with pytest.raises(ValidationError, match="kind"):
        Proposal.model_validate({**change_set(), "path": "colors.lead", "old_value": "a", "new_value": "b"})
    with pytest.raises(ValidationError):
        ChangeSet.model_validate({**change_set(), "kind": "proposal"})


def test_decision_with_changes_round_trips_and_one_without_has_no_key():
    filled = [{**EVERY_OP[0], "old": "#1F5C4A"}, {"op": "remove", "path": "colors.glow", "old": {**COLOR, "role": "support"}}]
    d = Decision(proposal="p0004", path=CHANGE_SET_PATH, old_value="1.0", new_value="2 changes: ...", reason="r",
                 decided_by="person", date="2026-12-19", version="2.0", changes=CHANGES.validate_python(filled))
    text = _dump([d.model_dump(exclude_none=True)])
    assert Decision.model_validate(yaml.safe_load(text)[0]) == d
    plain = d.model_copy(update={"changes": None})
    assert "changes" not in plain.model_dump(exclude_none=True)


# --- rivals and logo (FR-BB-07, FR-BB-11, ADR-009) -------------------------------------------------------

EXAMPLE = {"link": "https://rival-a.example/spring", "kind": "ad", "source": "https://rival-a.example/spring",
           "seen": "2026-12-01", "added_by": "chirag"}
RIVAL = {"schema_version": 1, "id": "rival-a", "name": "Rival A", "lead_color": "#1d3f8f",
         "site": "https://rival-a.example", "positioning": "Lamps for less", "examples": [EXAMPLE]}


def test_rival_round_trips():
    r = Rival.model_validate({**RIVAL, "examples": [EXAMPLE, {**EXAMPLE, "link": None, "file": "spring-ad.png"}]})
    assert r.lead_color == "#1D3F8F" and r.examples[1].file == "spring-ad.png"
    assert Rival.model_validate(yaml.safe_load(_dump(r.model_dump(exclude_none=True)))) == r


@pytest.mark.parametrize("bad", [
    {"link": "file:///etc/passwd"},             # the spec's acceptance example
    {"link": "javascript:alert(1)"},
    {"link": "https://"},                       # no host
    {"link": "https://rival a.example/x"},      # whitespace
    {"link": None, "file": "../core.yaml"},
    {"link": None, "file": "sub/ad.png"},
    {"link": None, "file": ".hidden.png"},
    {"link": None, "file": "ad.exe"},
    {"link": None, "file": "ad"},
    {"file": "ad.png"},                          # file and link
    {"link": None},                              # neither
    {"source": "ftp://rival-a.example/x"},
    {"seen": "2026-02-30"},
    {"seen": "1 Dec 2026"},
    {"kind": "billboard"},
])
def test_rival_example_rejects(bad):
    with pytest.raises(ValidationError):
        RivalExample.model_validate({**EXAMPLE, **bad})


def test_rival_rejects_two_examples_with_one_file():
    ex = {**EXAMPLE, "link": None, "file": "a.png"}
    with pytest.raises(ValidationError, match="same file"):
        Rival.model_validate({**RIVAL, "examples": [ex, ex]})
    with pytest.raises(ValidationError):
        Rival.model_validate({**RIVAL, "site": "file:///x"})


LOGO = {"schema_version": 1, "min_size_px": 24, "clear_space": 0.25, "versions": [
    {"id": "full", "kind": "full-color", "file": "logo.svg", "colors": ["lead", "glow"], "background": "paper"},
    {"id": "mono", "kind": "one-color", "file": "logo-mono.svg", "colors": ["ink"]},
    {"id": "reversed", "kind": "reversed", "file": "logo-reversed.png", "colors": ["paper"], "background": "lead"}]}


def test_logo_round_trips():
    lg = Logo.model_validate(LOGO)
    assert {v.kind for v in lg.versions} == set(REQUIRED_LOGO_KINDS) == {"full-color", "one-color", "reversed"}
    assert Logo.model_validate(yaml.safe_load(_dump(lg.model_dump(exclude_none=True)))) == lg
    assert Logo.model_validate({"schema_version": 1}).versions == []  # sizes and versions are added by a person


@pytest.mark.parametrize("bad", [
    {"min_size_px": 0}, {"clear_space": 0}, {"clear_space": 3},
    {"versions": [{"id": "full", "kind": "full-color", "file": "logo.jpg"}]},
    {"versions": [{"id": "full", "kind": "wordmark", "file": "logo.svg"}]},
    {"versions": [{"id": "full", "kind": "full-color", "file": "a.svg"}, {"id": "full", "kind": "reversed", "file": "b.svg"}]},
    {"versions": [{"id": "a", "kind": "full-color", "file": "a.svg"}, {"id": "b", "kind": "reversed", "file": "a.svg"}]},
    {"versions": [{"id": "a", "kind": "full-color", "file": "../a.svg"}]},
])
def test_logo_rejects(bad):
    with pytest.raises(ValidationError):
        Logo.model_validate({**LOGO, **bad})


# --- builder data (FR-BB-01, FR-BB-06, ADR-010) ----------------------------------------------------------

def test_step_order_is_the_specs():
    assert STEP_ORDER == ("strategy", "rivals", "name", "voice", "colors", "type", "art", "logo", "patterns", "book")
    assert DIALOGUE_STEPS == ("strategy", "name", "voice", "colors", "type", "logo")
    assert set(contracts.STEP_PATHS) == set(STEP_ORDER)


DIALOGUE = {"schema_version": 1, "step": "colors", "rules": ["open-color-space"], "after": "Call suggest_palettes.",
            "questions": [{"id": "feel", "ask": "Which words fit?", "why": "Colour carries mood.", "kind": "many",
                           "multi": 3, "options": {"warm": "Warm", "calm": "Calm"}},
                          {"id": "keep_lead", "ask": "Keep a lead colour?", "why": "Equity.", "kind": "color",
                           "fills": "colors.lead"}]}


def test_builder_dialogue_round_trips():
    d = BuilderDialogue.model_validate(DIALOGUE)
    assert BuilderDialogue.model_validate(yaml.safe_load(_dump(d.model_dump(exclude_none=True)))) == d


@pytest.mark.parametrize("bad", [
    {"step": "art"},                                                     # art keeps art/dialogue.yaml
    {"step": "book"},
    {"rules": []},
    {"questions": []},
    {"questions": [{"id": "q", "ask": "a", "why": "w", "kind": "text", "options": {"a": "A"}}]},
    {"questions": [{"id": "q", "ask": "a", "why": "w", "kind": "one"}]},
    {"questions": [{"id": "q", "ask": "a", "why": "w", "kind": "one", "multi": 2, "options": {"a": "A"}}]},
    {"questions": [{"id": "q", "ask": "a", "why": "w", "kind": "text"}, {"id": "q", "ask": "b", "why": "w", "kind": "text"}]},
    {"questions": [{"id": "q", "ask": "a", "why": "w", "kind": "essay"}]},
])
def test_builder_dialogue_rejects(bad):
    with pytest.raises(ValidationError):
        BuilderDialogue.model_validate({**DIALOGUE, **bad})


FONT = {"family": "Examplesans", "category": "sans", "voice": ["plain"], "scripts": ["latin"], "license": "OFL-1.1",
        "license_source": "https://fonts.example/examplesans/OFL.txt", "checked": "2026-12-19", "checked_by": "dev"}


def test_font_catalog_shape():
    """Shape only: Examplesans is invented. Real entries are added by lane C after reading each licence (ADR-010)."""
    cat = FontCatalog.model_validate({"schema_version": 1, "fonts": [FONT]})
    assert cat.fonts[0].license == "OFL-1.1"
    for bad in ({"license": "GPL-3.0"}, {"license": "OFL"}, {"license_source": "file:///OFL.txt"}, {"checked": "soon"},
                {"voice": []}, {"scripts": []}, {"category": "grotesque"}):
        with pytest.raises(ValidationError):
            FontCatalog.model_validate({"schema_version": 1, "fonts": [{**FONT, **bad}]})
    with pytest.raises(ValidationError, match="twice"):
        FontCatalog.model_validate({"schema_version": 1, "fonts": [FONT, {**FONT, "family": "EXAMPLESANS"}]})


def test_shipped_font_catalog_loads():
    FontCatalog.model_validate(yaml.safe_load((PROJECT / "builder" / "fonts.yaml").read_text(encoding="utf-8")))


def test_voice_guide_splits_back_exactly():
    guide = {"tone": ["plain", "warm"], "use": ["fix"], "avoid": ["guilt"], "examples": ["One.", "Two.", "Three."]}
    assert contracts.VoiceGuide.model_validate(guide).examples == ["One.", "Two.", "Three."]
    for bad in ({"examples": ["One.", "Two."]}, {"examples": ["x"] * 11}, {"tone": []}, {"use": ["a | b"]}):
        with pytest.raises(ValidationError):
            contracts.VoiceGuide.model_validate({**guide, **bad})


# --- seams: the signatures lanes implement and call (ADR-008, ADR-009, ADR-011) ----------------------------

SEAMS = {
    steps.load_dialogue: ["home", "step"],
    steps.builder_steps: ["core", "template", "proposals", "decisions", "rivals", "logo", "patterns"],
    strategy.check_strategy: ["draft"],
    strategy.strategy_changes: ["core", "draft"],
    names.check_names: ["names", "rivals", "brand_ids"],
    voice.check_voice: ["guide"],
    voice.voice_changes: ["core", "guide"],
    voice.voice_guide: ["core"],
    palettes.suggest_palettes: ["core", "answers", "config", "count"],
    palettes.palette_changes: ["core", "palette"],
    fonts.load_fonts: ["home"],
    fonts.suggest_type: ["core", "answers", "catalog"],
    fonts.type_changes: ["core", "pair"],
    logo.logo_brief: ["core", "rivals"],
    logo.check_logo: ["core", "logo", "folder"],
    rivals.rival_warnings: ["core", "rivals"],
    starter.starter_patterns: ["core"],
    book.book_html: ["core", "lineage", "pending", "patterns", "logo", "logo_folder", "rules"],
    Store.propose_changes: ["self", "brand", "changes", "reason", "evidence", "proposed_by"],
    Store.rivals: ["self", "brand"],
    Store.add_rival: ["self", "brand", "rival"],
    Store.add_rival_example: ["self", "brand", "rival", "example", "source"],
    Store.logo: ["self", "brand"],
    Store.add_logo_version: ["self", "brand", "version", "source"],
    Store.set_logo_size: ["self", "brand", "min_size_px", "clear_space"],
    Store.start_patterns: ["self", "brand", "patterns"],
    # unchanged entry points a change set also goes through (ADR-008)
    Store.propose: ["self", "brand", "path", "new_value", "reason", "evidence", "proposed_by"],
    Store.approve: ["self", "brand", "proposal_id", "decided_by"],
    Store.reject: ["self", "brand", "proposal_id", "decided_by", "reason"],
    Store.preview: ["self", "brand", "proposal_id"],
    Store.rollback: ["self", "brand", "version", "decided_by", "reason"],
}


@pytest.mark.parametrize("fn", list(SEAMS), ids=lambda f: f.__qualname__)
def test_builder_seam_signatures(fn):
    assert list(inspect.signature(fn).parameters) == SEAMS[fn]


# Every builder module and the lane that owns it (ADR-011). A new module fails here until it is assigned.
MODULE_LANES = {
    "__init__.py": "integrator", "contracts.py": "integrator",
    "steps.py": "B", "strategy.py": "B", "names.py": "B", "voice.py": "B",
    "palettes.py": "C", "fonts.py": "C",
    "logo.py": "D", "rivals.py": "D", "starter.py": "D", "book.py": "D",
}


def test_every_builder_module_has_a_lane():
    found = {p.relative_to(PROJECT / "brandos" / "builder").as_posix() for p in (PROJECT / "brandos" / "builder").rglob("*.py")
             if "__pycache__" not in p.parts}
    assert found == set(MODULE_LANES)


# --- negative space: person-only operations and a write-free builder (BR-BB-01, BR-BB-06) ------------------

DECIDING = {"approve", "reject", "rollback", "decide"}
PERSON_ONLY = {"add_rival", "add_rival_example", "add_logo_version", "set_logo_size", "start_patterns"}
# Store methods that change a brand or company file. No builder module names one.
MUTATORS = DECIDING | PERSON_ONLY | {"propose", "propose_changes", "new", "new_patterns", "new_company", "migrate"}
MAY_NAME_PERSON_ONLY = {"brandos/store.py", "brandos/cli.py"}


def _py(path: Path) -> ast.AST:
    return ast.parse(path.read_text(encoding="utf-8"), str(path))


def _modules() -> dict[str, ast.AST]:
    return {p.relative_to(PROJECT).as_posix(): _py(p) for p in sorted((PROJECT / "brandos").rglob("*.py"))
            if "__pycache__" not in p.parts}


def _names(node: ast.AST, wanted: set[str]) -> list[tuple[int, str]]:
    """x.name (called or not), getattr(x, "name") and from-imports of the name."""
    out = []
    for n in ast.walk(node):
        if isinstance(n, ast.Attribute) and n.attr in wanted:
            out.append((n.lineno, n.attr))
        elif (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "getattr" and len(n.args) > 1
              and isinstance(n.args[1], ast.Constant) and n.args[1].value in wanted):
            out.append((n.lineno, f"getattr {n.args[1].value}"))
        elif isinstance(n, ast.ImportFrom):
            out += [(n.lineno, f"import {a.name}") for a in n.names if a.name in wanted]
    return out


def _imports(rel: str, tree: ast.AST) -> set[str]:
    """brandos/ files this module imports, absolute or relative."""
    pkg = list(Path(rel).with_suffix("").parts[:-1])
    out = set()
    for n in ast.walk(tree):
        targets = []
        if isinstance(n, ast.Import):
            targets = [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            base = ".".join([*(pkg[: len(pkg) - (n.level - 1)] if n.level else []), *([n.module] if n.module else [])])
            targets = [base, *(f"{base}.{a.name}" for a in n.names)]
        for t in targets:
            for cand in (PROJECT / Path(*t.split("."))).with_suffix(".py"), PROJECT / Path(*t.split(".")) / "__init__.py":
                if t.startswith("brandos") and cand.is_file():
                    out.add(cand.relative_to(PROJECT).as_posix())
    return out


def _tools(modules) -> list[tuple[str, ast.FunctionDef]]:
    return [(rel, n) for rel, tree in modules.items() if rel == "brandos/server.py" or rel.startswith("brandos/adapters/")
            for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and any(
                isinstance(d, ast.Call) and getattr(d.func, "id", None) == "tool" for d in n.decorator_list)]


def test_no_mcp_tool_reaches_a_deciding_or_person_only_operation():
    """BR-BB-01: no MCP tool body reaches approve, reject, rollback, decide or a person-only writer, directly or
    through any module it imports (over-approximate call graph, as in test_waist.py). New tools are covered as
    they land; propose_changes is allowed (it only writes a proposal)."""
    modules = _modules()
    reach: dict[str, set[str]] = {}
    for rel in modules:
        seen, todo = set(), [rel]
        while todo:
            r = todo.pop()
            if r not in seen:
                seen.add(r)
                todo += _imports(r, modules[r]) if r in modules else []
        reach[rel] = seen
    defs: dict[str, list[tuple[str, ast.AST]]] = {}
    for rel, tree in modules.items():
        for n in ast.walk(tree):
            if isinstance(n, ast.FunctionDef) and n.name not in DECIDING | PERSON_ONLY:
                defs.setdefault(n.name, []).append((rel, n))
    tools = _tools(modules)
    assert len(tools) >= 24
    assert not [t.name for _, t in tools if set(t.name.split("_")) & DECIDING or t.name in PERSON_ONLY]
    reached = {}
    for start, fn in tools:
        seen, todo, hits = set(), [(start, fn)], []
        while todo:
            where, node = todo.pop()
            hits += [f"{where}:{line} {what}" for line, what in _names(node, DECIDING | PERSON_ONLY)]
            for n in ast.walk(node):
                if isinstance(n, ast.Call):
                    name = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", None)
                    for rel, target in defs.get(name, []):
                        if rel in reach[start] and rel != "brandos/store.py" and (rel, name) not in seen:
                            seen.add((rel, name))
                            todo.append((rel, target))
        if hits:
            reached[f"{start}:{fn.name}"] = hits
    assert reached == {}


def test_only_the_terminal_names_person_only_operations():
    """Generated complement of the allow-table: outside store.py (defines) and cli.py (asks a person), nothing names
    add_rival, add_rival_example, add_logo_version, set_logo_size or start_patterns (ADR-009)."""
    offenders = [f"{rel}:{line} {what}" for rel, tree in _modules().items() if rel not in MAY_NAME_PERSON_ONLY
                 for line, what in _names(tree, PERSON_ONLY)]
    assert offenders == []


def _single_writer():
    spec = importlib.util.spec_from_file_location("single_writer_gate", PROJECT / "company" / "checks" / "single_writer.py")
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    return gate


def _builder_modules() -> dict[str, ast.AST]:
    return {rel: tree for rel, tree in _modules().items() if rel.startswith("brandos/builder/")}


def test_no_builder_module_writes_files():
    """BR-BB-06, ADR-011: the single-writer gate's own detector finds no write idiom anywhere in brandos/builder/."""
    gate = _single_writer()
    offenders = {rel: uses for rel, tree in _builder_modules().items() if (uses := gate.uses(tree, rel))}
    assert offenders == {}
    assert not any(rel.startswith("brandos/builder/") for rel in gate.ALLOW)


def test_no_builder_module_names_a_store_mutator_or_a_connector():
    """BR-BB-01, ADR-011: builder functions are pure; they never propose, approve, write a record, or reach a
    connector (adapters, the server, the CLI, the studio)."""
    offenders = [f"{rel}:{line} {what}" for rel, tree in _builder_modules().items() for line, what in _names(tree, MUTATORS)]
    assert offenders == []
    banned = ("brandos/adapters/", "brandos/server.py", "brandos/cli.py", "brandos/studio/", "brandos/service.py")
    imports = {rel: sorted(i for i in _imports(rel, tree) if i.startswith(banned)) for rel, tree in _builder_modules().items()}
    assert {rel: found for rel, found in imports.items() if found} == {}
    for rel, tree in _builder_modules().items():
        for n in ast.walk(tree):
            if isinstance(n, ast.Import | ast.ImportFrom):
                mods = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""]
                assert not [m for m in mods if m.split(".")[0] == "mcp"], rel


def test_models_do_no_io():
    """ADR-002: models.py holds shapes only. The new types must not bring file access with them."""
    tree = _py(PROJECT / "brandos" / "models.py")
    assert _single_writer().uses(tree, "brandos/models.py") == []
    assert not [n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "open"]
    assert models.MAX_ASSET_BYTES == 20 * 1024 * 1024
