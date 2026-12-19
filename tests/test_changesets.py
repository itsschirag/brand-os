"""Change sets in the kernel: ADR-008 rules 0 to 11, each on a main brand (sample) and a sub-brand (kids).

FR-BB-09, BR-BB-05 (lane A). Every brand here lives in a temp folder; the program data (rules, art, the sample
template) is read from the repo and never written.
"""
import shutil
from pathlib import Path

import pytest
import yaml

import brandos.store as st
from brandos.models import CHANGE_SET_PATH, ChangeSet, Color, Item, Proposal
from brandos.store import BrandError, Store

PROJECT = Path(__file__).resolve().parent.parent
EV = ["The founder's answers in the builder dialogue, 2026-12-19"]
BRANDS = pytest.mark.parametrize("brand", ["sample", "kids"])
NEW_PAIRS = [{"foreground": "ink", "background": "sky", "use": "text"},
             {"foreground": "ink", "background": "paper", "use": "text"}]
SKY = {"value": "#DCE9F2", "role": "support", "status": "flexible", "reason": "Air"}


@pytest.fixture(autouse=True)
def hermetic(monkeypatch, tmp_path):
    for name in ("BRANDOS_HOME", "BRANDOS_BRANDS", "BRANDOS_PROJECT", "BRANDOS_CLI", "BRANDOS_CONFIG"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)


@pytest.fixture
def store(tmp_path) -> Store:
    """The sample brand (a main brand, strategy and lead locked) and kids, a sub-brand of it holding nothing yet."""
    brands = tmp_path / "brands"
    (brands / "sample").mkdir(parents=True)
    shutil.copy(PROJECT / "brands" / "sample" / "core.yaml", brands / "sample" / "core.yaml")
    s = Store(root=PROJECT, brands=brands)
    s.new("kids", "Kids", extends="sample")
    return s


def propose(store: Store, brand: str, changes: list, reason: str = "Chosen in the builder", evidence=()) -> ChangeSet:
    return store.propose_changes(brand, changes, reason, list(evidence), "test-agent")


def approved(store: Store, brand: str, changes: list, **kw) -> ChangeSet:
    cs = propose(store, brand, changes, **kw)
    store.approve(brand, cs.id, "test-person")
    return cs


def files(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*")
            if p.is_file() and p.name != ".brandos.lock"}


def interrupted(step) -> None:
    """Run step with the core.yaml write failing once, as a crash between the decision and the core would."""
    real, armed = st._write, [True]

    def write(path, data, text=None):
        if armed[0] and Path(path).name == "core.yaml":
            armed[0] = False
            raise OSError("simulated crash")
        return real(path, data, text)

    st._write = write
    try:
        with pytest.raises(OSError):
            step()
    finally:
        st._write = real
    assert not armed[0]


def own_glow(store: Store, brand: str) -> None:
    """Give a sub-brand its own glow (an override), so it may remove it; a main brand already owns it."""
    if brand == "kids":
        approved(store, brand, [{"op": "set", "path": "colors.glow", "value": "#F2C14E"}])


# --- rule 0: applied in order to a plain dict, validated once -------------------------------------------------

@BRANDS
def test_rule0_a_palette_swap_passes_through_invalid_states_and_applies(store, brand):
    """The pairs name `sky` before it is added, and glow is removed while the old pairs still name it: no Core
    accepts either state, so validating after each change would refuse this set."""
    own_glow(store, brand)
    before = len(store.decisions(brand))
    cs = approved(store, brand, [{"op": "replace", "path": "pairs", "value": NEW_PAIRS},
                                 {"op": "remove", "path": "colors.glow"},
                                 {"op": "add", "path": "colors.sky", "item": SKY}])
    core, own = store.core(brand), store.own(brand)
    assert core.colors["sky"].value == "#DCE9F2" and [p.model_dump() for p in core.pairs] == NEW_PAIRS
    assert len(store.decisions(brand)) == before + 1 and store.decisions(brand)[-1].proposal == cs.id
    if brand == "sample":
        assert "glow" not in core.colors
    else:  # removing the child's override restores the parent's glow
        assert "glow" not in own.colors and core.colors["glow"] == store.core("sample").colors["glow"]


@BRANDS
def test_rule0_old_values_come_from_the_view_before_the_first_change(store, brand):
    cs = propose(store, brand, [{"op": "replace", "path": "pairs", "value": [NEW_PAIRS[1]]},
                                {"op": "set", "path": "colors.ink", "value": "#121212"}])
    assert cs.changes[0].old == store.core(brand).pairs
    assert cs.changes[1].old == "#1C1B19"


# --- rule 1: set ------------------------------------------------------------------------------------------

@BRANDS
def test_rule1_set_writes_the_own_record_like_the_single_path(store, brand):
    approved(store, brand, [{"op": "set", "path": "colors.glow", "value": "#f2c14e"}], reason="Brighter")
    own = store.own(brand)
    glow = own.colors["glow"]
    assert glow.value == "#F2C14E" and glow.status == "flexible" and glow.role == "support"
    # a sub-brand gets a copy with the set's reason; a main brand keeps its item's own reason
    assert glow.reason == ("Brighter" if brand == "kids" else "Suggests lamplight")
    if brand == "kids":
        assert set(own.colors) == {"glow"} and store.core("sample").colors["glow"].value == "#E8A33D"


@BRANDS
def test_rule1_set_on_a_missing_key_is_refused(store, brand):
    with pytest.raises(BrandError, match="use op add"):
        propose(store, brand, [{"op": "set", "path": "colors.nope", "value": "#123456"}])


@BRANDS
def test_rule1_set_adds_a_missing_art_key_as_flexible(store, brand):
    medium = store.art()[0].mediums[0].id
    approved(store, brand, [{"op": "set", "path": "art.medium", "value": medium},
                            {"op": "set", "path": "art.system", "value": "One lamp line drawing per page"}],
             reason="From suggest_art")
    art = store.own(brand).art
    assert art["medium"] == Item(value=medium, status="flexible", reason="From suggest_art")
    assert art["system"].status == "flexible"


@BRANDS
@pytest.mark.parametrize("change", [{"op": "set", "path": "art.medium", "value": "not-a-medium"},
                                    {"op": "set", "path": "art.style", "value": "not-a-style"}])
def test_rule1_art_values_outside_the_catalogue_are_refused(store, brand, change):
    with pytest.raises(BrandError, match="art/forms.yaml"):
        propose(store, brand, [change])


@BRANDS
def test_rule1_set_name_changes_only_the_own_name(store, brand):
    approved(store, brand, [{"op": "set", "path": "name", "value": "Lumen"}])
    assert store.own(brand).name == "Lumen"
    if brand == "kids":
        assert store.own("sample").name == "Moorlamp"


@BRANDS
def test_rule1_a_set_to_the_current_value_is_refused(store, brand):
    with pytest.raises(BrandError, match="already"):
        propose(store, brand, [{"op": "set", "path": "colors.glow", "value": "#e8a33d"}])


# --- rule 2: add ------------------------------------------------------------------------------------------

@BRANDS
def test_rule2_add_lands_in_the_own_record(store, brand):
    approved(store, brand, [{"op": "add", "path": "colors.sky", "item": SKY},
                            {"op": "add", "path": "voice.motto", "item": {"value": "Fix it, keep it", "status": "flexible",
                                                                          "reason": "Short"}}])
    own = store.own(brand)
    assert own.colors["sky"] == Color(**SKY) and own.voice["motto"].value == "Fix it, keep it"
    if brand == "kids":
        assert "sky" not in store.own("sample").colors


@BRANDS
@pytest.mark.parametrize("path", ["colors.glow", "voice.tone"])
def test_rule2_add_of_an_existing_key_is_refused(store, brand, path):
    """For a sub-brand the key exists only in the parent: it is still in the resolved view, so add is refused."""
    item = SKY if path.startswith("colors.") else {"value": "x", "status": "flexible", "reason": "y"}
    with pytest.raises(BrandError, match="already has it"):
        propose(store, brand, [{"op": "add", "path": path, "item": item}])


@BRANDS
@pytest.mark.parametrize("path", ["art.medium", "art.style"])
def test_rule2_added_art_must_be_a_catalogue_id(store, brand, path):
    with pytest.raises(BrandError, match="art/forms.yaml"):
        propose(store, brand, [{"op": "add", "path": path, "item": {"value": "made-up", "status": "flexible", "reason": "x"}}])


# --- rule 3: remove ---------------------------------------------------------------------------------------

def test_rule3_a_sub_brand_cannot_remove_its_parents_key(store):
    with pytest.raises(BrandError, match="OQ-P0-08"):
        propose(store, "kids", [{"op": "remove", "path": "voice.avoid"}])


@BRANDS
def test_rule3_remove_deletes_the_own_key_and_records_the_item(store, brand):
    if brand == "kids":
        approved(store, brand, [{"op": "set", "path": "voice.avoid", "value": "Scary words"}])
    removed = store.core(brand).voice["avoid"]
    cs = approved(store, brand, [{"op": "remove", "path": "voice.avoid"}])
    assert cs.changes[0].old == removed and type(cs.changes[0].old) is Item
    assert "avoid" not in store.own(brand).voice
    if brand == "kids":  # inheritance restored
        assert store.core(brand).voice["avoid"] == store.core("sample").voice["avoid"]


@BRANDS
def test_rule3_remove_of_an_unknown_key_is_refused(store, brand):
    with pytest.raises(BrandError, match="no such key"):
        propose(store, brand, [{"op": "remove", "path": "voice.nope"}])


@BRANDS
def test_rule3_a_removed_color_is_recorded_as_a_color(store, brand):
    own_glow(store, brand)
    cs = propose(store, brand, [{"op": "remove", "path": "colors.glow"},
                                {"op": "replace", "path": "pairs", "value": [NEW_PAIRS[1]]}])
    assert type(cs.changes[0].old) is Color and cs.changes[0].old.role == "support"


# --- rule 4: replace ----------------------------------------------------------------------------------------

@BRANDS
def test_rule4_replace_sets_the_own_lists(store, brand):
    competitors = [{"name": "Northlight", "lead_color": "#1D3F8F"}]
    cs = approved(store, brand, [{"op": "replace", "path": "pairs", "value": [NEW_PAIRS[1]]},
                                 {"op": "replace", "path": "competitors", "value": competitors}])
    own = store.own(brand)
    assert [p.model_dump() for p in own.pairs] == [NEW_PAIRS[1]]
    assert [c.model_dump() for c in own.competitors] == competitors
    assert [c.name for c in cs.changes[1].old] == ["Rival A", "Rival B", "Rival C"]  # kids: the inherited list
    if brand == "kids":  # the parent's lists are untouched
        assert len(store.own("sample").pairs) == 5 and len(store.own("sample").competitors) == 3


# --- rule 5: locked items need evidence on the change itself -----------------------------------------------

@BRANDS
def test_rule5_a_locked_set_needs_its_own_evidence_even_when_the_set_has_some(store, brand):
    with pytest.raises(BrandError, match="evidence of its own"):
        propose(store, brand, [{"op": "set", "path": "colors.lead", "value": "#2A6F4E"}], evidence=EV)
    cs = propose(store, brand, [{"op": "set", "path": "colors.lead", "value": "#2A6F4E", "evidence": EV}])
    assert cs.changes[0].evidence == EV


@BRANDS
def test_rule5_blank_evidence_does_not_count(store, brand):
    with pytest.raises(BrandError, match="evidence"):
        propose(store, brand, [{"op": "set", "path": "strategy.promise", "value": "Parts for ten years",
                                "evidence": ["   "]}])


@BRANDS
def test_rule5_a_locked_remove_needs_its_own_evidence(store, brand):
    approved(store, brand, [{"op": "add", "path": "voice.motto",
                             "item": {"value": "Fix it", "status": "locked", "reason": "Core line"}}])
    with pytest.raises(BrandError, match="evidence of its own"):
        propose(store, brand, [{"op": "remove", "path": "voice.motto"}], evidence=EV)
    approved(store, brand, [{"op": "remove", "path": "voice.motto", "evidence": EV}])
    assert "motto" not in store.core(brand).voice


# --- rule 6: schema and Core failures save nothing; check_core findings are saved ---------------------------

BAD_SETS = {
    "unknown pair colour": [{"op": "replace", "path": "pairs", "value": [{"foreground": "nope", "background": "paper",
                                                                          "use": "text"}]}],
    "two leads": [{"op": "add", "path": "colors.second", "item": {**SKY, "role": "lead"}}],
    "unknown path": [{"op": "set", "path": "bogus.key", "value": "x"}],
    "unknown op": [{"op": "rename", "path": "colors.glow"}],
    "path twice": [{"op": "set", "path": "colors.ink", "value": "#111111"},
                   {"op": "set", "path": "colors.ink", "value": "#121212"}],
    "removed colour still paired": [{"op": "remove", "path": "colors.glow"}],
    "no changes": [],
}


@BRANDS
@pytest.mark.parametrize("bad", BAD_SETS.values(), ids=BAD_SETS.keys())
def test_rule6_a_schema_or_core_failure_saves_nothing(store, brand, bad):
    """On kids, removing glow is refused before validation: only the parent holds it (rule 3)."""
    folder = store.folder(brand)
    before = files(folder)
    with pytest.raises(BrandError):
        propose(store, brand, bad)
    assert files(folder) == before


@BRANDS
def test_rule6_check_core_errors_are_saved_and_block_approval(store, brand):
    """White text on the paper fails the contrast floor: a check_core error, not a schema one (OQ-BB-06)."""
    cs = propose(store, brand, [{"op": "add", "path": "colors.pale", "item": {**SKY, "value": "#FFFFFF"}},
                                {"op": "replace", "path": "pairs",
                                 "value": [{"foreground": "pale", "background": "paper", "use": "text"}]}])
    assert any(f.severity == "error" for f in cs.findings)
    assert store.proposals(brand)[-1] == cs
    before = files(store.folder(brand))
    with pytest.raises(BrandError, match="must-pass"):
        store.approve(brand, cs.id, "test-person")
    assert files(store.folder(brand)) == before


# --- rule 7: version ---------------------------------------------------------------------------------------

@BRANDS
@pytest.mark.parametrize("changes, major", [
    ([{"op": "set", "path": "colors.glow", "value": "#F2C14E"}], False),
    ([{"op": "add", "path": "voice.motto", "item": {"value": "Fix it", "status": "flexible", "reason": "x"}}], False),
    ([{"op": "set", "path": "colors.lead", "value": "#2A6F4E", "evidence": EV}], True),
    ([{"op": "add", "path": "voice.motto", "item": {"value": "Fix it", "status": "locked", "reason": "x"}}], True),
    ([{"op": "set", "path": "name", "value": "Lumen"}], True),
    ([{"op": "set", "path": "colors.glow", "value": "#F2C14E"}, {"op": "set", "path": "name", "value": "Lumen"}], True),
], ids=["flexible set", "flexible add", "locked set", "locked add", "name", "flexible and name"])
def test_rule7_version_is_major_on_locked_or_name_and_minor_otherwise(store, brand, changes, major):
    a, b = map(int, store.own(brand).version.split("."))
    approved(store, brand, changes)
    assert store.own(brand).version == (f"{a + 1}.0" if major else f"{a}.{b + 1}")
    assert store.decisions(brand)[-1].version == store.own(brand).version


# --- rule 8: staleness, both ways ---------------------------------------------------------------------------

GLOW = [{"op": "set", "path": "colors.glow", "value": "#F2C14E"}]


# Each of these moves the value away and back (A -> B -> A), so the value matches again and only the decisions
# can tell that the proposal is stale.

@BRANDS
def test_rule8_a_single_path_is_stale_after_sets_on_its_path(store, brand):
    single = store.propose(brand, "colors.glow", "#E9A43E", "Warmer", [], "test-agent")
    approved(store, brand, GLOW)
    approved(store, brand, [{"op": "set", "path": "colors.glow", "value": "#E8A33D"}])
    with pytest.raises(BrandError, match="changed since"):
        store.approve(brand, single.id, "test-person")


@BRANDS
def test_rule8_a_set_is_stale_after_single_paths_on_one_of_its_paths(store, brand):
    cs = propose(store, brand, [*GLOW, {"op": "set", "path": "colors.ink", "value": "#121212"}])
    for value in ("#101010", "#1C1B19"):
        store.approve(brand, store.propose(brand, "colors.ink", value, "Darker", [], "test-agent").id, "test-person")
    with pytest.raises(BrandError, match="colors.ink changed since"):
        store.approve(brand, cs.id, "test-person")


@BRANDS
def test_rule8_a_set_is_stale_after_other_sets_on_its_paths(store, brand):
    cs = propose(store, brand, [{"op": "set", "path": "colors.glow", "value": "#EBA640"}])
    approved(store, brand, GLOW)
    approved(store, brand, [{"op": "set", "path": "colors.glow", "value": "#E8A33D"}])
    with pytest.raises(BrandError, match="colors.glow changed since"):
        store.approve(brand, cs.id, "test-person")


@BRANDS
def test_rule8_a_set_is_stale_after_a_rollback(store, brand):
    approved(store, brand, [{"op": "set", "path": "colors.ink", "value": "#121212"}])
    cs = propose(store, brand, GLOW)
    store.rollback(brand, store.history(brand)[0], "test-person", "back")
    with pytest.raises(BrandError, match="changed since"):
        store.approve(brand, cs.id, "test-person")


@BRANDS
def test_rule8_a_rejected_set_makes_nothing_stale(store, brand):
    other, cs = propose(store, brand, [{"op": "set", "path": "colors.glow", "value": "#EBA640"}]), propose(store, brand, GLOW)
    store.reject(brand, other.id, "test-person", "no")
    store.approve(brand, cs.id, "test-person")
    assert store.core(brand).colors["glow"].value == "#F2C14E"


@BRANDS
def test_rule8_a_set_is_stale_when_an_old_value_drifted_without_a_decision_of_its_own(store, brand):
    """A main brand's core.yaml edited by hand; a sub-brand's parent changed by the parent's own approval."""
    cs = propose(store, brand, GLOW)
    if brand == "sample":
        path = store.folder("sample") / "core.yaml"
        path.write_text(path.read_text(encoding="utf-8").replace("#E8A33D", "#E8A33E"), encoding="utf-8")
    else:
        store.approve("sample", store.propose("sample", "colors.glow", "#E9A43E", "Warmer", [], "a").id, "p")
    with pytest.raises(BrandError, match="colors.glow changed since"):
        store.approve(brand, cs.id, "test-person")


@BRANDS
def test_rule8_an_add_whose_key_appeared_since_is_stale(store, brand):
    cs = propose(store, brand, [{"op": "add", "path": "colors.sky", "item": SKY}])
    approved(store, brand, [{"op": "add", "path": "colors.sky", "item": {**SKY, "value": "#CCDDEE"}}])
    with pytest.raises(BrandError, match="changed since"):
        store.approve(brand, cs.id, "test-person")


# --- rule 9: approve, and resume after a crash --------------------------------------------------------------

@BRANDS
def test_rule9_approve_writes_history_one_decision_core_and_status(store, brand):
    folder = store.folder(brand)
    old_own = store.own(brand)
    old_version = old_own.version
    cs = approved(store, brand, [*GLOW, {"op": "set", "path": "voice.tone", "value": "Short and kind"}])
    history = folder / "history" / f"core-{old_version}.yaml"
    assert st._record(yaml.safe_load(history.read_text(encoding="utf-8")), "history") == old_own
    d = store.decisions(brand)[-1]
    assert (d.proposal, d.path, d.outcome, d.old_value) == (cs.id, CHANGE_SET_PATH, "approved", old_version)
    assert d.new_value == cs.new_value and d.changes == cs.changes and [c.old for c in d.changes] == ["#E8A33D", "Plain, warm and practical"]
    assert d.core_sha256 == st._sha((folder / "core.yaml").read_text(encoding="utf-8"))
    assert store.proposals(brand, "approved")[-1].id == cs.id
    raw = yaml.safe_load((folder / "proposals" / f"{cs.id}.yaml").read_text(encoding="utf-8"))
    assert raw["kind"] == "change_set" and raw["status"] == "approved" and None not in raw.values()


@BRANDS
def test_rule9_resume_after_a_crash_completes_and_matches_the_decision(store, brand):
    folder = store.folder(brand)
    cs = propose(store, brand, [*GLOW, {"op": "add", "path": "colors.sky", "item": SKY}])
    before = (folder / "core.yaml").read_text(encoding="utf-8")
    interrupted(lambda: store.approve(brand, cs.id, "test-person"))
    assert (folder / "core.yaml").read_text(encoding="utf-8") == before and store.decisions(brand)[-1].proposal == cs.id
    core = store.approve(brand, cs.id, "test-person")
    d = store.decisions(brand)[-1]
    assert len([x for x in store.decisions(brand) if x.proposal == cs.id]) == 1
    assert st._sha((folder / "core.yaml").read_text(encoding="utf-8")) == d.core_sha256
    assert core.version == d.version and core.colors["sky"].value == "#DCE9F2"
    assert store.proposals(brand, "approved")[-1].id == cs.id and store.edited_by_hand(brand) is None
    with pytest.raises(BrandError, match="already approved"):
        store.approve(brand, cs.id, "test-person")


@BRANDS
def test_rule9_resume_refuses_when_core_yaml_was_edited_in_between(store, brand):
    folder = store.folder(brand)
    cs = propose(store, brand, GLOW)
    interrupted(lambda: store.approve(brand, cs.id, "test-person"))
    path = folder / "core.yaml"
    edited = path.read_text(encoding="utf-8").replace(f"name: {store.own(brand).name}", "name: Edited")
    path.write_text(edited, encoding="utf-8")
    with pytest.raises(BrandError, match="changed outside an approval"):
        store.approve(brand, cs.id, "test-person")
    assert path.read_text(encoding="utf-8") == edited and store.proposals(brand)[-1].status == "open"


# --- rule 10: reject, and rollback across a set -------------------------------------------------------------

@BRANDS
def test_rule10_reject_records_one_decision_with_the_changes(store, brand):
    version = store.own(brand).version
    cs = propose(store, brand, [*GLOW, {"op": "add", "path": "colors.sky", "item": SKY}])
    store.reject(brand, cs.id, "test-person", "not now")
    decisions = store.decisions(brand)
    assert [d.proposal for d in decisions].count(cs.id) == 1
    d = decisions[-1]
    assert (d.outcome, d.path, d.version, d.reason, d.changes) == ("rejected", CHANGE_SET_PATH, version, "not now", cs.changes)
    assert store.own(brand).version == version and store.proposals(brand, "rejected")[-1].id == cs.id


@BRANDS
def test_rule10_rollback_across_a_set_restores_every_changed_key(store, brand):
    own_glow(store, brand)
    old_own, old_view = store.own(brand), store.core(brand)
    approved(store, brand, [{"op": "replace", "path": "pairs", "value": NEW_PAIRS},
                            {"op": "remove", "path": "colors.glow"},
                            {"op": "add", "path": "colors.sky", "item": SKY},
                            {"op": "set", "path": "voice.tone", "value": "Short"},
                            {"op": "set", "path": "name", "value": "Lumen"}])
    store.rollback(brand, old_own.version, "test-person", "back to the old palette")
    restored = store.core(brand)
    assert restored.model_dump(exclude={"version"}) == old_view.model_dump(exclude={"version"})


# --- rule 11: retired colours ---------------------------------------------------------------------------------

def test_rule11_retired_colors_reads_set_and_removed_colours_on_a_main_brand(store):
    approved(store, "sample", [{"op": "set", "path": "colors.glow", "value": "#F2C14E"},
                               {"op": "remove", "path": "colors.alert"},
                               {"op": "replace", "path": "pairs", "value": [NEW_PAIRS[1]]}])
    assert store.retired_colors("sample") == {"#E8A33D": "glow", "#B3261E": "alert"}


def test_rule11_retired_colors_reads_set_and_removed_colours_on_a_sub_brand(store):
    approved(store, "kids", [{"op": "set", "path": "colors.glow", "value": "#F2C14E"},
                             {"op": "set", "path": "colors.alert", "value": "#A0221B"}])
    approved(store, "kids", [{"op": "remove", "path": "colors.alert"}])
    # alert's override is retired; the parent's alert is live again, so it is not
    assert store.retired_colors("kids") == {"#E8A33D": "glow", "#A0221B": "alert"}


# --- after a set: hand-edit warning, record shapes, shared ids -----------------------------------------------

@BRANDS
def test_edited_by_hand_is_silent_after_a_set_approval(store, brand):
    approved(store, brand, [*GLOW, {"op": "add", "path": "colors.sky", "item": SKY}])
    assert store.edited_by_hand(brand) is None


@BRANDS
def test_sets_and_single_paths_share_one_id_sequence_and_read_back_as_their_own_type(store, brand):
    single = store.propose(brand, "colors.ink", "#121212", "Darker", [], "test-agent")
    cs = propose(store, brand, GLOW)
    assert int(cs.id[1:]) == int(single.id[1:]) + 1
    found = store.proposals(brand)
    assert [type(p) for p in found] == [Proposal, ChangeSet] and found[1] == cs
    assert store.preview(brand, cs.id)[0] == cs


@BRANDS
def test_preview_of_a_set_shows_the_changed_view_and_its_version(store, brand):
    a, b = map(int, store.own(brand).version.split("."))
    cs = propose(store, brand, [{"op": "set", "path": "colors.lead", "value": "#2A6F4E", "evidence": EV}])
    p, view, status, findings = store.preview(brand, cs.id)
    assert view.colors["lead"].value == "#2A6F4E" and view.version == f"{a + 1}.0" and status == "locked"
    assert store.core(brand).colors["lead"].value == "#1F5C4A" and store.own(brand).version == f"{a}.{b}"  # nothing written


# --- audit fixes: resume by hash, one interrupted approval at a time, preview, status first (F2, F3, F5) -------

INTERRUPTED = "finishing an approval that was interrupted"


def _crashed(store: Store, brand: str, kind: str):
    """An open proposal of the given kind whose approval stopped after its decision, before core.yaml."""
    p = (propose(store, brand, GLOW) if kind == "set"
         else store.propose(brand, "colors.glow", "#F2C14E", "Brighter", [], "test-agent"))
    interrupted(lambda: store.approve(brand, p.id, "test-person"))
    return p


KINDS = pytest.mark.parametrize("kind", ["set", "single"])


@BRANDS
@KINDS
def test_f2_no_other_approval_while_one_is_interrupted(store, brand, kind):
    """The auditor's interleaving: S crashes, P is approved, S resumes. P is refused, naming S, and S then
    finishes to exactly the core its decision recorded."""
    s = _crashed(store, brand, kind)
    other = store.propose(brand, "voice.tone", "Calm", "Calmer", [], "test-agent")
    folder = store.folder(brand)
    before = files(folder)
    with pytest.raises(BrandError, match=f"approve {brand} {s.id} again"):
        store.approve(brand, other.id, "test-person")
    with pytest.raises(BrandError, match=f"approve {brand} {s.id} again"):
        store.preview(brand, other.id)
    assert files(folder) == before
    store.approve(brand, s.id, "test-person")
    assert st._sha((folder / "core.yaml").read_text(encoding="utf-8")) == store.decisions(brand)[-1].core_sha256
    assert store.core(brand).colors["glow"].value == "#F2C14E" and store.edited_by_hand(brand) is None
    store.approve(brand, other.id, "test-person")  # free again once the first is finished
    assert store.core(brand).voice["tone"].value == "Calm"


@BRANDS
@KINDS
def test_f2_resume_is_decided_by_hash_not_by_version(store, brand, kind):
    """A hand edit that bumps core.yaml to the decision's version must not pass for a finished approval: the
    change is applied again and the result hashes to the decision."""
    p = _crashed(store, brand, kind)
    done = store.decisions(brand)[-1]
    path = store.folder(brand) / "core.yaml"
    old_version = store.own(brand).version
    text = path.read_text(encoding="utf-8")
    bumped = text.replace(f'version: "{old_version}"', f'version: "{done.version}"').replace(
        f"version: '{old_version}'", f"version: '{done.version}'")
    assert bumped != text
    path.write_text(bumped, encoding="utf-8")
    store.approve(brand, p.id, "test-person")
    assert store.core(brand).colors["glow"].value == "#F2C14E"
    assert st._sha(path.read_text(encoding="utf-8")) == done.core_sha256


@BRANDS
@KINDS
def test_f2_resume_with_core_already_written_only_marks_the_status(store, brand, kind, monkeypatch):
    p = propose(store, brand, GLOW) if kind == "set" else store.propose(brand, "colors.glow", "#F2C14E", "B", [], "a")
    real = st._write

    def crash_on_status(path, data, text=None):
        if Path(path).parent.name == "proposals":
            raise OSError("simulated crash")
        return real(path, data, text)

    monkeypatch.setattr(st, "_write", crash_on_status)
    with pytest.raises(OSError):
        store.approve(brand, p.id, "test-person")
    monkeypatch.setattr(st, "_write", real)
    core_text = (store.folder(brand) / "core.yaml").read_text(encoding="utf-8")
    store.approve(brand, p.id, "test-person")
    assert (store.folder(brand) / "core.yaml").read_text(encoding="utf-8") == core_text
    assert store.proposals(brand, "approved")[-1].id == p.id


@BRANDS
@KINDS
def test_f3_preview_and_approve_finish_an_interrupted_approval(store, brand, kind):
    p = _crashed(store, brand, kind)
    done = store.decisions(brand)[-1]
    shown, view, _, findings = store.preview(brand, p.id)
    assert shown.id == p.id and view.version == done.version and view.colors["glow"].value == "#F2C14E"
    assert INTERRUPTED in findings[0].message and findings[0].severity == "warning"
    core = store.approve(brand, p.id, "test-person")
    assert core.version == done.version and [d.proposal for d in store.decisions(brand)].count(p.id) == 1


@BRANDS
@KINDS
def test_f3_an_interrupted_approval_cannot_be_rejected(store, brand, kind):
    p = _crashed(store, brand, kind)
    with pytest.raises(BrandError, match="approve .* again"):
        store.reject(brand, p.id, "test-person", "no")
    assert [d.outcome for d in store.decisions(brand) if d.proposal == p.id] == ["approved"]


@BRANDS
@KINDS
def test_f3_the_terminal_finishes_an_interrupted_approval(store, brand, kind, monkeypatch, capsys):
    """`brandos approve` through the CLI, the typed id fed on stdin: it shows the finish and completes it."""
    import io

    from brandos import cli

    class Terminal(io.StringIO):
        def isatty(self):
            return True

    p = _crashed(store, brand, kind)
    monkeypatch.setenv("BRANDOS_BRANDS", str(store.brands_dir))
    monkeypatch.setenv("BRANDOS_HOME", str(PROJECT))
    monkeypatch.setattr("sys.stdin", Terminal(p.id + "\n"))
    assert cli.main(["approve", brand, p.id]) == 0
    out = capsys.readouterr().out
    assert INTERRUPTED in out and "Approved." in out
    assert store.proposals(brand, "approved")[-1].id == p.id
    assert st._sha((store.folder(brand) / "core.yaml").read_text(encoding="utf-8")) == store.decisions(brand)[-1].core_sha256


@BRANDS
@KINDS
def test_f5_approving_an_approved_proposal_again_writes_nothing(store, brand, kind):
    """main's bug: approving an approved single path again after a later change rewrote core.yaml back."""
    p = propose(store, brand, GLOW) if kind == "set" else store.propose(brand, "colors.glow", "#F2C14E", "B", [], "a")
    store.approve(brand, p.id, "test-person")
    store.approve(brand, store.propose(brand, "voice.tone", "Calm", "Calmer", [], "a").id, "test-person")
    before = files(store.folder(brand))
    with pytest.raises(BrandError, match="already approved"):
        store.approve(brand, p.id, "test-person")
    assert files(store.folder(brand)) == before


# --- F8: a change may not break the brand's patterns -------------------------------------------------------

SPARK = {"value": "#FFD23F", "role": "support", "status": "flexible", "reason": "Play"}


def _patterns_naming(color: str) -> dict:
    return {"schema_version": 1, "version": "0.1", "patterns": [
        {"id": "social-post", "name": "Social post", "engine": "advertising", "tasks": ["post"], "channels": ["instagram"],
         "status": "flexible", "reason": "Starter", "colors": ["lead", color], "fonts": ["body"]}]}


@BRANDS
def test_f8_a_set_that_would_break_patterns_saves_nothing(store, brand):
    approved(store, brand, [{"op": "add", "path": "colors.spark", "item": SPARK}])
    store.start_patterns(brand, _patterns_naming("spark"))
    before = files(store.folder(brand))
    with pytest.raises(BrandError, match="social-post.*spark"):
        propose(store, brand, [{"op": "remove", "path": "colors.spark"}])
    assert files(store.folder(brand)) == before


@BRANDS
def test_f8_approval_is_refused_as_stale_when_patterns_now_name_a_removed_key(store, brand):
    approved(store, brand, [{"op": "add", "path": "colors.spark", "item": SPARK}])
    cs = propose(store, brand, [{"op": "remove", "path": "colors.spark"}])
    store.start_patterns(brand, _patterns_naming("spark"))
    before = files(store.folder(brand))
    with pytest.raises(BrandError, match=f"{cs.id} is stale.*social-post.*spark"):
        store.approve(brand, cs.id, "test-person")
    assert files(store.folder(brand)) == before and len(store.patterns(brand).patterns) == 1


@BRANDS
def test_f8_changes_that_keep_patterns_valid_still_pass(store, brand):
    store.start_patterns(brand, _patterns_naming("glow"))
    store.approve(brand, store.propose(brand, "colors.glow", "#F2C14E", "B", [], "a").id, "test-person")
    approved(store, brand, [{"op": "set", "path": "colors.ink", "value": "#121212"}])
    assert store.patterns(brand).patterns[0].colors == ["lead", "glow"]


# --- CR-9: a set may replace the item's reason ----------------------------------------------------------------

@BRANDS
def test_cr9_a_set_with_a_reason_stores_it_and_keeps_status_and_role(store, brand):
    approved(store, brand, [{"op": "set", "path": "colors.glow", "value": "#F2C14E", "reason": "Placed for warmth"}])
    glow = store.own(brand).colors["glow"]
    assert (glow.reason, glow.status, glow.role) == ("Placed for warmth", "flexible", "support")


def test_cr9_a_set_without_a_reason_keeps_the_old_one(store):
    approved(store, "sample", [{"op": "set", "path": "colors.glow", "value": "#F2C14E"}])
    assert store.own("sample").colors["glow"].reason == "Suggests lamplight"


@BRANDS
def test_cr9_a_reason_alone_may_change_on_a_kept_value(store, brand):
    approved(store, brand, [{"op": "set", "path": "colors.glow", "value": "#E8A33D", "reason": "Still lamplight"}])
    assert store.own(brand).colors["glow"].reason == "Still lamplight"
    with pytest.raises(BrandError, match="already"):  # the same value and reason is still a no-op
        propose(store, brand, [{"op": "set", "path": "colors.glow", "value": "#E8A33D", "reason": "Still lamplight"}])


@BRANDS
def test_cr9_a_reason_on_name_is_refused(store, brand):
    before = files(store.folder(brand))
    with pytest.raises(BrandError, match="no reason"):
        propose(store, brand, [{"op": "set", "path": "name", "value": "Lumen", "reason": "Shorter"}])
    assert files(store.folder(brand)) == before


@BRANDS
def test_cr9_change_set_files_without_a_reason_have_no_reason_key(store, brand):
    cs = propose(store, brand, GLOW)
    raw = yaml.safe_load((store.folder(brand) / "proposals" / f"{cs.id}.yaml").read_text(encoding="utf-8"))
    assert "reason" not in raw["changes"][0]
    assert list(raw["changes"][0]) == ["op", "path", "value", "old", "evidence"]
