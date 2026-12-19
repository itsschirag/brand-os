"""Lane B of Phase 0.5: builder dialogues and the text checks (FR-BB-01 to FR-BB-04, BR-BB-03).

Builder functions are pure, so these tests build their inputs in memory: the sample core read once from the repo,
proposals and decisions as models. Nothing here writes a file.
"""
import ast
import importlib
from pathlib import Path
from typing import get_args

import pytest
import yaml
from pydantic import TypeAdapter

from brandos.builder import names, steps, strategy, voice
from brandos.builder.contracts import (
    PERSON_NAME_CHECK,
    STEP_PATHS,
    VOICE_SEPARATOR,
    PaletteAnswers,
    StrategyDraft,
    TypeAnswers,
    VoiceGuide,
)
from brandos.models import (
    DIALOGUE_STEPS,
    ITEM_SECTIONS,
    NAME_PATH,
    STEP_ORDER,
    Change,
    ChangeSet,
    Core,
    Decision,
    FontCategory,
    Logo,
    LogoVersion,
    Pattern,
    Patterns,
    Proposal,
    Rival,
)
from brandos.store import Store

PROJECT = Path(__file__).resolve().parent.parent
LANE_B = ("steps", "strategy", "names", "voice")
CHANGES = TypeAdapter(list[Change])


@pytest.fixture(scope="module")
def store() -> Store:
    return Store(root=PROJECT, brands=PROJECT / "brands")


@pytest.fixture(scope="module")
def rule_ids(store) -> set[str]:
    return {r.id for r in store.rules()}


@pytest.fixture(scope="module")
def sample(store) -> Core:
    return store.core("sample")


@pytest.fixture
def fresh(sample) -> Core:
    """What `brandos init acme` makes: the sample's values under the brand's own id and name."""
    return sample.model_copy(update={"id": "acme", "name": "Acme"})


def apply(core: Core, changes: list) -> Core:
    """Set, add and remove applied to a plain dict and validated once, as the kernel does (ADR-008 rule 0)."""
    data = core.model_dump()
    for c in CHANGES.validate_python(changes):
        if c.path == NAME_PATH:
            data["name"] = c.value
            continue
        section, key = c.path.split(".")
        if c.op == "set":
            data[section][key]["value"] = c.value
        elif c.op == "add":
            data[section][key] = c.item.model_dump()
        else:
            del data[section][key]
    return Core.model_validate(data)


def change_set(pid: str, changes: list, status: str = "open") -> ChangeSet:
    """A change set as the store would hold it; building one proves ChangeSet accepts the changes."""
    return ChangeSet(kind="change_set", id=pid, changes=CHANGES.validate_python(changes), reason="r", proposed_by="agent",
                     created="2026-12-19", base_version="1.0", status=status)


def decision(pid: str, version: str, changes: list | None = None, path: str = "+", outcome: str = "approved",
             new_value: str = "x") -> Decision:
    return Decision(proposal=pid, outcome=outcome, path=path, old_value="o", new_value=new_value, reason="r",
                    decided_by="person", date="2026-12-19", version=version,
                    changes=CHANGES.validate_python(changes) if changes else None)


def in_step(step: str, changes: list) -> bool:
    return all(any(c.path.startswith(p) if p.endswith(".") else c.path == p for p in STEP_PATHS[step]) for c in changes)


# --- FR-BB-01: dialogues --------------------------------------------------------------------------------------

@pytest.mark.parametrize("step", DIALOGUE_STEPS)
def test_each_dialogue_validates_and_cites_loaded_rules(store, rule_ids, step):
    """Fails when a dialogue file is missing, breaks BuilderDialogue, or names a rule id nobody loads."""
    d = store.builder_dialogue(step)
    assert d.step == step
    assert set(d.rules) <= rule_ids, set(d.rules) - rule_ids


@pytest.mark.parametrize("step", DIALOGUE_STEPS)
def test_dialogue_fills_name_real_core_paths(store, step):
    """An agent prefills from `fills`: a path the core cannot hold would send it looking for nothing."""
    for q in store.builder_dialogue(step).questions:
        if q.fills is not None:
            section = q.fills.split(".")[0]
            assert q.fills in ("name", "competitors") or (section in ITEM_SECTIONS and q.fills.count(".") == 1), q.id


def test_colour_and_type_questions_are_the_suggesters_answers(store):
    """B guarantees this seam to lane C: the answers pass straight to suggest_palettes and suggest_type."""
    assert {q.id for q in store.builder_dialogue("colors").questions} == set(PaletteAnswers.model_fields) - {"seed"}
    assert {q.id for q in store.builder_dialogue("type").questions} == set(TypeAnswers.model_fields)


def test_strategy_asks_customer_problem_rivals_promise_and_proof(store):
    ids = {q.id for q in store.builder_dialogue("strategy").questions}
    assert {"audience", "problem", "rivals", "positioning", "promise", "proof"} <= ids


def _options(dialogue, qid: str) -> set[str]:
    return set(next(q for q in dialogue.questions if q.id == qid).options)


def test_feel_options_are_the_art_dialogues_feel_words(store):
    """Lane C reads feel words (palette lightness, font voice tags) in the art dialogue's vocabulary: a word outside
    it would match nothing. Read from art/dialogue.yaml, never a copy."""
    art = yaml.safe_load((PROJECT / "art" / "dialogue.yaml").read_text(encoding="utf-8"))
    feel = set(next(q for q in art["questions"] if q["id"] == "feel")["options"])
    for step in ("colors", "type"):
        assert _options(store.builder_dialogue(step), "feel") == feel, step


def test_hue_options_are_the_palette_suggesters_hue_families(store):
    """suggest_palettes raises on a hue word outside palettes.HUE_FAMILIES (lane C's contract note). Runs once lane
    C's palettes.py is merged; on lane B's branch the stub has no table to read."""
    from brandos.builder import palettes
    families = getattr(palettes, "HUE_FAMILIES", None)
    if families is None:
        pytest.skip("palettes.HUE_FAMILIES arrives with lane C")
    colors = store.builder_dialogue("colors")
    assert _options(colors, "hues") == set(families)
    assert _options(colors, "avoid_hues") == set(families)


def test_type_avoid_options_are_font_categories(store):
    """TypeAnswers.avoid holds font categories, so its options are the catalogue's categories exactly."""
    avoid = next(q for q in store.builder_dialogue("type").questions if q.id == "avoid")
    assert set(avoid.options) == set(get_args(FontCategory))


# --- FR-BB-03: names ---------------------------------------------------------------------------------------

def _by_name(report):
    return {n.name: n for n in report.names}


def _errors(check) -> set[str]:
    return {f.rule for f in check.findings if f.severity == "error"}


def _one(name: str, rivals: list[str] = (), brand_ids: list[str] = ()):
    return names.check_names([name], list(rivals), list(brand_ids)).names[0]


def test_the_specs_name_example():
    by = _by_name(names.check_names(["Moorlamp", "Rivala", "X9"], ["Rival A"], []))
    assert by["Moorlamp"].passed and by["Moorlamp"].findings == []
    assert not by["Rivala"].passed and names.FAR_FROM_RIVALS in _errors(by["Rivala"])
    assert not by["X9"].passed and names.LETTERS in _errors(by["X9"])


def test_every_name_carries_the_person_check():
    """BR-BB-03: passing or failing, no name is ever called clear to use."""
    report = names.check_names(["Moorlamp", "Rivala", "X9", "Quillo"], ["Rival A"], ["sample"])
    assert len(report.names) == 4
    assert all(PERSON_NAME_CHECK in n.person for n in report.names)


@pytest.mark.parametrize("name, flagged", [
    ("Brandex", True),    # 0 changes from the rival
    ("Brandox", True),    # 1
    ("Brendox", True),    # 2: the boundary is flagged
    ("Grondux", False),   # 3: far enough
])
def test_edit_distance_boundary(name, flagged):
    assert (names.FAR_FROM_RIVALS in _errors(_one(name, ["Brandex"]))) is flagged


def test_edit_distance_counts_inserts_and_deletes():
    assert names._distance("kitten", "sitting") == 3
    assert names._distance("", "abc") == 3 and names._distance("abc", "abc") == 0
    assert names.FAR_FROM_RIVALS in _errors(_one("Brandexes", ["Brandex"]))      # two letters added
    assert names.FAR_FROM_RIVALS not in _errors(_one("Brandexxes", ["Brandex"]))  # three


def test_a_shared_four_letter_stem_is_refused():
    assert names.RIVAL_STEM in _errors(_one("Northwind", ["Northlight"]))
    assert names.RIVAL_STEM not in _errors(_one("Normal Labs", ["Northlight"]))  # 'norm' is not 'nort'
    assert names.RIVAL_STEM not in _errors(_one("Nor", ["Northlight"]))          # under four letters: no stem
    assert names.RIVAL_STEM not in _errors(_one("Lampnorth", ["Northlight"]))    # letters inside a word are not its stem


def test_a_stem_in_any_word_of_either_name():
    assert names.RIVAL_STEM in _errors(_one("Blue Harbor", ["The Harbour Co"]))
    assert names.RIVAL_STEM in _errors(_one("Harbinger", ["The Harbour Co"]))


@pytest.mark.parametrize("name, ok", [("A", False), ("Ab", True), ("Abcdefghijklmn", True), ("Abcdefghijklmno", False),
                                      ("Ab Cdefghijklmno", False), ("Ab Cdefghijklmn", True)])
def test_length_is_2_to_14_letters(name, ok):
    """1 and 15 letters are refused; spaces do not count as letters."""
    assert (names.LENGTH not in _errors(_one(name))) is ok


@pytest.mark.parametrize("name", ["X9", "Moor-lamp", "Moor_lamp", "Moorlamp!", "Moor.lamp", "Moorlamp\u2122", " Moorlamp",
                                  "Moor  lamp", "Moorlamp "])
def test_letters_only(name):
    assert names.LETTERS in _errors(_one(name))


@pytest.mark.parametrize("name", ["Moor Lamp", "Caf\u00e9", "Cafe\u0301", "\u041c\u043e\u0440\u0435"])
def test_letters_from_any_script_and_accents_pass(name):
    assert not _errors(_one(name))


def test_an_existing_brand_id_is_refused():
    ids = ["sample", "acme-kids"]
    assert names.NOT_A_BRAND in _errors(_one("Sample", brand_ids=ids))
    assert names.NOT_A_BRAND in _errors(_one("Acme Kids", brand_ids=ids))
    assert names.NOT_A_BRAND not in _errors(_one("Acmekid", brand_ids=ids))


@pytest.mark.parametrize("name", ["RIVALA", "rivala", "R\u00ccVALA", "rIvAlA"])
def test_rival_matching_ignores_case_and_accents(name):
    assert names.FAR_FROM_RIVALS in _errors(_one(name, ["rival a"]))


def test_stem_and_brand_matching_ignore_case():
    assert names.RIVAL_STEM in _errors(_one("NORTHWIND", ["northlight"]))
    assert names.NOT_A_BRAND in _errors(_one("SAMPLE", brand_ids=["sample"]))


def test_hard_to_say_is_a_warning_not_an_error():
    for name in ("Brrkt", "Strngthx"):
        check = _one(name)
        assert check.passed and [f.rule for f in check.findings] == [names.SAYABLE], name
    assert _one("Lumo").findings == []


def test_an_empty_name_is_refused_outright():
    with pytest.raises(ValueError, match="empty"):
        names.check_names(["Moorlamp", "  "], [], [])


# --- naming rules and cited rule ids ---------------------------------------------------------------------

def test_naming_rules_are_house_rules_one_per_check(store):
    """rules/naming.yaml: one evidence house_rule rule per check names.py runs, citing no sources (CLAUDE.md: no
    unverified quotes)."""
    data = yaml.safe_load((PROJECT / "rules" / "naming.yaml").read_text(encoding="utf-8"))
    assert all(r["evidence"] == "house_rule" and not r.get("sources") for r in data)
    assert {r["id"] for r in data} == _cited("names")
    loaded = {r.id: r for r in store.rules()}
    assert all(loaded[r["id"]].evidence == "house_rule" for r in data)


def _cited(module: str) -> set[str]:
    """Every rule id a module's findings name, read from its source: rule= of Finding(...), the first argument of
    _error(...) (whose own body passes its parameter on), and JUDGE. Names resolve to the module's constants."""
    mod = importlib.import_module(f"brandos.builder.{module}")
    tree = ast.parse(Path(mod.__file__).read_text(encoding="utf-8"))

    def value(node) -> set[str]:
        if isinstance(node, ast.Constant):
            return {node.value}
        if isinstance(node, ast.Name):
            return {getattr(mod, node.id)}
        raise AssertionError(f"{module}: a rule id that is not a constant: {ast.unparse(node)}")

    helper = {id(n) for f in tree.body if isinstance(f, ast.FunctionDef) and f.name == "_error" for n in ast.walk(f)}
    ids: set = set(getattr(mod, "JUDGE", ()))
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and id(n) not in helper:  # _error's own body
            if n.func.id == "Finding":
                ids |= value(next(k.value for k in n.keywords if k.arg == "rule"))
            elif n.func.id == "_error":
                ids |= value(n.args[0])
    return ids


@pytest.mark.parametrize("module", LANE_B)
def test_every_rule_id_a_finding_cites_exists(rule_ids, module):
    assert _cited(module) <= rule_ids, _cited(module) - rule_ids


def test_the_rule_id_collector_finds_each_modules_ids():
    """So an empty collection cannot pass the test above."""
    assert _cited("strategy") == {"one-sentence-position", "keep-the-promise"}
    assert _cited("voice") == {"plain-words", "steady-voice"}
    assert len(_cited("names")) == 6


# --- FR-BB-02: strategy -------------------------------------------------------------------------------------

DRAFT = StrategyDraft(audience="Small cafes that roast their own beans",
                      positioning="For small roasters, the only scale that logs every batch for them.",
                      promise="Every batch is logged without typing", proof="The scale writes the log itself")


def test_a_one_sentence_draft_passes_and_returns_the_rules_to_judge():
    check = strategy.check_strategy(DRAFT)
    assert check.passed and check.findings == []
    assert "keep-the-promise" in check.judge and "one-sentence-position" in check.judge


@pytest.mark.parametrize("positioning", [
    "For small roasters. The only scale that logs every batch.",
    "For small roasters! It logs every batch",
    "For small roasters?\nThe only scale that logs every batch.",
    "For small roasters\nthe only scale that logs every batch",
])
def test_a_two_sentence_positioning_is_flagged(positioning):
    check = strategy.check_strategy(DRAFT.model_copy(update={"positioning": positioning}))
    assert not check.passed and [f.rule for f in check.findings] == ["one-sentence-position"]
    assert "keep-the-promise" in check.judge


@pytest.mark.parametrize("positioning", [
    "For small roasters, e.g. cafes, the only scale that logs every batch.",
    "For roasters who weigh 2.5 kg batches, the only scale that logs each one",
    "  For small roasters, the only scale that logs every batch.  ",
])
def test_abbreviations_and_numbers_do_not_end_a_sentence(positioning):
    assert strategy.check_strategy(DRAFT.model_copy(update={"positioning": positioning})).passed


def test_no_proof_is_a_warning_on_the_promise():
    check = strategy.check_strategy(DRAFT.model_copy(update={"proof": None}))
    assert check.passed and [(f.severity, f.rule) for f in check.findings] == [("warning", "keep-the-promise")]


def test_strategy_changes_touch_only_differing_keys(fresh):
    held = {k: fresh.strategy[k].value for k in ("audience", "positioning", "promise")}
    changes = strategy.strategy_changes(fresh, StrategyDraft(**{**held, "positioning": "New positioning."}))
    assert [(c.op, c.path) for c in changes] == [("set", "strategy.positioning")]
    assert strategy.strategy_changes(fresh, StrategyDraft(**held)) == []


def test_strategy_changes_record_the_draft(fresh):
    changes = strategy.strategy_changes(fresh, DRAFT)
    assert {c.path for c in changes} == {"strategy.audience", "strategy.positioning", "strategy.promise", "strategy.proof"}
    assert next(c for c in changes if c.path == "strategy.proof").op == "add"  # the sample holds no proof
    assert in_step("strategy", changes)
    change_set("p1", changes)
    after = apply(fresh, changes)
    assert {k: after.strategy[k].value for k in ("audience", "positioning", "promise", "proof")} == DRAFT.model_dump()
    new_proof = DRAFT.model_copy(update={"proof": "A log on every batch"})
    assert [(c.op, c.path) for c in strategy.strategy_changes(after, new_proof)] == [("set", "strategy.proof")]


# --- FR-BB-04: voice -----------------------------------------------------------------------------------------

GUIDE = VoiceGuide(tone=["plain", "warm"], use=["fix", "log"], avoid=["revolutionary", "best in class"],
                   examples=["Your scale keeps the log.", "Every batch, written down.", "Weigh it once."])


def _with_line(line: str) -> VoiceGuide:
    return GUIDE.model_copy(update={"examples": [*GUIDE.examples, line]})


def test_a_clean_guide_passes_and_returns_the_rules_to_judge():
    check = voice.check_voice(GUIDE)
    assert check.passed and check.findings == []
    assert set(check.judge) == {"plain-words", "steady-voice"}


@pytest.mark.parametrize("line", ["A revolutionary scale.", "REVOLUTIONARY.", "It is Revolutionary, really.",
                                  "Simply best in class.", "Simply Best\u00a0In  Class."])
def test_an_avoid_word_is_flagged_in_any_case(line):
    check = voice.check_voice(_with_line(line))
    assert not check.passed and [f.rule for f in check.findings] == ["steady-voice"]


@pytest.mark.parametrize("line", ["An unrevolutionary scale.", "Revolutionaryish weights.", "The best in classes."])
def test_an_avoid_word_inside_a_longer_word_is_not_flagged(line):
    assert voice.check_voice(_with_line(line)).passed


def test_24_words_pass_and_25_fail():
    assert voice.check_voice(_with_line(" ".join(["word"] * 24))).passed
    check = voice.check_voice(_with_line(" ".join(["word"] * 25)))
    assert not check.passed and [f.rule for f in check.findings] == ["plain-words"]


def test_a_word_both_used_and_avoided_is_an_error():
    check = voice.check_voice(GUIDE.model_copy(update={"use": ["fix", "Revolutionary"]}))
    assert not check.passed and [f.rule for f in check.findings] == ["steady-voice"]


@pytest.mark.parametrize("guide", [
    GUIDE,
    VoiceGuide(tone=["plain"], examples=["One.", "Two.", "Three."]),  # use and avoid empty
    VoiceGuide(tone=[" spaced ", "x"], use=["a , b"], avoid=["c"], examples=["one / two", " two", "three "]),
    VoiceGuide(tone=["t" * 60] * 20, use=["u" * 60] * 20, avoid=["v" * 60] * 20, examples=["e" * 300] * 10),
])
def test_voice_guide_reads_back_what_voice_changes_stored(fresh, guide):
    changes = voice.voice_changes(fresh, guide)
    assert in_step("voice", changes)
    change_set("p1", changes)
    stored = apply(fresh, changes)
    assert voice.voice_guide(stored) == guide
    assert voice.voice_changes(stored, guide) == []  # stored once, nothing left to change


def test_voice_changes_set_held_keys_and_add_the_rest(fresh):
    ops = {c.path: c.op for c in voice.voice_changes(fresh, GUIDE)}
    assert ops == {"voice.tone": "set", "voice.avoid": "set", "voice.use": "add", "voice.examples": "add"}


def test_an_empty_list_removes_the_held_item_so_the_guide_reads_back(fresh):
    """The sample holds voice.avoid; an item cannot be empty, so a guide with nothing to avoid removes it."""
    ops = {c.path: c.op for c in voice.voice_changes(fresh, VoiceGuide(tone=["plain"], examples=["One.", "Two.", "Three."]))}
    assert ops["voice.avoid"] == "remove" and "voice.use" not in ops


def test_no_guide_until_tone_and_examples_make_one(fresh):
    assert voice.voice_guide(fresh) is None  # the sample has tone and avoid, no examples
    two = apply(fresh, [{"op": "add", "path": "voice.examples",
                         "item": {"value": VOICE_SEPARATOR.join(["One.", "Two."]), "status": "flexible", "reason": "r"}}])
    assert voice.voice_guide(two) is None  # two examples are not a guide


# --- FR-BB-01: step status ----------------------------------------------------------------------------------

LOGO = Logo(schema_version=1, min_size_px=24, clear_space=0.5,
            versions=[LogoVersion(id=k, kind=k, file=f"{k}.svg") for k in ("full-color", "one-color", "reversed")])
RIVAL = Rival(schema_version=1, id="northlight", name="Northlight", lead_color="#1D3F8F")
PATTERN = Pattern(id="social-post", name="Social post", engine="advertising", tasks=["announce"], channels=["social"],
                  status="flexible", reason="r", colors=["lead"], fonts=["body"])


def status(found) -> dict[str, str]:
    return {s.step: s.status for s in found.steps}


def test_a_fresh_brand_has_every_step_not_started(fresh, sample):
    found = steps.builder_steps(fresh, sample, [], [], [], None, Patterns(schema_version=1, version="1.0", patterns=[]))
    assert [s.step for s in found.steps] == list(STEP_ORDER)
    assert set(status(found).values()) == {"not_started"} and found.next == "strategy"


def test_one_open_set_marks_its_step_proposed(fresh, sample):
    open_set = change_set("p1", strategy.strategy_changes(fresh, DRAFT))
    rejected = change_set("p2", [{"op": "set", "path": "voice.tone", "value": "Loud"}], status="rejected")
    single = Proposal(id="p3", path="type.body", old_value="Inter", new_value="Lora", reason="r", proposed_by="a",
                      created="2026-12-19")
    found = steps.builder_steps(fresh, sample, [open_set, rejected, single], [], [], None, None)
    assert status(found)["strategy"] == "proposed" and found.steps[0].proposals == ["p1"]
    assert status(found)["voice"] == "not_started"   # a rejected set is not waiting
    assert status(found)["type"] == "proposed"       # a single-path proposal counts too
    assert found.next == "strategy"


def test_an_approved_set_approves_its_step(fresh, sample):
    changes = strategy.strategy_changes(fresh, DRAFT)
    found = steps.builder_steps(apply(fresh, changes), sample, [change_set("p1", changes, "approved")],
                                [decision("p1", "2.0", changes)], [], None, None)
    assert status(found)["strategy"] == "approved" and found.next == "rivals"


def test_a_decision_approves_a_step_even_when_values_match_the_template(fresh, sample):
    """Approving the sample's own values is still a person's decision."""
    found = steps.builder_steps(fresh, sample, [], [decision("p1", "1.1", path="type.body")], [], None, None)
    assert status(found)["type"] == "approved"


def test_values_that_differ_from_the_template_approve_a_value_step(fresh, sample):
    changed = apply(fresh, [{"op": "set", "path": "type.body", "value": "Lora"}])
    assert status(steps.builder_steps(changed, sample, [], [], [], None, None))["type"] == "approved"
    reasons = fresh.model_copy(update={"type": {k: v.model_copy(update={"reason": "new"}) for k, v in fresh.type.items()}})
    assert status(steps.builder_steps(reasons, sample, [], [], [], None, None))["type"] == "not_started"


def test_the_name_step_needs_a_decision_on_name(fresh, sample):
    """init names the brand, so a name differing from the template's proves nothing (CR-7 Amendment 1)."""
    assert status(steps.builder_steps(fresh, sample, [], [], [], None, None))["name"] == "not_started"
    rename = [{"op": "set", "path": "name", "value": "Moorlamp"}]
    found = steps.builder_steps(apply(fresh, rename), sample, [], [decision("p1", "2.0", rename)], [], None, None)
    assert status(found)["name"] == "approved"


def test_an_open_change_on_an_approved_step_keeps_it_approved(fresh, sample):
    changes = strategy.strategy_changes(fresh, DRAFT)
    again = change_set("p2", [{"op": "set", "path": "strategy.promise", "value": "Logged, always"}])
    found = steps.builder_steps(apply(fresh, changes), sample, [again], [decision("p1", "2.0", changes)], [], None, None)
    assert found.steps[0].status == "approved" and found.steps[0].proposals == ["p2"] and found.steps[0].note


def test_a_rollback_undoes_the_approvals_after_the_version_it_restores(fresh, sample):
    """Rolled back to 1.0, the approval at 2.0 no longer holds; rolled back to 2.0 after that, it holds again."""
    approved = decision("p1", "2.0", path="type.body")  # approves the template's own value, so only decisions count
    back = decision("rollback", "3.0", path="*", outcome="rolled_back", new_value="1.0")
    assert status(steps.builder_steps(fresh, sample, [], [approved, back], [], None, None))["type"] == "not_started"
    forward = decision("rollback", "4.0", path="*", outcome="rolled_back", new_value="2.0")
    assert status(steps.builder_steps(fresh, sample, [], [approved, back, forward], [], None, None))["type"] == "approved"
    rejected = decision("p2", "4.0", path="type.body", outcome="rejected")
    assert status(steps.builder_steps(fresh, sample, [], [rejected], [], None, None))["type"] == "not_started"


def test_rivals_needs_a_rival_record(fresh, sample):
    swap = [{"op": "replace", "path": "competitors", "value": [{"name": "Northlight", "lead_color": "#1D3F8F"}]}]
    core = fresh.model_copy(update={"competitors": CHANGES.validate_python(swap)[0].value})
    without = steps.builder_steps(core, sample, [], [decision("p1", "1.1", swap)], [], None, None)
    assert status(without)["rivals"] == "not_started" and without.steps[1].note
    assert status(steps.builder_steps(core, sample, [], [decision("p1", "1.1", swap)], [RIVAL], None, None))["rivals"] == "approved"
    assert status(steps.builder_steps(fresh, sample, [], [], [RIVAL], None, None))["rivals"] == "not_started"


def test_logo_and_patterns_come_from_their_records(fresh, sample):
    partial = LOGO.model_copy(update={"versions": LOGO.versions[:1], "clear_space": None})
    found = steps.builder_steps(fresh, sample, [], [], [], partial, Patterns(schema_version=1, version="1.0", patterns=[]))
    by = {s.step: s for s in found.steps}
    assert by["logo"].status == "not_started" and "one-color" in by["logo"].note and "clear space" in by["logo"].note
    assert by["patterns"].status == "not_started"
    found = steps.builder_steps(fresh, sample, [], [], [], LOGO, Patterns(schema_version=1, version="1.0", patterns=[PATTERN]))
    assert status(found)["logo"] == "approved" and status(found)["patterns"] == "approved"
    assert status(found)["book"] == "not_started"


def test_the_book_is_ready_when_every_step_before_it_is(fresh, sample):
    decisions = [decision("p1", "2.0", path="strategy.audience"),
                 decision("p2", "3.0", [{"op": "replace", "path": "competitors", "value": []}]),
                 decision("p3", "4.0", [{"op": "set", "path": "name", "value": "Acme"}]),
                 decision("p4", "4.1", path="voice.tone"), decision("p5", "5.0", path="colors.lead"),
                 decision("p6", "5.1", path="type.body"), decision("p7", "5.2", path="art.medium")]
    found = steps.builder_steps(fresh, sample, [], decisions, [RIVAL], LOGO,
                                Patterns(schema_version=1, version="1.0", patterns=[PATTERN]))
    assert set(status(found).values()) == {"approved"} and found.next is None
    found = steps.builder_steps(fresh, sample, [], decisions[:-1], [RIVAL], LOGO,
                                Patterns(schema_version=1, version="1.0", patterns=[PATTERN]))
    assert status(found)["book"] == "not_started" and found.next == "art"
