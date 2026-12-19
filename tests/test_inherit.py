"""Sub-brands (FR-P0-08, FR-P0-09, FR-P0-10 store side; ADR-004). Lane C.

The riskiest invariant first: every store write on a sub-brand leaves its core.yaml holding only its own keys plus
extends, never the resolved view. Brands live in temp folders; no real brand is ever approved.
"""
from pathlib import Path

import pytest
import yaml

import brandos.store as st
from brandos.inherit import CHILDS, LISTS, PER_KEY, overlay, parent_chain
from brandos.models import MAX_EXTENDS_DEPTH, BrandRef, Core, SubBrand
from brandos.store import BrandError, Store

PROJECT = Path(__file__).resolve().parent.parent
SAMPLE = PROJECT / "brands" / "sample"
KIDS_GLOW = "#F2C14E"
KIDS_FILE = {"schema_version": 1, "id": "acme-kids", "name": "Acme Kids", "version": "0.1", "extends": "acme",
             "colors": {"glow": {"value": KIDS_GLOW, "role": "support", "status": "flexible", "reason": "Brighter for kids"}}}


@pytest.fixture(autouse=True)
def hermetic(monkeypatch, tmp_path):
    for name in ("BRANDOS_HOME", "BRANDOS_BRANDS", "BRANDOS_PROJECT", "BRANDOS_CLI", "BRANDOS_CONFIG"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)


def put(brands: Path, brand: str, data: dict, file: str = "core.yaml") -> Path:
    path = brands / brand / file
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path


def sample(**changes) -> dict:
    data = yaml.safe_load((SAMPLE / "core.yaml").read_text(encoding="utf-8"))
    data.update(changes)
    return data


def sub(brand: str, parent: str, **sections) -> dict:
    return {"schema_version": 1, "id": brand, "name": brand.title(), "version": "0.1", "extends": parent, **sections}


@pytest.fixture
def brands(tmp_path) -> Path:
    folder = tmp_path / "brands"
    put(folder, "acme", sample(id="acme", name="Acme"))
    put(folder, "acme-kids", KIDS_FILE)
    return folder


@pytest.fixture
def store(brands) -> Store:
    return Store(brands=brands)


def on_disk(brands: Path, brand: str = "acme-kids") -> dict:
    return yaml.safe_load((brands / brand / "core.yaml").read_text(encoding="utf-8"))


def assert_partial(data: dict, *own_sections: str) -> None:
    """The child's file: its identity, extends, and only the sections it set itself, with no parent key."""
    assert data["extends"] == "acme"
    assert set(data) == {"schema_version", "id", "name", "version", "extends", *own_sections}
    assert "lead" not in data.get("colors", {}) and "strategy" not in data and "pairs" not in data
    assert isinstance(SubBrand.model_validate(data), SubBrand)


# --- every write path on a sub-brand writes the child's own record only (FR-P0-08, FR-P0-09, ADR-004) -----------

def test_approve_on_a_sub_brand_writes_only_the_childs_keys(store, brands):
    """propose (store line 512) and approve (605): the change lands in the child file only; history keeps the
    child's own record, the decision's hash matches the file, and the parent is untouched."""
    parent_text = (brands / "acme" / "core.yaml").read_text(encoding="utf-8")
    before = (brands / "acme-kids" / "core.yaml").read_text(encoding="utf-8")
    p = store.propose("acme-kids", "voice.tone", "Playful and kind", "Kids", [], "test")
    assert (p.old_value, p.base_version) == ("Plain, warm and practical", "0.1")   # read from the resolved view
    assert (brands / "acme-kids" / "core.yaml").read_text(encoding="utf-8") == before

    view = store.approve("acme-kids", p.id, "tester")
    data = on_disk(brands)
    assert_partial(data, "colors", "voice")
    assert data["voice"] == {"tone": {"value": "Playful and kind", "status": "flexible", "reason": "Kids"}}
    assert data["version"] == "0.2" and view.version == "0.2" and view.colors["lead"].value == "#1F5C4A"
    assert (brands / "acme" / "core.yaml").read_text(encoding="utf-8") == parent_text
    assert store.core("acme").voice["tone"].value == "Plain, warm and practical"

    copy = yaml.safe_load((brands / "acme-kids" / "history" / "core-0.1.yaml").read_text(encoding="utf-8"))
    assert copy == KIDS_FILE                                                      # _snapshot of own(), not core()
    assert store.edited_by_hand("acme-kids") is None                              # core_sha256 is the child file's
    assert store.core("acme-kids").voice["tone"].value == "Playful and kind"


def test_overriding_an_inherited_locked_item_needs_evidence_and_stays_locked(store, brands):
    """FR-P0-09: a key locked in the parent is locked in the child; overriding it bumps the major version and the
    child's copy keeps the lock."""
    with pytest.raises(BrandError, match="locked"):
        store.propose("acme-kids", "colors.lead", "#225F4D", "Softer for kids", [], "test")
    p = store.propose("acme-kids", "colors.lead", "#225F4D", "Softer for kids", ["kids panel, March"], "test")
    view = store.approve("acme-kids", p.id, "tester")
    data = on_disk(brands)
    assert set(data) == {"schema_version", "id", "name", "version", "extends", "colors"} and data["extends"] == "acme"
    assert set(data["colors"]) == {"glow", "lead"} and data["colors"]["lead"]["status"] == "locked"
    assert data["version"] == "1.0" and data["colors"]["lead"]["reason"] == "Softer for kids"
    assert view.colors["lead"].value == "#225F4D" and store.core("acme").colors["lead"].value == "#1F5C4A"


def test_child_override_of_a_locked_parent_item_reads_locked(brands):
    """OQ-P0-07: a child that writes the locked key as flexible still reads it as locked."""
    data = dict(KIDS_FILE)
    data["colors"] = {**KIDS_FILE["colors"], "lead": {"value": "#225F4D", "role": "lead", "status": "flexible", "reason": "x"}}
    put(brands, "acme-kids", data)
    store = Store(brands=brands)
    assert store.core("acme-kids").colors["lead"].status == "locked"
    with pytest.raises(BrandError, match="locked"):
        store.propose("acme-kids", "colors.lead", "#1F5C4A", "back", [], "test")


def test_preview_on_a_sub_brand_shows_the_resolved_change_and_writes_nothing(store, brands):
    """preview (559): the resolved view, at the child's next version, checked as a whole brand."""
    p = store.propose("acme-kids", "colors.glow", "#F5C451", "Warmer", [], "test")
    before = (brands / "acme-kids" / "core.yaml").read_text(encoding="utf-8")
    shown, changed, status, findings = store.preview("acme-kids", p.id)
    assert isinstance(changed, Core) and changed.extends == "acme" and changed.version == "0.2"
    assert changed.colors["glow"].value == "#F5C451" and changed.colors["lead"].value == "#1F5C4A"
    assert status == "flexible" and shown.id == p.id and isinstance(findings, list)
    assert (brands / "acme-kids" / "core.yaml").read_text(encoding="utf-8") == before


def test_reject_on_a_sub_brand_records_the_childs_version_and_writes_no_core(store, brands):
    """reject (622, version only)."""
    before = (brands / "acme-kids" / "core.yaml").read_text(encoding="utf-8")
    p = store.propose("acme-kids", "voice.tone", "Playful", "Kids", [], "test")
    store.reject("acme-kids", p.id, "tester")
    assert store.decisions("acme-kids")[-1].version == "0.1" and store.decisions("acme") == []
    assert (brands / "acme-kids" / "core.yaml").read_text(encoding="utf-8") == before


def test_interrupted_approval_on_a_sub_brand_resumes_with_the_childs_keys(store, brands, monkeypatch):
    """approve's resume branch (595): the decision was written but core.yaml was not; running it again writes the
    child's own record at the decided version, never the resolved view."""
    p = store.propose("acme-kids", "voice.tone", "Playful and kind", "Kids", [], "test")
    real = st._write

    def crash_on_core(path, *args, **kwargs):
        if Path(path).name == "core.yaml":
            raise OSError("disk full")
        return real(path, *args, **kwargs)
    monkeypatch.setattr(st, "_write", crash_on_core)
    with pytest.raises(OSError):
        store.approve("acme-kids", p.id, "tester")
    monkeypatch.setattr(st, "_write", real)
    assert on_disk(brands) == KIDS_FILE and store.decisions("acme-kids")[-1].version == "0.2"

    view = store.approve("acme-kids", p.id, "tester")
    data = on_disk(brands)
    assert_partial(data, "colors", "voice")
    assert data["version"] == "0.2" and view.version == "0.2" and view.colors["lead"].value == "#1F5C4A"
    assert store.proposals("acme-kids", "approved")[0].id == p.id


def test_rollback_on_a_sub_brand_restores_the_childs_own_record(store, brands):
    """rollback_preview (637) accepts a SubBrand history copy and rollback writes it back, partial."""
    p = store.propose("acme-kids", "voice.tone", "Playful", "Kids", [], "test")
    store.approve("acme-kids", p.id, "tester")
    current, target, findings = store.rollback_preview("acme-kids", "0.1")
    assert isinstance(target, Core) and target.extends == "acme" and target.version == "1.0"
    assert current.version == "0.2" and "tone" in target.voice and target.voice["tone"].value != "Playful"
    view = store.rollback("acme-kids", "0.1", "tester", "too loud")
    data = on_disk(brands)
    assert_partial(data, "colors")
    assert data["version"] == "1.0" and view.version == "1.0"
    copy = yaml.safe_load((brands / "acme-kids" / "history" / "core-0.2.yaml").read_text(encoding="utf-8"))
    assert_partial(copy, "colors", "voice")                                      # history holds the child's own record
    assert store.edited_by_hand("acme-kids") is None


def test_a_hand_edit_to_a_parent_warns_on_the_child(store, brands):
    """Audit MEDIUM: a parent edited outside an approval changes the child's resolved view, so the child warns and
    names the parent; the child's own hand edit is named first."""
    assert store.edited_by_hand("acme-kids") is None
    p = store.propose("acme", "voice.avoid", "Blame", "Clearer", [], "test")
    store.approve("acme", p.id, "tester")
    assert store.edited_by_hand("acme-kids") is None
    path = brands / "acme" / "core.yaml"
    path.write_text(path.read_text(encoding="utf-8").replace("Blame", "Shame"), encoding="utf-8")
    warning = store.edited_by_hand("acme-kids")
    assert warning.startswith("acme's core.yaml was changed outside an approval since version 1.1")
    assert warning.endswith("acme-kids inherits from it")
    assert store.edited_by_hand("acme").startswith("core.yaml was changed outside an approval since version 1.1")
    p = store.propose("acme-kids", "voice.tone", "Playful", "Kids", [], "test")
    store.approve("acme-kids", p.id, "tester")
    kids = brands / "acme-kids" / "core.yaml"
    kids.write_text(kids.read_text(encoding="utf-8").replace("Playful", "Silly"), encoding="utf-8")
    assert store.edited_by_hand("acme-kids").startswith("core.yaml was changed outside an approval since version 0.2")


def saved_version(brands: Path, brand: str, version: str, data: dict) -> None:
    """A history copy, as an older approval would have left it (temp folder only)."""
    put(brands, brand, {**data, "version": version}, f"history/core-{version}.yaml")


@pytest.mark.parametrize("parent,match", [("m3", "more than 3"), ("loop", "cycle: acme-kids -> loop -> acme-kids")])
def test_rollback_checks_the_restored_parent_chain_before_anything_is_written(store, brands, parent, match):
    """Audit LOW: a history copy whose extends differs from today's is checked for depth and cycles first, so a
    rollback cannot write a brand that cannot be read."""
    store.new("m1", "M1", extends="acme")
    store.new("m2", "M2", extends="m1")
    store.new("m3", "M3", extends="m2")                                     # m3 has 3 ancestors, none of them acme-kids
    store.new("loop", "Loop", extends="acme-kids")                          # loop -> acme-kids today
    saved_version(brands, "acme-kids", "0.0", {**KIDS_FILE, "extends": parent})
    before = {f: f.read_bytes() for f in (brands / "acme-kids").rglob("*") if f.is_file()}
    with pytest.raises(BrandError, match=match):
        store.rollback_preview("acme-kids", "0.0")
    with pytest.raises(BrandError, match=match):
        store.rollback("acme-kids", "0.0", "tester", "back")
    after = {f: f.read_bytes() for f in (brands / "acme-kids").rglob("*") if f.is_file() and f.name != ".brandos.lock"}
    assert after == before and store.decisions("acme-kids") == []


def test_parent_changes_flow_down_to_the_child(store, brands):
    """FR-P0-08: the resolved view is computed at read time, so an approval on the parent reaches the child."""
    p = store.propose("acme", "voice.avoid", "Blame", "Clearer", [], "test")
    store.approve("acme", p.id, "tester")
    assert store.core("acme-kids").voice["avoid"].value == "Blame"
    assert on_disk(brands) == KIDS_FILE
    assert store.lineage("acme-kids") == [BrandRef(id="acme-kids", version="0.1"), BrandRef(id="acme", version="1.1")]


def test_a_main_brand_file_is_written_as_before(store, brands):
    """BR-P0-03: a main brand's approval still writes the whole Core and never an extends key."""
    p = store.propose("acme", "voice.tone", "Plain and warm", "Shorter", [], "test")
    store.approve("acme", p.id, "tester")
    data = on_disk(brands, "acme")
    assert "extends" not in data and set(data) == set(Core.model_fields) - {"extends"}
    text = (brands / "acme" / "core.yaml").read_text(encoding="utf-8")
    assert text == st._dump(store.core("acme").model_dump())


# --- reads that use the whole chain -----------------------------------------------------------------------

def test_retired_colors_read_the_whole_chain(store, brands):
    """retired_colors (479): a color the parent retired is retired for the child too, and the child's own."""
    old_ink = store.core("acme").colors["ink"].value
    p = store.propose("acme", "colors.ink", "#222120", "Softer", [], "test")
    store.approve("acme", p.id, "tester")
    p = store.propose("acme-kids", "colors.glow", "#F5C451", "Warmer", [], "test")
    store.approve("acme-kids", p.id, "tester")
    kids = store.retired_colors("acme-kids")
    assert kids == {old_ink: "ink", KIDS_GLOW: "glow"}
    assert store.retired_colors("acme") == {old_ink: "ink"}


def patterns(*ids: str, colors=("lead", "paper"), version="1.0") -> dict:
    return {"schema_version": 1, "version": version, "patterns": [
        {"id": i, "name": i, "engine": "advertising", "tasks": ["post"], "channels": ["instagram"], "status": "flexible",
         "reason": "r", "colors": list(colors), "fonts": ["body"],
         "approved": [{"ref": "references/a.svg", "note": "n"}]} for i in ids]}


def test_patterns_are_the_parents_plus_the_childs(store, brands):
    """patterns (452): the parent's apply to the child, the child adds its own, which may use its own colors."""
    put(brands, "acme", patterns("parent-post"), "patterns.yaml")
    assert [p.id for p in store.patterns("acme-kids").patterns] == ["parent-post"]
    put(brands, "acme-kids", patterns("kids-post", colors=("glow", "lead"), version="0.3"), "patterns.yaml")
    found = store.patterns("acme-kids")
    assert [p.id for p in found.patterns] == ["kids-post", "parent-post"] and found.version == "0.3"
    assert [p.id for p in store.patterns("acme").patterns] == ["parent-post"]
    assert store.pattern_owner("acme-kids", "parent-post") == "acme"
    assert store.pattern_owner("acme-kids", "kids-post") == "acme-kids"


def test_a_child_pattern_cannot_replace_a_parents(store, brands):
    put(brands, "acme", patterns("post"), "patterns.yaml")
    put(brands, "acme-kids", patterns("post"), "patterns.yaml")
    with pytest.raises(BrandError, match="post.*acme"):
        store.patterns("acme-kids")


def test_a_child_pattern_naming_an_unknown_color_is_refused(store, brands):
    put(brands, "acme-kids", patterns("kids-post", colors=("sparkle",)), "patterns.yaml")
    with pytest.raises(BrandError, match="sparkle"):
        store.patterns("acme-kids")


# --- resolution: overlay and the parent chain (FR-P0-08) -------------------------------------------------------

# How every Core field inherits. A new Core field fails test_every_core_field_has_an_inheritance_rule until someone
# adds it here and to brandos/inherit.py.
HOW = {"schema_version": "child", "id": "child", "name": "child", "version": "child", "extends": "parent id",
       "strategy": "per key", "voice": "per key", "colors": "per key", "type": "per key", "art": "per key",
       "pairs": "list", "competitors": "list"}


def test_every_core_field_has_an_inheritance_rule():
    """Negative space: the table covers Core exactly, SubBrand has the same fields, and inherit.py treats each
    field the way the table says."""
    assert set(HOW) == set(Core.model_fields) == set(SubBrand.model_fields)
    assert {f for f, how in HOW.items() if how == "child"} == set(CHILDS)
    assert {f for f, how in HOW.items() if how == "per key"} == set(PER_KEY)
    assert {f for f, how in HOW.items() if how == "list"} == set(LISTS)


def parent_core(**changes) -> Core:
    return Core.model_validate(sample(id="acme", name="Acme", **changes))


@pytest.mark.parametrize("section", [f for f, how in HOW.items() if how == "per key"])
def test_overlay_is_per_key(section):
    """The child's item replaces the parent's whole, other parent keys are inherited, a new key is added."""
    parent = parent_core(art={"medium": {"value": "photo", "status": "flexible", "reason": "r"}})
    key = next(iter(getattr(parent, section)))
    item = getattr(parent, section)[key].model_dump() | {"value": "#2A6B57" if section == "colors" else "Child value",
                                                          "reason": "child reason"}
    extra = {"value": "#ABCDEF", "role": "support"} if section == "colors" else {"value": "New"}
    child = SubBrand.model_validate(sub("kids", "acme", **{section: {key: item, "extra": {**extra, "status": "experimental",
                                                                                                  "reason": "added"}}}))
    view = overlay(parent, child)
    got = getattr(view, section)
    assert got[key].value == item["value"] and got[key].reason == "child reason"
    assert got["extra"].status == "experimental"
    assert set(got) == set(getattr(parent, section)) | {"extra"}
    others = {k: v for k, v in got.items() if k not in (key, "extra")}
    assert others == {k: v for k, v in getattr(parent, section).items() if k != key}


@pytest.mark.parametrize("section", [f for f, how in HOW.items() if how == "list"])
def test_overlay_replaces_lists_when_set_and_inherits_them_when_absent(section):
    parent = parent_core()
    assert getattr(overlay(parent, SubBrand.model_validate(sub("kids", "acme"))), section) == getattr(parent, section)
    mine = ([{"foreground": "lead", "background": "paper", "use": "ui"}] if section == "pairs"
            else [{"name": "Rival K", "lead_color": "#00AA00"}])
    view = overlay(parent, SubBrand.model_validate(sub("kids", "acme", **{section: mine})))
    assert [x.model_dump() for x in getattr(view, section)] == mine
    if section == "competitors":
        assert overlay(parent, SubBrand.model_validate(sub("kids", "acme", competitors=[]))).competitors == []


def test_overlay_takes_identity_from_the_child_and_names_the_parent():
    view = overlay(parent_core(), SubBrand.model_validate(sub("kids", "acme")))
    assert (view.id, view.name, view.version, view.extends) == ("kids", "Kids", "0.1", "acme")
    assert "extends" not in view.model_dump()


@pytest.mark.parametrize("parent_status,child_status,resolved", [
    ("locked", "flexible", "locked"), ("locked", "experimental", "locked"), ("flexible", "locked", "locked"),
    ("flexible", "experimental", "flexible"), ("experimental", "flexible", "flexible"),
])
def test_overlay_keeps_the_strictest_status(parent_status, child_status, resolved):
    parent = parent_core(voice={"tone": {"value": "Warm", "status": parent_status, "reason": "r"}})
    child = SubBrand.model_validate(sub("kids", "acme", voice={"tone": {"value": "Fun", "status": child_status, "reason": "k"}}))
    assert overlay(parent, child).voice["tone"].status == resolved


@pytest.mark.parametrize("bad,match", [
    ({"colors": {"pop": {"value": "#FF00FF", "role": "lead", "status": "flexible", "reason": "r"}}}, "lead"),
    ({"pairs": [{"foreground": "sparkle", "background": "paper", "use": "text"}]}, "sparkle"),
])
def test_overlay_refuses_a_child_that_breaks_the_brand(bad, match):
    with pytest.raises(BrandError, match=f"kids.*acme.*{match}"):
        overlay(parent_core(), SubBrand.model_validate(sub("kids", "acme", **bad)))


def chain_of(links: dict[str, str | None]):
    def extends_of(brand):
        if brand not in links:
            raise BrandError(f"no brand '{brand}'")
        return links[brand]
    return extends_of


def test_parent_chain_is_child_first():
    assert parent_chain("a", chain_of({"a": None})) == ["a"]
    assert parent_chain("kids", chain_of({"kids": "acme", "acme": None})) == ["kids", "acme"]


def test_parent_chain_names_an_unknown_parent():
    with pytest.raises(BrandError, match="'kids' extends 'nobody'.*no brand 'nobody'"):
        parent_chain("kids", chain_of({"kids": "nobody"}))


def test_parent_chain_names_every_brand_in_a_cycle():
    with pytest.raises(BrandError, match="cycle: a -> b -> a"):
        parent_chain("a", chain_of({"a": "b", "b": "a"}))
    with pytest.raises(BrandError, match="cycle: b -> c -> d -> b"):
        parent_chain("a", chain_of({"a": "b", "b": "c", "c": "d", "d": "b"}))


def test_parent_chain_accepts_three_ancestors_and_refuses_four():
    assert MAX_EXTENDS_DEPTH == 3
    three = {"d": "c", "c": "b", "b": "a", "a": None}
    assert parent_chain("d", chain_of(three)) == ["d", "c", "b", "a"]
    with pytest.raises(BrandError, match="more than 3"):
        parent_chain("e", chain_of({"e": "d", **three}))


# --- the store resolves through the chain ---------------------------------------------------------------------

def test_store_reads_a_sub_brand_resolved_and_its_own_record(store, brands):
    """The spec's acceptance example: lead from the parent, glow from the child, the file still partial."""
    kids = store.core("acme-kids")
    assert kids.colors["lead"].value == "#1F5C4A" and kids.colors["glow"].value == KIDS_GLOW
    assert kids.extends == "acme" and kids.version == "0.1" and kids.strategy == store.core("acme").strategy
    own = store.own("acme-kids")
    assert isinstance(own, SubBrand) and set(own.colors) == {"glow"}
    assert isinstance(store.own("acme"), Core) and store.own("acme") == store.core("acme")
    assert on_disk(brands) == KIDS_FILE


def test_store_resolves_three_levels_and_names_each_in_lineage(store, brands):
    put(brands, "acme-kids-uk", sub("acme-kids-uk", "acme-kids", voice={
        "tone": {"value": "Cheeky", "status": "flexible", "reason": "UK"}}))
    put(brands, "acme-kids-uk-x", sub("acme-kids-uk-x", "acme-kids-uk"))
    view = store.core("acme-kids-uk-x")
    assert view.voice["tone"].value == "Cheeky" and view.colors["glow"].value == KIDS_GLOW
    assert view.colors["lead"].value == "#1F5C4A" and view.extends == "acme-kids-uk"
    assert [r.id for r in store.lineage("acme-kids-uk-x")] == ["acme-kids-uk-x", "acme-kids-uk", "acme-kids", "acme"]
    put(brands, "too-deep", sub("too-deep", "acme-kids-uk-x"))
    with pytest.raises(BrandError, match="more than 3"):
        store.core("too-deep")


def test_store_names_a_cycle_and_an_unknown_parent(store, brands):
    put(brands, "loop-a", sub("loop-a", "loop-b"))
    put(brands, "loop-b", sub("loop-b", "loop-a"))
    with pytest.raises(BrandError, match="loop-a -> loop-b -> loop-a"):
        store.core("loop-a")
    put(brands, "orphan", sub("orphan", "nobody"))
    with pytest.raises(BrandError, match="'orphan' extends 'nobody'"):
        store.core("orphan")


def test_store_refuses_a_sub_brand_file_with_the_wrong_id(store, brands):
    put(brands, "acme-kids", {**KIDS_FILE, "id": "other"})
    with pytest.raises(BrandError, match="other.*acme-kids"):
        store.own("acme-kids")


def test_new_sub_brand_holds_only_its_identity_and_parent(store, brands):
    """FR-P0-12 store side: Store.new(extends=) writes a partial file; the parent must exist and stay in depth."""
    path = store.new("acme-teen", "Acme Teen", extends="acme")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert data == {"schema_version": 1, "id": "acme-teen", "name": "Acme Teen", "version": "0.1", "extends": "acme"}
    assert store.core("acme-teen").colors == store.core("acme").colors
    with pytest.raises(BrandError, match="already exists"):
        store.new("acme-teen", "Again", extends="acme")
    with pytest.raises(BrandError, match="nobody"):
        store.new("lost", "Lost", extends="nobody")
    assert not (brands / "lost").exists()
    store.new("l2", "L2", extends="acme-kids")
    store.new("l3", "L3", extends="l2")
    with pytest.raises(BrandError, match="at most 3"):
        store.new("l4", "L4", extends="l3")
    assert not (brands / "l4").exists()
