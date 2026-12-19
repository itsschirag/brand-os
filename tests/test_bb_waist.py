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
from brandos.store import BrandError, Store, _core_text, _dump, _record

PROJECT = Path(__file__).resolve().parent.parent
BB = PROJECT / "tests" / "fixtures" / "bb"
FIXTURES = BB / "records"
CHANGES = TypeAdapter(list[Change])


@pytest.fixture(autouse=True)
def hermetic(monkeypatch, tmp_path):
    for name in ("BRANDOS_HOME", "BRANDOS_BRANDS", "BRANDOS_PROJECT", "BRANDOS_CLI", "BRANDOS_CONFIG"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)


# --- BR-BB-05: today's records load and dump byte for byte ----------------------------------------------

# records/ was written by main at 4c48ac5 (git archive, before Phase 0.5) running bb/scenario.py from bb/start/:
# single-path propose, approve, reject and rollback on the sample and a sub-brand, a non-colour item, an added art
# key, an interrupted approval finished by its resume, and a key the sub-brand already owns (CR-7 Amendment 1).
# A changed hash means someone regenerated the evidence; that is a CR, never a test fix.
FIXTURE_SHA256 = {
    "records/kids/core.yaml": "480fa95a7670160b6b1743790265e26bb9d062fad74f57dfa3d0a7468464ded4",
    "records/kids/decisions.yaml": "b9c05fbd4eeb71a1503c72242e332c0011f0c5d4f84cca1e08cdf10c8dbd10d0",
    "records/kids/history/core-0.1.yaml": "828c6090e37f9d446717bb98823671fe0f7c1b023dbbf360dc2d15ceb71a5e99",
    "records/kids/history/core-0.2.yaml": "5deb796a98324ffa412d53e5196ad541f8b1122ae342d9765ee38e16743003eb",
    "records/kids/history/core-0.3.yaml": "7f7f5ea90308ee575fc4faee332ef3227c76b27072982ab1563d630773d549b3",
    "records/kids/proposals/p0001.yaml": "4f92090da59396ca6d0d32d47f920b5bc4896024f903f4722a7204cdc2e78ea9",
    "records/kids/proposals/p0002.yaml": "1bf465b781cdaaed62079b29efb17a06198b23f9446a53646c6eb771053c2f31",
    "records/kids/proposals/p0003.yaml": "601c5615374166f6c07bb25cbde7de16406524b1a6706df906e8adc009eadaf0",
    "records/sample/core.yaml": "2f808709782c7dae76e517bc727419f5625b619a5e055bfb211187c77ccbc7a3",
    "records/sample/decisions.yaml": "1df671f0425d3cf5025163092bdf411a4f64d40f158799d5066e4d7bb69f7f97",
    "records/sample/history/core-1.0.yaml": "f9663c057f102c7e824ad0343f3d00211bfba0a219813d0ee87d2fa325a50184",
    "records/sample/history/core-1.1.yaml": "6d5d72ad50b5c430546709cae5b4ee3bcddb94f1da8b6036429742db99fcd277",
    "records/sample/history/core-2.0.yaml": "a93c5cbc9efc735b4571b935800e8e57d7fe46efbb0efe2b5511a66b8e26b150",
    "records/sample/history/core-2.1.yaml": "a075b359983f62137af050e3c17bf2e59cf9b85f4052c4812e0ee7aa3c996407",
    "records/sample/history/core-2.2.yaml": "38bed28ad9f1c21b3a9ef39ce63aa1c4e3144abdf177052a2bfc4df0493ba45a",
    "records/sample/proposals/p0001.yaml": "fd81ed041a6c55419f339313c2eca2c2f6ac797543fba5aeb19ba9cb68946d72",
    "records/sample/proposals/p0002.yaml": "296ea439e6afe2818541503823ca477228c6796ad168f15f1437f6c047a0092c",
    "records/sample/proposals/p0003.yaml": "2ddcf0c6b58851508fcf756c7ebc7f2614c930e4dc53479033ddd17695b3101d",
    "records/sample/proposals/p0004.yaml": "ae73e9a78a7b1680c1d226f82994dd5023e542274afb981e9dcddca4386ba0f1",
    "records/sample/proposals/p0005.yaml": "f7ee3f11e8fd3a54326533a1dd26df96d0977840cbcba089eb11011731d93257",
    "records/sample/proposals/p0006.yaml": "ddcfe476f8664dd83c777390a92086aae772a40bb829cb2fc9bd776d83b41ce4",
    "scenario.py": "ac9b9f4d866f0aa949347015c71c226427ba35f66d07acef711a23cfaba3923b",
    "start/kids/core.yaml": "97089ae30e496ea601b90d4bc0f7348f6a9f1b95b9dfa50f25de107279336776",
    "start/sample/core.yaml": "2d964fc8368720fd0365fa66963a74ce9796b56a71e8252b2ec803ec08643f2f",
}


def _text(rel: str) -> str:
    return (FIXTURES / rel).read_text(encoding="utf-8")


RECORDS = sorted(r.removeprefix("records/") for r in FIXTURE_SHA256 if r.startswith("records/"))


def test_fixtures_are_mains_records():
    found = {p.relative_to(BB).as_posix() for p in BB.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
    assert found == set(FIXTURE_SHA256)
    for rel, sha in FIXTURE_SHA256.items():
        assert hashlib.sha256((BB / rel).read_bytes()).hexdigest() == sha, rel


@pytest.mark.parametrize("rel", [r for r in RECORDS if "/proposals/" in r])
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


@pytest.mark.parametrize("rel", [r for r in RECORDS if "/history/" in r or r.endswith("core.yaml")])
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


def _scenario():
    spec = importlib.util.spec_from_file_location("bb_scenario", BB / "scenario.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_replaying_mains_scenario_writes_the_same_bytes(tmp_path):
    """BR-BB-05 for the kernel: the scenario that wrote records/ on main, replayed from the fixture copy of its
    starting brands through today's Store with the same pinned clock, writes every proposal, decision, history and
    core file byte for byte. Lane A refactors the single-path code (ADR-008 rule 1) under this test."""
    import brandos.store as st
    brands = tmp_path / "brands"
    _scenario().run(st, BB / "start", brands, PROJECT)
    written = {p.relative_to(brands).as_posix(): p.read_text(encoding="utf-8") for p in brands.rglob("*.yaml")}
    assert written == {rel: _text(rel) for rel in RECORDS}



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


def test_decision_path_plus_goes_with_changes_and_only_with_them():
    """CR-7 Amendment 1: path "+" if and only if changes is a non-empty list."""
    base = {"proposal": "p0004", "old_value": "1.0", "new_value": "1 change: set name", "reason": "r",
            "decided_by": "person", "date": "2026-12-19", "version": "2.0"}
    one = [{"op": "set", "path": "name", "value": "Lumen", "old": "Moorlamp"}]
    Decision.model_validate({**base, "path": CHANGE_SET_PATH, "changes": one})
    Decision.model_validate({**base, "path": "colors.glow"})
    for bad in ({"path": CHANGE_SET_PATH}, {"path": CHANGE_SET_PATH, "changes": []}, {"path": "colors.glow", "changes": one},
                {"path": "*", "changes": one}, {"path": "colors.glow", "changes": []}):
        with pytest.raises(ValidationError):
            Decision.model_validate({**base, **bad})


def test_removed_item_matches_its_section():
    CHANGES.validate_python([{"op": "remove", "path": "colors.glow", "old": COLOR},
                             {"op": "remove", "path": "voice.avoid", "old": ITEM}])
    for bad in ({"op": "remove", "path": "colors.glow", "old": ITEM}, {"op": "remove", "path": "voice.avoid", "old": COLOR}):
        with pytest.raises(ValidationError):
            CHANGES.validate_python([bad])


@pytest.mark.parametrize("bad", ["rollback", "p", "p12a", "P0004", "q0001", "p" + "1" * 12])
def test_change_set_id_is_a_proposal_id(bad):
    with pytest.raises(ValidationError):
        ChangeSet.model_validate(change_set(id=bad))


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
    # CR-7 Amendment 1: no backslash, user info, invisible characters, bad port, or this computer
    {"link": "https://rival-a.example\\spring"},
    {"link": "https://user:pw@rival-a.example/spring"},
    {"link": "https://rival-a.example@evil.example/"},
    {"link": "https://rival-a.exa\u200bmple/spring"},
    {"link": "https://rival-a.example/\u202espring"},
    {"link": "https://rival-a.example/\x7f"},
    {"link": "https://rival-a.example:0/"},
    {"link": "https://rival-a.example:65536/"},
    {"link": "https://rival-a.example:99999999/"},
    {"link": "http://localhost/"},
    {"link": "http://LocalHost./admin"},
    {"link": "http://127.0.0.1/"},
    {"link": "http://127.255.0.9:8080/"},
    {"link": "http://[::1]/"},
    {"link": "http://0.0.0.0/"},
    {"source": "http://localhost:5000/x"},
])
def test_rival_example_rejects(bad):
    with pytest.raises(ValidationError):
        RivalExample.model_validate({**EXAMPLE, **bad})


@pytest.mark.parametrize("good", ["https://rival-a.example:8443/spring?x=1#top", "http://203.0.113.7/ad",
                                  "https://[2001:db8::1]/ad", "https://rival-a.example/caf%C3%A9"])
def test_rival_links_that_stay_allowed(good):
    assert RivalExample.model_validate({**EXAMPLE, "link": good}).link == good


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


def test_program_data_is_read_by_the_store():
    """ADR-010, ADR-011: the store reads builder data like art(); builder modules never touch a file."""
    store = Store(root=PROJECT, brands=PROJECT / "brands")
    assert isinstance(store.fonts(), FontCatalog)
    with pytest.raises(BrandError, match="art"):
        store.builder_dialogue("art")
    for step in DIALOGUE_STEPS:  # each file is lane B's; until it lands the error names it
        if not (PROJECT / "builder" / f"{step}.yaml").is_file():
            with pytest.raises(BrandError, match=f"builder/{step}.yaml"):
                store.builder_dialogue(step)


def test_voice_guide_splits_back_exactly():
    guide = {"tone": ["plain", "warm"], "use": ["fix"], "avoid": ["guilt"], "examples": ["One.", "Two.", "Three."]}
    assert contracts.VoiceGuide.model_validate(guide).examples == ["One.", "Two.", "Three."]
    for bad in ({"examples": ["One.", "Two."]}, {"examples": ["x"] * 11}, {"tone": []}, {"use": ["a | b"]}):
        with pytest.raises(ValidationError):
            contracts.VoiceGuide.model_validate({**guide, **bad})


@pytest.mark.parametrize("bad", [
    {"examples": ["a" * 500] * 10},     # the auditor's input: joined 5027 characters, more than one item holds
    {"examples": ["a" * 301] * 3},
    {"tone": ["w"] * 21},
    {"use": ["w"] * 21},
    {"avoid": ["w" * 61]},
])
def test_voice_guide_always_fits_a_set_value(bad):
    """CR-7 Amendment 1: every valid guide stores as four SetValues; anything larger is refused up front."""
    guide = {"tone": ["plain"], "examples": ["One.", "Two.", "Three."]}
    with pytest.raises(ValidationError):
        contracts.VoiceGuide.model_validate({**guide, **bad})
    biggest = contracts.VoiceGuide.model_validate({"tone": ["t" * 60] * 20, "use": ["u" * 60] * 20, "avoid": ["v" * 60] * 20,
                                                   "examples": ["e" * 300] * 10})
    for key in contracts.VOICE_KEYS:
        CHANGES.validate_python([{"op": "set", "path": f"voice.{key}",
                                  "value": contracts.VOICE_SEPARATOR.join(getattr(biggest, key))}])


# --- seams: the signatures lanes implement and call (ADR-008, ADR-009, ADR-011) ----------------------------

SEAMS = {
    steps.builder_steps: ["core", "template", "proposals", "decisions", "rivals", "logo", "patterns"],
    strategy.check_strategy: ["draft"],
    strategy.strategy_changes: ["core", "draft"],
    names.check_names: ["names", "rivals", "brand_ids"],
    voice.check_voice: ["guide"],
    voice.voice_changes: ["core", "guide"],
    voice.voice_guide: ["core"],
    palettes.suggest_palettes: ["core", "answers", "config", "count"],
    palettes.palette_changes: ["core", "palette"],
    fonts.suggest_type: ["core", "answers", "catalog"],
    fonts.type_changes: ["core", "pair"],
    logo.logo_brief: ["core", "rivals"],
    logo.check_logo: ["core", "logo", "files"],
    rivals.rival_warnings: ["core", "rivals"],
    starter.starter_patterns: ["core"],
    book.book_html: ["core", "lineage", "pending", "patterns", "logo", "logo_files", "rules"],
    Store.builder_dialogue: ["self", "step"],
    Store.fonts: ["self"],
    Store.logo_files: ["self", "brand"],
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

DECIDING = {"approve", "reject", "rollback", "decide", "_approve"}  # _approve: CR-7 Amendment 1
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


# --- CR-7 Amendment 1: Store's private methods stay inside the store ------------------------------------

def _store_private_methods() -> set[str]:
    """Every `_`-prefixed method of class Store (not dunders), read from store.py, so a new one is covered."""
    tree = _py(PROJECT / "brandos" / "store.py")
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Store")
    return {n.name for n in cls.body if isinstance(n, ast.FunctionDef) and n.name.startswith("_") and not n.name.endswith("__")}


# Modules that must reach the store through its public methods only. cli.py (a person's terminal) is not here.
PRIVATE_FREE = ("brandos/builder/", "brandos/adapters/", "brandos/server.py", "brandos/service.py", "brandos/studio/")


# Computed getattr calls already reviewed, as (receiver, name) source text: neither receiver is a Store.
COMPUTED_GETATTR_REVIEWED = {
    ("limits.contrast", "pair.use"),   # studio/engine.py: a contrast floor from Config
    ("core", "section"),               # studio/engine.py: a section of a resolved Core
}


def _private_store_uses(tree: ast.AST, private: set[str]) -> list[str]:
    """x._approve (called or not, so f = Store._approve counts), getattr(x, "_approve"), and getattr with a name that
    is not a plain string (it could spell any of them). A module's own self._x and cls._x are its own business."""
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Attribute) and n.attr in private and not (isinstance(n.value, ast.Name) and n.value.id in ("self", "cls")):
            out.append(f"{n.lineno} .{n.attr}")
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("getattr", "setattr", "delattr") and len(n.args) > 1:
            name = n.args[1]
            receiver_is_self = isinstance(n.args[0], ast.Name) and n.args[0].id in ("self", "cls")
            if not (isinstance(name, ast.Constant) and isinstance(name.value, str)):
                if not receiver_is_self and (ast.unparse(n.args[0]), ast.unparse(name)) not in COMPUTED_GETATTR_REVIEWED:
                    out.append(f"{n.lineno} {n.func.id} with a computed name")
            elif name.value in private and not receiver_is_self:
                out.append(f"{n.lineno} {n.func.id} {name.value}")
    return out


def test_store_private_methods_are_known():
    assert {"_approve", "_plan", "_with_value", "_get", "_open", "_snapshot", "_append_decision"} <= _store_private_methods()


def test_no_module_outside_the_store_uses_its_private_methods():
    """CR-7 Amendment 1 (audit HIGH): a planted store._approve(...) in builder/rivals.py and in a new MCP tool
    approved a proposal while every test stayed green. No builder module, adapter, service.py or studio module may
    name a private Store method, by attribute, alias or getattr."""
    private = _store_private_methods()
    offenders = {rel: uses for rel, tree in _modules().items() if rel.startswith(PRIVATE_FREE)
                 and (uses := _private_store_uses(tree, private))}
    assert offenders == {}


PLANTED_PRIVATE = [
    "def f(store, b, p):\n    return store._approve(store.folder(b), b, p, 'x')",       # the auditor's plant
    "from brandos.store import Store\nsneak = Store._approve",                           # alias
    "def f(s):\n    return getattr(s, '_approve')",                                       # getattr
    "def f(s):\n    return getattr(s, '_' + 'approve')",                                  # computed name
    "def f(core, section):\n    return getattr(core.store, section)",                    # computed, unreviewed
    "def f(self):\n    return self.store._plan('a', 'p0001')",                              # through an attribute
    "def f(s):\n    return s._with_value",
]


@pytest.mark.parametrize("source", PLANTED_PRIVATE)
def test_planted_private_store_use_is_caught(source):
    assert _private_store_uses(ast.parse(source), _store_private_methods())


def test_a_modules_own_private_methods_are_not_flagged():
    assert _private_store_uses(ast.parse("class S:\n    def _dir(self):\n        return self._dir"), _store_private_methods()) == []


# --- CR-7 Amendment 1: brandos/builder/ imports only what cannot touch a file ----------------------------

# Allow-table. Standard-library modules here can neither open nor write a file; everything else is refused
# (io, os, pathlib, shutil, tempfile, zipfile, logging, sqlite3, subprocess, importlib, xml.etree, ...). pydantic
# is the schema library the contracts use. Changing this table is an ADR-011 change.
BUILDER_IMPORTS = {
    "__future__", "typing", "collections", "collections.abc", "dataclasses", "enum", "functools", "itertools",
    "operator", "math", "cmath", "statistics", "random", "re", "string", "textwrap", "unicodedata", "html",
    "html.parser", "json", "base64", "binascii", "hashlib", "zlib", "struct", "colorsys", "difflib", "datetime",
    "decimal", "fractions", "numbers", "heapq", "bisect", "copy", "ipaddress", "urllib.parse", "xml.parsers.expat",
    "pydantic", "brandos.models", "brandos.color", "brandos.checks", "brandos.errors",
}
BUILDER_BUILTINS_BANNED = {"open", "__import__", "exec", "eval", "compile", "breakpoint", "input"}


def _builder_import_offenders(tree: ast.AST, rel: str) -> list[str]:
    pkg = list(Path(rel).with_suffix("").parts[:-1])
    out = []
    for n in ast.walk(tree):
        names: list[str] = []
        if isinstance(n, ast.Import):
            names = [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            base = ".".join([*(pkg[: len(pkg) - (n.level - 1)] if n.level else []), *([n.module] if n.module else [])])
            names = [f"{base}.{a.name}" for a in n.names] if not n.module else [base]
        elif isinstance(n, ast.Name) and n.id in BUILDER_BUILTINS_BANNED:
            out.append(f"{n.lineno} builtin {n.id}")
        for name in names:
            if not (name in BUILDER_IMPORTS or name == "brandos.builder" or name.startswith("brandos.builder.")):
                out.append(f"{n.lineno} import {name}")
    return out


def test_builder_imports_only_the_allow_table():
    offenders = {rel: found for rel, tree in _builder_modules().items() if (found := _builder_import_offenders(tree, rel))}
    assert offenders == {}


PLANTED_IMPORTS = ["import io", "import os", "from os import path", "import pathlib", "from pathlib import Path",
                   "import shutil", "import tempfile", "import zipfile", "import logging", "import sqlite3",
                   "import subprocess", "import importlib", "import xml.etree.ElementTree", "import os.path as p",
                   "from .. import store", "from ..store import _read", "from .. import cli", "from ..adapters import mcp",
                   "import brandos.store", "import mcp", "x = open('f')", "m = __import__('os')", "exec('import os')"]


@pytest.mark.parametrize("source", PLANTED_IMPORTS)
def test_planted_builder_import_is_caught(source):
    assert _builder_import_offenders(ast.parse(source), "brandos/builder/rivals.py")


def test_models_do_no_io():
    """ADR-002: models.py holds shapes only. The new types must not bring file access with them."""
    tree = _py(PROJECT / "brandos" / "models.py")
    assert _single_writer().uses(tree, "brandos/models.py") == []
    assert not [n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "open"]
    assert models.MAX_ASSET_BYTES == 20 * 1024 * 1024
