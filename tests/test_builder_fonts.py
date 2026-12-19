"""Lane C: the font catalogue and type suggestions (FR-BB-06, BR-BB-03)."""
import datetime
from pathlib import Path

import pytest
import yaml

from brandos.builder import fonts
from brandos.builder.contracts import PERSON_FONT_CHECK, TypeAnswers, TypePair
from brandos.errors import BrandError
from brandos.models import AddItem, Core, FontCatalog, SetValue
from brandos.store import Store

PROJECT = Path(__file__).resolve().parent.parent
SHIPPED = PROJECT / "builder" / "fonts.yaml"


def sample(**update) -> Core:
    data = yaml.safe_load((PROJECT / "brands" / "sample" / "core.yaml").read_text(encoding="utf-8"))
    return Core.model_validate({**data, **update})


def catalog(*rows) -> FontCatalog:
    """Invented families for tests only: (name, category, voice, scripts)."""
    return FontCatalog.model_validate({"schema_version": 1, "fonts": [
        {"family": name, "category": cat, "voice": voice, "scripts": scripts, "license": "OFL-1.1",
         "license_source": f"https://fonts.example/{name.lower().replace(' ', '-')}/OFL.txt", "checked": "2026-12-19",
         "checked_by": "test"} for name, cat, voice, scripts in rows]})


# The golden test's catalogue (tests/test_golden_bb.py::CATALOG), repeated so this file stands alone.
GOLDEN = catalog(*[(f"Testfont {n}", c, ["plain", "warm"], ["latin"])
                   for n, c in (("Serif", "serif"), ("Sans", "sans"), ("Slab", "slab"), ("Mono", "mono"))])


# --- the shipped catalogue ---------------------------------------------------------------------------------

def test_shipped_catalogue_validates_and_is_small_and_real():
    raw = yaml.safe_load(SHIPPED.read_text(encoding="utf-8"))
    found = FontCatalog.model_validate(raw)
    assert 12 <= len(found.fonts) <= 20
    assert Store().fonts() == found  # the store reads the same file the same way


def test_every_entry_says_where_and_when_its_licence_was_read():
    today = datetime.date.today()
    for f in Store().fonts().fonts:
        assert f.license_source.startswith("https://"), f.family
        assert datetime.date.fromisoformat(f.checked) <= today, f.family
        assert f.checked_by.strip(), f.family


def test_every_entry_names_a_licence_file_of_its_own_family():
    """A licence URL copied from another entry would point at another family's file."""
    sources = [f.license_source for f in Store().fonts().fonts]
    assert len(sources) == len(set(sources))
    for f in Store().fonts().fonts:
        assert f.family.casefold().replace(" ", "") in f.license_source.casefold(), f.family


def test_every_voice_tag_is_a_feel_word_the_dialogues_offer():
    """Voice tags meet the answers' feel words only if they share a vocabulary: the art dialogue's feel options,
    which suggest_type accepts exactly."""
    art = yaml.safe_load((PROJECT / "art" / "dialogue.yaml").read_text(encoding="utf-8"))
    feel = set(next(q for q in art["questions"] if q["id"] == "feel")["options"])
    assert set(fonts.FEEL_WORDS) == feel
    for f in Store().fonts().fonts:
        assert set(f.voice) <= feel, (f.family, set(f.voice) - feel)
        assert set(f.scripts) <= set(fonts.SCRIPTS), (f.family, set(f.scripts) - set(fonts.SCRIPTS))


# --- suggest_type ------------------------------------------------------------------------------------------

def test_golden_catalogue_gives_two_to_four_pairs_with_notes_and_the_person_check():
    found = fonts.suggest_type(sample(), TypeAnswers(feel=["warm"]), GOLDEN)
    assert 2 <= len(found.pairs) <= 4
    assert found.person == [PERSON_FONT_CHECK]
    known = {f.family: f for f in GOLDEN.fonts}
    for p in found.pairs:
        assert p.display != p.body and p.why
        assert {n.family for n in p.licenses} == {p.display, p.body}
        for note in p.licenses:
            f = known[note.family]
            assert (note.license, note.license_source, note.checked) == (f.license, f.license_source, f.checked)


def test_shipped_catalogue_gives_pairs_for_common_answers():
    shipped = Store().fonts()
    for answers in (TypeAnswers(), TypeAnswers(feel=["technical"]), TypeAnswers(feel=["playful", "warm"]),
                    TypeAnswers(feel=["serious"], scripts=["latin", "cyrillic", "greek"])):
        found = fonts.suggest_type(sample(), answers, shipped)
        assert 2 <= len(found.pairs) <= 4, answers
        assert found.person == [PERSON_FONT_CHECK]


def test_pairs_cover_every_asked_script():
    cat = catalog(("Latin Serif", "serif", ["warm"], ["latin"]), ("Wide Serif", "serif", ["warm"], ["latin", "cyrillic"]),
                  ("Latin Sans", "sans", ["warm"], ["latin"]), ("Wide Sans", "sans", ["calm"], ["latin", "cyrillic"]))
    found = fonts.suggest_type(sample(), TypeAnswers(scripts=["latin", "cyrillic"]), cat)
    assert found.pairs
    assert {f for p in found.pairs for f in (p.display, p.body)} <= {"Wide Serif", "Wide Sans"}


def test_a_script_one_family_covers_gives_that_family_alone():
    cat = catalog(("Wide Sans", "sans", ["calm"], ["latin", "devanagari"]), ("Latin Serif", "serif", ["warm"], ["latin"]))
    found = fonts.suggest_type(sample(), TypeAnswers(scripts=["devanagari"]), cat)
    assert [(p.display, p.body) for p in found.pairs] == [("Wide Sans", "Wide Sans")]
    assert len(found.pairs[0].licenses) == 1


def test_no_family_covers_the_script_gives_none():
    found = fonts.suggest_type(sample(), TypeAnswers(scripts=["hebrew"]), GOLDEN)
    assert found.pairs == [] and found.person == [PERSON_FONT_CHECK]


def test_an_empty_catalogue_gives_none_and_still_the_person_check():
    found = fonts.suggest_type(sample(), TypeAnswers(feel=["warm"]), FontCatalog(schema_version=1))
    assert found.pairs == [] and found.person == [PERSON_FONT_CHECK]


def test_avoided_categories_never_appear():
    found = fonts.suggest_type(sample(), TypeAnswers(avoid=["serif", "slab"]), Store().fonts())
    by_family = {f.family: f.category for f in Store().fonts().fonts}
    assert found.pairs
    assert not {by_family[f] for p in found.pairs for f in (p.display, p.body)} & {"serif", "slab"}
    with pytest.raises(BrandError, match="unknown font category: gothic"):
        fonts.suggest_type(sample(), TypeAnswers(avoid=["gothic"]), Store().fonts())


def test_an_unknown_script_or_feel_word_is_refused_not_answered_with_nothing():
    """Both used to match no family and return no pairs, which read as 'no font fits'."""
    with pytest.raises(BrandError, match=r"unknown script: klingon; allowed: latin, cyrillic"):
        fonts.suggest_type(sample(), TypeAnswers(scripts=["latin", "klingon"]), Store().fonts())
    with pytest.raises(BrandError, match=r"unknown feel word: cosy; allowed: premium, playful, warm"):
        fonts.suggest_type(sample(), TypeAnswers(feel=["warm", "cosy"]), Store().fonts())


def test_the_feel_decides_the_first_pair():
    cat = catalog(("Calm Serif", "serif", ["calm"], ["latin"]), ("Loud Slab", "slab", ["bold"], ["latin"]),
                  ("Plain Sans", "sans", ["calm"], ["latin"]))
    assert fonts.suggest_type(sample(), TypeAnswers(feel=["bold"]), cat).pairs[0].display == "Loud Slab"
    assert fonts.suggest_type(sample(), TypeAnswers(feel=["calm"]), cat).pairs[0].display == "Calm Serif"


def test_without_feel_the_brands_tone_is_used():
    """The sample's tone is 'Plain, warm and practical': the warm families come first."""
    cat = catalog(("Cold Serif", "serif", ["serious"], ["latin"]), ("Warm Serif", "serif", ["warm"], ["latin"]),
                  ("Plain Sans", "sans", ["minimal"], ["latin"]))
    assert fonts.suggest_type(sample(), TypeAnswers(), cat).pairs[0].display == "Warm Serif"


def test_niche_categories_only_head_a_pair_when_the_feel_asks():
    cat = catalog(("Hand", "handwriting", ["playful"], ["latin"]), ("Text Serif", "serif", ["calm"], ["latin"]),
                  ("Text Sans", "sans", ["calm"], ["latin"]))
    displays = {p.display for p in fonts.suggest_type(sample(), TypeAnswers(feel=["calm"]), cat).pairs}
    assert "Hand" not in displays
    playful = fonts.suggest_type(sample(), TypeAnswers(feel=["playful"]), cat).pairs
    assert playful[0].display == "Hand" and all(p.body != "Hand" for p in playful)


def test_suggestions_are_deterministic():
    shipped = Store().fonts()
    assert fonts.suggest_type(sample(), TypeAnswers(feel=["warm"]), shipped) == fonts.suggest_type(sample(), TypeAnswers(feel=["warm"]), shipped)


# --- type_changes ------------------------------------------------------------------------------------------

def _pair(display: str, body: str) -> TypePair:
    found = fonts.suggest_type(sample(), TypeAnswers(), Store().fonts()).pairs[0]
    return found.model_copy(update={"display": display, "body": body})


def test_type_changes_sets_only_what_differs():
    core = sample()  # display Fraunces, body Inter
    changes = fonts.type_changes(core, _pair("Fraunces", "Work Sans"))
    assert [(type(c), c.path, c.value) for c in changes] == [(SetValue, "type.body", "Work Sans")]
    assert fonts.type_changes(core, _pair("Fraunces", "Inter")) == []


def test_type_changes_adds_a_missing_key():
    core = sample(type={"display": {"value": "Fraunces", "status": "flexible", "reason": "Headings"}})
    changes = fonts.type_changes(core, _pair("Lora", "Inter"))
    assert [c.path for c in changes] == ["type.display", "type.body"]
    assert isinstance(changes[1], AddItem) and changes[1].item.value == "Inter"
