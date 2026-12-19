"""Lane C: palette suggestions (FR-BB-05, BR-BB-02, BR-BB-04).

Every claim is measured with brandos.color and brandos.checks, never with the suggester's own numbers: a palette
passes when check_core, run on the brand with the palette applied, finds nothing.
"""
import json
import os
import subprocess
import sys
from itertools import combinations
from pathlib import Path

import pytest
import yaml
from pydantic import TypeAdapter

from brandos.builder import palettes
from brandos.builder.contracts import Palette, PaletteAnswers
from brandos.checks import check_core
from brandos.color import CVD, contrast, distance
from brandos.config import load_config
from brandos.errors import BrandError
from brandos.models import AddItem, Change, Config, Core, RemoveItem, ReplacePairs, SetValue

PROJECT = Path(__file__).resolve().parent.parent
RIVALS = [{"name": "Northlight", "lead_color": "#1D3F8F"}, {"name": "Ember", "lead_color": "#D9482B"}]  # the spec's
ANSWER_SETS = [PaletteAnswers(), PaletteAnswers(hues=["green"], feel=["calm"]),
               PaletteAnswers(hues=["red", "blue"], feel=["bold"], avoid_hues=["yellow"])]
CHANGES = TypeAdapter(list[Change])


def sample(**update) -> Core:
    data = yaml.safe_load((PROJECT / "brands" / "sample" / "core.yaml").read_text(encoding="utf-8"))
    return Core.model_validate({**data, **update})


@pytest.fixture
def rivals_core() -> Core:
    return sample(competitors=RIVALS)


def toml(tmp_path: Path, text: str) -> Config:
    (tmp_path / "brandos.toml").write_text(text, encoding="utf-8")
    return load_config(tmp_path)


def apply(core: Core, changes: list) -> Core:
    """Apply a change list the way ADR-008 rule 0 does: on a plain dict, validated once at the end."""
    data = core.model_dump()
    for c in CHANGES.validate_python([x.model_dump() for x in changes]):
        section, _, key = c.path.partition(".")
        if isinstance(c, SetValue):
            data[section][key]["value"] = c.value
        elif isinstance(c, AddItem):
            assert key not in data[section]
            data[section][key] = c.item.model_dump()
        elif isinstance(c, RemoveItem):
            del data[section][key]
        else:
            data[c.path] = [p.model_dump() for p in c.value]
    return Core.model_validate(data)


def colours(p: Palette) -> dict[str, str]:
    return {c.key: c.value for c in p.colors}


def lead(p: Palette) -> str:
    return next(c.value for c in p.colors if c.role == "lead")


# --- the spec's acceptance examples ------------------------------------------------------------------------

def test_every_lead_clears_both_rival_leads(rivals_core):
    config = Config()
    for answers in ANSWER_SETS:
        found = palettes.suggest_palettes(rivals_core, answers, config)
        assert len(found.palettes) == 3 and found.blocked == []
        for p in found.palettes:
            for rival in RIVALS:
                assert distance(lead(p), rival["lead_color"]) >= config.thresholds.rival_distance


def test_a_wider_rival_distance_from_brandos_toml_is_held(rivals_core, tmp_path):
    config = toml(tmp_path, "[thresholds]\nrival_distance = 20.0\n")
    found = palettes.suggest_palettes(rivals_core, PaletteAnswers(seed=3), config)
    assert found.palettes
    assert all(distance(lead(p), r["lead_color"]) >= 20.0 for p in found.palettes for r in RIVALS)


def test_every_pair_meets_its_floor(rivals_core):
    config = Config()
    for answers in ANSWER_SETS:
        for p in palettes.suggest_palettes(rivals_core, answers, config).palettes:
            values = colours(p)
            for pair in p.pairs:
                assert contrast(values[pair.foreground], values[pair.background]) >= getattr(config.thresholds.contrast, pair.use)


def test_text_contrast_seven_from_brandos_toml_makes_every_text_pair_seven(rivals_core, tmp_path):
    config = toml(tmp_path, "[thresholds.contrast]\ntext = 7.0\n")
    found = palettes.suggest_palettes(rivals_core, PaletteAnswers(seed=11), config)
    assert len(found.palettes) == 3
    text_pairs = [(p, pair) for p in found.palettes for pair in p.pairs if pair.use == "text"]
    assert text_pairs
    for p, pair in text_pairs:
        assert contrast(colours(p)[pair.foreground], colours(p)[pair.background]) >= 7.0


def test_signal_colours_stay_apart_under_every_colour_vision(rivals_core):
    config = Config()
    for answers in ANSWER_SETS:
        for p in palettes.suggest_palettes(rivals_core, answers, config).palettes:
            signal = [c.value for c in p.colors if c.role != "neutral"]
            assert len(signal) == 3
            for a, b in combinations(signal, 2):
                for vision in (None, *CVD):
                    assert distance(a, b, vision) >= config.thresholds.cvd_distance, (a, b, vision)


def test_equal_inputs_give_equal_palettes(rivals_core):
    for answers in ANSWER_SETS:
        assert palettes.suggest_palettes(rivals_core, answers, Config()) == palettes.suggest_palettes(rivals_core, answers, Config())
    one = palettes.suggest_palettes(rivals_core, PaletteAnswers(seed=1), Config())
    two = palettes.suggest_palettes(rivals_core, PaletteAnswers(seed=2), Config())
    assert [lead(p) for p in one.palettes] != [lead(p) for p in two.palettes]  # the seed is used


def test_equal_inputs_give_equal_palettes_in_another_process(rivals_core):
    """Fails if the generator leans on anything process-dependent, such as str hashing or set order."""
    script = ("import json, sys; from brandos.builder import palettes; from brandos.builder.contracts import PaletteAnswers;"
              "from brandos.models import Config, Core;"
              "core = Core.model_validate_json(sys.stdin.read());"
              "print(palettes.suggest_palettes(core, PaletteAnswers(hues=['green', 'blue'], feel=['warm'], seed=5), Config()).model_dump_json())")
    runs = set()
    for hash_seed in ("1", "2"):
        env = {**os.environ, "PYTHONHASHSEED": hash_seed, "PYTHONPATH": str(PROJECT)}
        out = subprocess.run([sys.executable, "-c", script], input=rivals_core.model_dump_json(), capture_output=True,
                             text=True, env=env, check=True, cwd=PROJECT)
        runs.add(out.stdout)
    assert len(runs) == 1
    here = palettes.suggest_palettes(rivals_core, PaletteAnswers(hues=["green", "blue"], feel=["warm"], seed=5), Config())
    assert json.loads(runs.pop()) == json.loads(here.model_dump_json())


def test_an_impossible_rival_distance_returns_nothing_and_says_why(rivals_core, tmp_path):
    config = toml(tmp_path, "[thresholds]\nrival_distance = 100.0\n")
    found = palettes.suggest_palettes(rivals_core, PaletteAnswers(), config)
    assert found.palettes == []
    assert found.blocked and "rival_distance" in found.blocked[0] and "100.0" in found.blocked[0]


def test_no_palette_colour_equals_a_rival_lead(rivals_core):
    """With a kept lead the ink is always the same near-black. A rival leading with exactly that colour (far enough
    from the lead to pass the distance check) must never see it come back (BR-BB-04)."""
    kept = PaletteAnswers(keep_lead="#1F5C4A")
    inks = {colours(p)["ink"] for p in palettes.suggest_palettes(rivals_core, kept, Config()).palettes}
    assert len(inks) == 1
    ink = inks.pop()
    assert distance(ink, "#1F5C4A") >= Config().thresholds.rival_distance
    core = sample(competitors=[*RIVALS, {"name": "Copycat", "lead_color": ink}])
    found = palettes.suggest_palettes(core, kept, Config())
    assert not {c.value for p in found.palettes for c in p.colors} & {r.lead_color for r in core.competitors}
    assert found.palettes == [] and "rival's lead colour" in found.blocked[0]


@pytest.mark.parametrize("answers", ANSWER_SETS, ids=["no-answers", "calm-green", "bold-red-blue"])
def test_check_core_finds_nothing_on_any_applied_palette(answers, rivals_core):
    """The lane guarantee: over 20 seeds, every palette applied through palette_changes passes check_core."""
    config = Config()
    for seed in range(20):
        found = palettes.suggest_palettes(rivals_core, answers.model_copy(update={"seed": seed}), config)
        assert found.palettes, (seed, found.blocked)
        for p in found.palettes:
            changed = apply(rivals_core, palettes.palette_changes(rivals_core, p))
            assert colours(p) == {k: c.value for k, c in changed.colors.items()} and changed.pairs == p.pairs
            assert check_core(changed, config) == [], (seed, p.id)


def test_check_core_finds_nothing_with_a_stricter_config(rivals_core, tmp_path):
    config = toml(tmp_path, "[thresholds]\ncvd_distance = 15.0\nrival_distance = 20.0\n[thresholds.contrast]\ntext = 7.0\n")
    for seed in range(5):
        for p in palettes.suggest_palettes(rivals_core, PaletteAnswers(seed=seed), config).palettes:
            assert check_core(apply(rivals_core, palettes.palette_changes(rivals_core, p)), config) == []


# --- answers -------------------------------------------------------------------------------------------------

def _hue(value: str) -> float:
    return palettes._lch(value)[2]


def test_asked_hue_families_lead_and_avoided_ones_never_appear(rivals_core):
    found = palettes.suggest_palettes(rivals_core, PaletteAnswers(hues=["green"], seed=2), Config())
    assert all(palettes._inside(_hue(lead(p)), [palettes.HUE_FAMILIES["green"]]) for p in found.palettes)
    avoid = ["green", "teal", "blue"]
    found = palettes.suggest_palettes(rivals_core, PaletteAnswers(avoid_hues=avoid, seed=2), Config())
    arcs = [palettes.HUE_FAMILIES[h] for h in avoid]
    for p in found.palettes:
        for c in p.colors:
            if c.role in ("lead", "support"):
                assert not palettes._inside(_hue(c.value), arcs), (c.key, c.value)


def test_a_kept_lead_is_kept(rivals_core):
    found = palettes.suggest_palettes(rivals_core, PaletteAnswers(keep_lead="#1f5c4a"), Config())
    assert len(found.palettes) == 3 and {lead(p) for p in found.palettes} == {"#1F5C4A"}


def test_a_kept_lead_too_close_to_a_rival_is_blocked(rivals_core):
    found = palettes.suggest_palettes(rivals_core, PaletteAnswers(keep_lead="#1D3F90"), Config())
    assert found.palettes == [] and "rival_distance" in found.blocked[0]


def test_every_asked_hue_avoided_is_blocked_not_guessed(rivals_core):
    found = palettes.suggest_palettes(rivals_core, PaletteAnswers(hues=["green"], avoid_hues=["green"]), Config())
    assert found.palettes == [] and "avoid_hues" in found.blocked[0]


def test_an_unknown_hue_family_is_refused(rivals_core):
    with pytest.raises(BrandError, match="unknown hue family: chartreuse"):
        palettes.suggest_palettes(rivals_core, PaletteAnswers(hues=["chartreuse"]), Config())
    with pytest.raises(BrandError, match="count"):
        palettes.suggest_palettes(rivals_core, PaletteAnswers(), Config(), count=0)


def test_count_is_honoured_and_palettes_differ(rivals_core):
    found = palettes.suggest_palettes(rivals_core, PaletteAnswers(seed=9), Config(), count=4)
    assert len(found.palettes) == 4 and len({p.id for p in found.palettes}) == 4
    for a, b in combinations(found.palettes, 2):
        assert colours(a) != colours(b)


def test_reported_checks_are_true(rivals_core):
    """The numbers shown to the person are real: each contrast check matches the pair it names, rounded down."""
    p = palettes.suggest_palettes(rivals_core, PaletteAnswers(seed=6), Config()).palettes[0]
    values = colours(p)
    shown = {c.subject: c for c in p.checks if c.rule == "readable-contrast"}
    assert len(shown) == len(p.pairs)
    for pair in p.pairs:
        check = shown[f"{pair.foreground} on {pair.background} (text)"]
        assert check.value <= contrast(values[pair.foreground], values[pair.background]) < check.value + 0.01
        assert check.value >= check.limit
    rivals = [c for c in p.checks if c.rule == "open-color-space"]
    assert len(rivals) == len(RIVALS) and all(c.value >= c.limit for c in rivals)
    assert all(c.why for c in p.colors)


# --- palette_changes ---------------------------------------------------------------------------------------

def test_palette_changes_reuses_keys_by_role_and_removes_the_rest(rivals_core):
    """The sample's support colour is 'glow': the palette keeps that key, so patterns naming it keep working."""
    p = palettes.suggest_palettes(rivals_core, PaletteAnswers(seed=1), Config()).palettes[0]
    assert set(colours(p)) == {"lead", "glow", "ink", "paper", "alert"}
    core = rivals_core.model_copy(update={"colors": {**rivals_core.colors,
                                                     "spare": rivals_core.colors["glow"].model_copy(update={"value": "#ABCDEF"})}})
    changes = palettes.palette_changes(core, p)
    assert [c.path for c in changes if isinstance(c, RemoveItem)] == ["colors.spare"]
    assert {c.path for c in changes if isinstance(c, SetValue)} == {f"colors.{k}" for k in colours(p)}
    assert p.pairs == core.pairs and not [c for c in changes if isinstance(c, ReplacePairs)]  # same layout: no change
    moved = p.model_copy(update={"pairs": p.pairs[:2]})
    assert isinstance(palettes.palette_changes(core, moved)[-1], ReplacePairs)


def test_palette_changes_adds_keys_a_brand_lacks_and_skips_settled_colours(rivals_core):
    colors = {k: c for k, c in rivals_core.colors.items() if k != "glow"}
    core = rivals_core.model_copy(update={"colors": colors})
    p = palettes.suggest_palettes(core, PaletteAnswers(keep_lead="#1F5C4A", seed=1), Config()).palettes[0]
    changes = palettes.palette_changes(core, p)
    added = [c for c in changes if isinstance(c, AddItem)]
    assert [c.path for c in added] == ["colors.support"] and added[0].item.role == "support"
    assert "colors.lead" not in {c.path for c in changes}  # a kept lead keeps its value and reason
    by_path = {c.path: c for c in changes}
    ink_why = next(c.why for c in p.colors if c.key == "ink")
    settled = core.model_copy(update={"colors": {**core.colors, "ink": core.colors["ink"].model_copy(
        update={"value": colours(p)["ink"], "reason": "Old reason"})}})
    reason_only = {c.path: c for c in palettes.palette_changes(settled, p)}["colors.ink"]
    assert (reason_only.value, reason_only.reason) == (colours(p)["ink"], ink_why)  # other colours: reason-only set
    settled = settled.model_copy(update={"colors": {**settled.colors, "ink": settled.colors["ink"].model_copy(
        update={"reason": ink_why})}})
    assert "colors.ink" not in {c.path for c in palettes.palette_changes(settled, p)}
    assert by_path["colors.ink"].reason == ink_why
    assert apply(core, changes).colors["support"].value == colours(p)["support"]


def test_a_new_key_never_takes_a_name_used_for_another_role(rivals_core):
    colors = {k: c for k, c in rivals_core.colors.items() if k != "glow"}
    colors["support"] = rivals_core.colors["alert"]  # a functional colour named 'support', and no support colour
    del colors["alert"]
    core = rivals_core.model_copy(update={"colors": colors})
    p = palettes.suggest_palettes(core, PaletteAnswers(seed=1), Config()).palettes[0]
    by_role = {c.role: c.key for c in p.colors}
    assert by_role["functional"] == "support" and by_role["support"] == "support-2"
    assert check_core(apply(core, palettes.palette_changes(core, p)), Config()) == []


def test_palette_changes_refuses_to_change_a_keys_role(rivals_core):
    p = palettes.suggest_palettes(rivals_core, PaletteAnswers(seed=1), Config()).palettes[0]
    other = rivals_core.model_copy(update={"colors": {**rivals_core.colors,
                                                      "glow": rivals_core.colors["alert"]}})  # glow is functional here
    with pytest.raises(BrandError, match="colors.glow"):
        palettes.palette_changes(other, p)


def test_avoided_hues_hold_on_the_stored_colour_without_the_margin(rivals_core, monkeypatch):
    """Fitting and 8-bit rounding move a hue a little: a support drawn just outside 'blue' was stored as #A4BBFF,
    inside it. The final check judges the stored colour; with the margin off it alone keeps blue out."""
    monkeypatch.setattr(palettes, "MARGIN", 0.0)
    arcs = [palettes.HUE_FAMILIES[h] for h in ("green", "teal", "blue")]
    for seed in range(10):
        for p in palettes.suggest_palettes(rivals_core, PaletteAnswers(avoid_hues=["green", "teal", "blue"], seed=seed), Config()).palettes:
            for c in p.colors:
                if c.role in ("lead", "support") and palettes._lch(c.value)[1] >= palettes.GREY:
                    assert not palettes._inside(_hue(c.value), arcs), (seed, c.key, c.value)


# --- sub-brand mode ----------------------------------------------------------------------------------------

@pytest.fixture
def kids(tmp_path, monkeypatch):
    """`brandos init acme` plus a sub-brand acme-kids in a temp repo, with the spec's rivals on the parent."""
    from brandos import scaffold
    from brandos.store import Store

    for name in ("BRANDOS_BRANDS", "BRANDOS_PROJECT", "BRANDOS_CLI"):
        monkeypatch.delenv(name, raising=False)
    root = tmp_path / "acme-brand"
    (root / ".git").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    scaffold.init(root, "acme", "Acme")
    store = Store(company=root)
    parent = root / "brands" / "acme" / "core.yaml"
    data = yaml.safe_load(parent.read_text(encoding="utf-8"))
    parent.write_text(yaml.safe_dump({**data, "competitors": RIVALS}, sort_keys=False), encoding="utf-8")
    scaffold.new_brand(store, "acme-kids", "Acme Kids", "acme")
    return root / "brands" / "acme-kids" / "core.yaml", store


def _own(path: Path, **sections) -> None:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    path.write_text(yaml.safe_dump({**data, **sections}, sort_keys=False), encoding="utf-8")


def test_a_sub_brand_palette_never_removes_and_keeps_inherited_pairs(kids):
    _, store = kids
    core = store.core("acme-kids")
    assert core.extends == "acme"
    for seed in range(5):
        for p in palettes.suggest_palettes(core, PaletteAnswers(seed=seed), Config()).palettes:
            changes = palettes.palette_changes(core, p)
            assert not [c for c in changes if isinstance(c, RemoveItem)]
            assert {c.op for c in changes} <= {"set", "add"}  # the sample layout equals the parent's pairs
            assert check_core(apply(core, changes), Config()) == []


def test_a_sub_brand_keeps_its_own_extra_colour_and_replaces_its_own_pairs(kids):
    """The child owns 'spark' (a second support) and its own pairs. The palette leaves spark in place, so it is
    checked with spark there; the child's pairs differ from the palette's and are replaced."""
    path, store = kids
    _own(path, colors={"spark": {"value": "#FFD23F", "role": "support", "status": "flexible", "reason": "Play"}},
         pairs=[{"foreground": "ink", "background": "spark", "use": "text"}])
    core = store.core("acme-kids")
    assert "spark" in core.colors and len(core.pairs) == 1
    found = palettes.suggest_palettes(core, PaletteAnswers(seed=2), Config())
    assert found.palettes
    for p in found.palettes:
        assert "spark" not in colours(p)
        changes = palettes.palette_changes(core, p)
        assert not [c for c in changes if isinstance(c, RemoveItem)]
        assert isinstance(changes[-1], ReplacePairs) and changes[-1].value == p.pairs
        changed = apply(core, changes)
        assert changed.colors["spark"].value == "#FFD23F"
        assert check_core(changed, Config()) == []


def test_a_sub_brand_keeping_a_red_functional_still_gets_palettes(kids):
    """The auditor's input: the child keeps its own 'warn' #C0392B. The alert is drawn clear of it, so palettes
    come back; if none could, the block would have to name colour vision, not contrast."""
    path, store = kids
    _own(path, colors={"warn": {"value": "#C0392B", "role": "functional", "status": "flexible", "reason": "Warnings"}})
    core = store.core("acme-kids")
    found = palettes.suggest_palettes(core, PaletteAnswers(seed=1), Config())
    assert found.palettes or "cvd_distance" in found.blocked[0]
    assert found.palettes
    for p in found.palettes:
        changed = apply(core, palettes.palette_changes(core, p))
        assert changed.colors["warn"].value == "#C0392B" and check_core(changed, Config()) == []


def test_a_block_caused_by_colour_vision_is_labelled_cvd(kids):
    """Two kept colours that look alike fail check_core whatever the palette: every candidate is stopped by
    not-color-alone, and the blocked line must say colour vision."""
    path, store = kids
    _own(path, colors={"warn": {"value": "#C0392B", "role": "functional", "status": "flexible", "reason": "Warnings"},
                       "warn2": {"value": "#C1392B", "role": "functional", "status": "flexible", "reason": "Twin"}})
    found = palettes.suggest_palettes(store.core("acme-kids"), PaletteAnswers(seed=1), Config())
    assert found.palettes == []
    assert "cvd_distance" in found.blocked[0]  # the most common cause comes first
    assert not [line for line in found.blocked if "contrast.text" in line]  # not mislabelled as contrast


# --- through the real store (CR-9) -------------------------------------------------------------------------

def _approve(store, brand: str, changes: list) -> None:
    """Propose as the agent would, citing the person's answers on each change that can carry evidence (the
    sample's lead is locked, OQ-BB-04), then approve as the person would."""
    cited = [c.model_copy(update={"evidence": ["The founder's answers in the builder dialogue, 2026-12-19"]})
             if "evidence" in type(c).model_fields else c for c in changes]
    store.approve(brand, store.propose_changes(brand, cited, "Palette chosen in the builder", [], "test-agent").id, "test-person")


@pytest.mark.parametrize("brand", ["acme", "acme-kids"])
def test_no_set_colour_keeps_its_old_reason(kids, brand):
    """Before CR-9 a set changed only the value, so the sample lead kept 'no listed rival leads with green' under a
    red lead. Now every colour the palette touches carries the palette's why; status and role stay."""
    _, store = kids
    before = store.core(brand)
    p = palettes.suggest_palettes(before, PaletteAnswers(hues=["red"], seed=3), store.config).palettes[0]
    changes = palettes.palette_changes(before, p)
    assert {c.path for c in changes if isinstance(c, SetValue)} == {f"colors.{c.key}" for c in p.colors}
    _approve(store, brand, changes)
    after = store.core(brand)
    for c in p.colors:
        got = after.colors[c.key]
        assert (got.value, got.reason) == (c.value, c.why), c.key
        assert got.reason != before.colors[c.key].reason
        assert (got.status, got.role) == (before.colors[c.key].status, before.colors[c.key].role)
    if brand == "acme-kids":
        assert store.core("acme").colors["lead"].reason == before.colors["lead"].reason  # the parent is untouched


def test_keep_lead_on_a_locked_lead_needs_no_lead_evidence(kids):
    """The init repo's lead is locked. Keeping it makes no change on colors.lead, so the set is accepted and
    approved with no evidence on any change; the lead keeps its value, reason and status."""
    _, store = kids
    before = store.core("acme")
    assert before.colors["lead"].status == "locked"
    p = palettes.suggest_palettes(before, PaletteAnswers(keep_lead=before.colors["lead"].value, seed=1), store.config).palettes[0]
    changes = palettes.palette_changes(before, p)
    assert "colors.lead" not in {c.path for c in changes} and changes
    store.approve("acme", store.propose_changes("acme", changes, "Kept lead, new palette", [], "test-agent").id, "test-person")
    after = store.core("acme")
    assert after.colors["lead"] == before.colors["lead"]
    assert {k: c.value for k, c in after.colors.items()} == colours(p)
