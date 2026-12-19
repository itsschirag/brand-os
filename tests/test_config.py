"""Company settings (lane B): brandos.toml, company rule folders, company.yaml, and how every check obeys them.

FR-P0-03, FR-P0-04, FR-P0-05, BR-P0-02, BR-P0-03, ADR-005. Every company here is a temp folder: no real brand is read
or written. The company root is given explicitly (Store(company=...)), so these tests do not depend on discovery.
"""
import ast
import inspect
import os
import time
import re
from pathlib import Path

import pytest
import yaml

from brandos import checks, config
from brandos.checks import check_core, check_design, check_pattern
from brandos.models import Config, Core, DesignPair, Patterns
from brandos.review import review
from brandos.store import BrandError, Store
from brandos.studio.engine import Studio
from brandos.studio.models import Palette, Submission

PROJECT = Path(__file__).resolve().parent.parent
ROLES = ("founder", "creative-director", "brand-manager", "designer", "agency", "ai-agent")


@pytest.fixture(autouse=True)
def hermetic(monkeypatch, tmp_path_factory):
    """No BRANDOS_* settings from the shell, an empty current folder, and a cold brandos.toml cache."""
    for name in ("BRANDOS_HOME", "BRANDOS_BRANDS", "BRANDOS_PROJECT", "BRANDOS_CLI", "BRANDOS_CONFIG"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path_factory.mktemp("cwd"))
    config._cache.clear()


@pytest.fixture
def root(tmp_path):
    """A company repo holding one brand, acme, with the test core's values."""
    company = tmp_path / "acme-brand"
    (company / ".git").mkdir(parents=True)
    data = yaml.safe_load((PROJECT / "tests/core.yaml").read_text(encoding="utf-8"))
    data.update(id="acme", name="Acme")
    (company / "brands/acme").mkdir(parents=True)
    (company / "brands/acme/core.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return company


def settings(root: Path, text: str) -> Path:
    path = root / "brandos.toml"
    path.write_text(text, encoding="utf-8")
    return path


def people(root: Path, entries: list[dict], name: str = "Acme") -> Path:
    path = root / "company.yaml"
    path.write_text(yaml.safe_dump({"schema_version": 1, "name": name, "people": entries}), encoding="utf-8")
    return path


def company_rule(rule_id: str) -> dict:
    return {"id": rule_id, "level": "advisory", "judge": "human", "stages": ["express"], "engines": ["brand"],
            "rule": "Name the product in the first line.", "check": "Is the product named in the first line?",
            "evidence": "house_rule", "informed_by": "Acme brand team"}


@pytest.fixture
def core() -> Core:
    return Core.model_validate(yaml.safe_load((PROJECT / "tests/core.yaml").read_text(encoding="utf-8")))


# --- FR-P0-03: brandos.toml --------------------------------------------------------------------------------

def test_no_root_or_no_file_is_todays_defaults(root):
    assert config.load_config(None) == Config()
    assert config.load_config(root) == Config()  # a company root without brandos.toml
    assert Store(company=root).config == Config()


def test_settings_are_read_from_brandos_toml(root):
    settings(root, '[rules]\noff = ["open-color-space"]\n[thresholds]\nrival_distance = 2.5\n'
                   '[thresholds.contrast]\ntext = 7\n')
    c = Store(company=root).config
    assert c.rules.off == ["open-color-space"]
    assert c.thresholds.rival_distance == 2.5 and c.thresholds.contrast.text == 7.0
    assert c.thresholds.contrast.ui == 3.0  # keys left out keep today's value


def test_bad_toml_names_the_file_and_the_line(root):
    path = settings(root, '[rules]\noff = [open-color-space]\n')
    with pytest.raises(BrandError, match="not valid TOML") as e:
        config.load_config(root)
    assert str(path.resolve()) in str(e.value) and "line 2" in str(e.value)


@pytest.mark.parametrize(("text", "key", "hint"), [
    ('[rules]\ndisabled = ["x"]\n', "unknown key 'rules.disabled'", "allowed: off, folders"),
    ('[thresholds.contrast]\nbody = 4.5\n', "unknown key 'thresholds.contrast.body'", "allowed: text, large_text, ui"),
    ('colour = "green"\n', "unknown key 'colour'", "allowed: schema_version, rules, thresholds, reviewer"),
    ('[thresholds]\ncvd_distance = "far"\n', "thresholds.cvd_distance:", "valid number"),
    ('[reviewer]\nai = "claude"\n', "reviewer.ai:", "'none'"),
    ('schema_version = 2\n', "schema_version:", "1"),
    # strict: no coercion, so true never reads as 1.0 (switching contrast errors off) and "7" is not 7.0
    ('[thresholds.contrast]\ntext = true\n', "thresholds.contrast.text:", "true or false is not allowed"),
    ('[thresholds.contrast]\ntext = "7"\n', "thresholds.contrast.text:", "valid number"),
    ('schema_version = true\n', "schema_version:", "true or false is not allowed"),
    ('[thresholds]\ncvd_distance = nan\n', "thresholds.cvd_distance:", "must be a finite number, not nan"),
    ('[thresholds.contrast]\nui = inf\n', "thresholds.contrast.ui:", "must be a finite number, not inf"),
    # CEO decision (ADR-005): contrast may be raised, never set below WCAG 2.2 AA; distances greater than 0
    ('[thresholds.contrast]\ntext = 4.4\n', "thresholds.contrast.text is 4.4", "not set below the WCAG 2.2 AA minimum 4.5"),
    ('[thresholds.contrast]\ntext = 0.5\n', "thresholds.contrast.text is 0.5", "minimum 4.5"),
    ('[thresholds.contrast]\nlarge_text = 2.9\n', "thresholds.contrast.large_text is 2.9", "minimum 3.0"),
    ('[thresholds.contrast]\nui = 1\n', "thresholds.contrast.ui is 1", "minimum 3.0"),
    ('[thresholds]\ncvd_distance = 0\n', "thresholds.cvd_distance is 0", "must be greater than 0"),
    ('[thresholds]\nrival_distance = -1.5\n', "thresholds.rival_distance is -1.5", "must be greater than 0"),
])
def test_unknown_or_bad_keys_name_the_file_and_the_key(root, text, key, hint):
    path = settings(root, text)
    with pytest.raises(BrandError) as e:
        Store(company=root).config
    assert str(path.resolve()) in str(e.value) and key in str(e.value) and hint in str(e.value)


def test_values_at_the_policy_limits_are_accepted(root):
    settings(root, "[thresholds]\ncvd_distance = 0.1\nrival_distance = 100\n"
                   "[thresholds.contrast]\ntext = 4.5\nlarge_text = 3\nui = 21\n")
    t = config.load_config(root).thresholds
    assert (t.contrast.text, t.contrast.large_text, t.contrast.ui, t.cvd_distance) == (4.5, 3.0, 21.0, 0.1)


def test_an_unknown_rule_id_in_off_is_an_error_naming_it(root):
    path = settings(root, '[rules]\noff = ["readable-contrast", "no-such-rule"]\n')
    with pytest.raises(BrandError, match="rules.off names unknown rule ids: no-such-rule$") as e:
        Store(company=root).rules()
    assert str(e.value).startswith(f"{path.resolve()}: ")


def test_a_switched_off_rule_is_not_offered(root):
    everything = {r.id for r in Store(company=root).rules()}
    settings(root, '[rules]\noff = ["readable-contrast"]\n')
    assert {r.id for r in Store(company=root).rules()} == everything - {"readable-contrast"}


def test_the_cached_settings_cannot_be_changed_by_a_caller(root):
    settings(root, '[rules]\noff = ["open-color-space"]\n')
    config.load_config(root).rules.off.append("readable-contrast")    # the read that fills the cache
    config.load_config(root).rules.off.append("not-color-alone")      # a cache hit
    config.load_config(root).thresholds.contrast.text = 21.0          # another cache hit
    again = config.load_config(root)
    assert again.rules.off == ["open-color-space"] and again.thresholds.contrast.text == 4.5


def test_an_edited_brandos_toml_is_read_again(root):
    settings(root, '[rules]\noff = []\n')
    assert config.load_config(root).rules.off == []
    settings(root, '[rules]\noff = ["open-color-space"]\n')
    assert config.load_config(root).rules.off == ["open-color-space"]
    (root / "brandos.toml").unlink()
    assert config.load_config(root) == Config()


def test_a_same_size_rewrite_with_the_old_mtime_is_read_again(root):
    """The cache stamp holds ctime: restoring mtime with os.utime after an in-place rewrite still changes ctime."""
    path = settings(root, '[rules]\noff = ["open-color-space"]\n')
    assert config.load_config(root).rules.off == ["open-color-space"]
    before = path.stat()
    with path.open("r+", encoding="utf-8") as f:  # in place: same inode
        f.write('[rules]\noff = ["not-color-alone"] \n')
    for _ in range(100):  # ctime moves on with every utime; wait out a coarse clock tick if needed
        os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
        if path.stat().st_ctime_ns != before.st_ctime_ns:
            break
        time.sleep(0.01)
    after = path.stat()
    assert (after.st_size, after.st_mtime_ns, after.st_ino) == (before.st_size, before.st_mtime_ns, before.st_ino)
    assert config.load_config(root).rules.off == ["not-color-alone"]


def test_brandos_toml_is_read_once_per_review(root, monkeypatch):
    """ADR-005: Store.config is used several times per review(); the file is parsed once, cached by its stamp."""
    reads = []
    real = config._read_toml
    monkeypatch.setattr(config, "_read_toml", lambda path: reads.append(path) or real(path))
    loads = []
    real_load = config.load_config
    monkeypatch.setattr(config, "load_config", lambda r: loads.append(r) or real_load(r))
    settings(root, '[rules]\noff = ["open-color-space"]\n')
    store = Store(company=root)

    review(store, "acme", colors=["#123456"], pairs=[DesignPair(foreground="#B3261E", background="#FAF6EE")])
    assert len(reads) == 1 and len(loads) == 1  # one review() asks config.py once (Store.pinned); one disk read
    review(store, "acme", colors=["#123456"])
    assert len(reads) == 1
    settings(root, '[rules]\noff = ["open-color-space", "not-color-alone"]\n')
    review(store, "acme", colors=["#123456"])
    assert len(reads) == 2


# --- FR-P0-04: company rule folders ------------------------------------------------------------------------

def test_a_company_rule_loads_beside_the_built_in_ones(root):
    (root / "rules").mkdir()
    (root / "rules/acme.yaml").write_text(yaml.safe_dump([company_rule("name-the-product")]), encoding="utf-8")
    settings(root, '[rules]\nfolders = ["rules"]\n')
    rules = {r.id: r for r in Store(company=root).rules()}
    assert rules["name-the-product"].informed_by == "Acme brand team"
    assert "readable-contrast" in rules


def test_a_company_rule_can_be_switched_off(root):
    (root / "rules").mkdir()
    (root / "rules/acme.yaml").write_text(yaml.safe_dump([company_rule("name-the-product")]), encoding="utf-8")
    settings(root, '[rules]\nfolders = ["rules"]\noff = ["name-the-product"]\n')
    assert "name-the-product" not in {r.id for r in Store(company=root).rules()}


def test_a_clash_with_a_built_in_rule_names_both_files(root):
    (root / "house").mkdir()
    (root / "house/acme.yaml").write_text(yaml.safe_dump([company_rule("readable-contrast")]), encoding="utf-8")
    settings(root, '[rules]\nfolders = ["house"]\n')
    with pytest.raises(BrandError, match=r"'readable-contrast' is used twice: in rules/design.yaml \(built-in\) and .*house/acme.yaml"):
        Store(company=root).rules()


def test_rule_folders_outside_the_root_are_refused(root, tmp_path):
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (outside / "x.yaml").write_text(yaml.safe_dump([company_rule("from-outside")]), encoding="utf-8")
    (root / "linked").symlink_to(outside, target_is_directory=True)
    for folder in ("../elsewhere", str(outside), "linked"):
        settings(root, f'[rules]\nfolders = ["{folder}"]\n')
        with pytest.raises(BrandError, match=r"brandos.toml: rules.folders: '.*' is outside the company root"):
            Store(company=root).rules()


def test_a_rule_file_linked_from_outside_the_root_is_refused(root, tmp_path):
    (tmp_path / "x.yaml").write_text(yaml.safe_dump([company_rule("from-outside")]), encoding="utf-8")
    (root / "rules").mkdir()
    (root / "rules/x.yaml").symlink_to(tmp_path / "x.yaml")
    settings(root, '[rules]\nfolders = ["rules"]\n')
    with pytest.raises(BrandError, match="'rules/x.yaml' links outside the company root"):
        Store(company=root).rules()


@pytest.mark.parametrize(("folder", "problem"), [("missing", "is not a folder"), (".", "is the company root itself")])
def test_a_missing_folder_or_the_root_itself_is_refused(root, folder, problem):
    settings(root, f'[rules]\nfolders = ["{folder}"]\n')
    with pytest.raises(BrandError, match=f"rules.folders: '{re.escape(folder)}' {problem}"):
        Store(company=root).rules()


# --- thresholds reach every check (FR-P0-03, BR-P0-02) ----------------------------------------------------

def test_default_settings_give_todays_messages(core):
    """BR-P0-03: the threshold in a message prints exactly as before (4.5, not 4.50 or 4)."""
    found = check_design(core, {}, [], [DesignPair(foreground="#E8A33D", background="#FAF6EE")], [])
    assert [f.message for f in found] == ["#E8A33D on #FAF6EE: contrast 2.00:1, needs 4.5:1 for text"]
    assert check_design(core, {}, [], [DesignPair(foreground="#E8A33D", background="#FAF6EE")], [], Config()) == found


def test_a_raised_contrast_threshold_turns_a_passing_pair_into_an_error(root, core):
    pair = DesignPair(foreground="#B3261E", background="#FAF6EE")  # alert on paper: 6.06:1, passes 4.5:1 and fails 7:1
    assert not [f for f in check_core(core) if f.rule == "readable-contrast"]
    assert check_design(core, {}, [], [pair], []) == []

    settings(root, "[thresholds.contrast]\ntext = 7.0\n")
    strict = Store(company=root).config
    core_errors = [f for f in check_core(core, strict) if f.rule == "readable-contrast"]
    assert [f.message for f in core_errors] == ["alert on paper: contrast 6.06:1, needs 7.0:1 for text"]
    assert core_errors[0].severity == "error"
    design = check_design(core, {}, [], [pair], [], strict)
    assert [(f.severity, f.message) for f in design] == [("error", "#B3261E on #FAF6EE: contrast 6.06:1, needs 7.0:1 for text")]


def test_the_cvd_and_rival_distances_come_from_the_settings(core):
    loose = Config.model_validate({"thresholds": {"cvd_distance": 0.01, "rival_distance": 0.01}})
    strict = Config.model_validate({"thresholds": {"cvd_distance": 100, "rival_distance": 100}})
    assert not {f.rule for f in check_core(core, loose)} & {"not-color-alone", "open-color-space"}
    rules = [f.rule for f in check_core(core, strict)]
    assert rules.count("open-color-space") == len(core.competitors) and "not-color-alone" in rules


def studio_flags(store: Store, colors: dict[str, tuple[str, str]], pairs: list[tuple[str, str]]) -> list[str]:
    palette = Palette.model_validate({"colors": {k: {"value": v, "role": r} for k, (v, r) in colors.items()},
                                      "pairs": [{"foreground": f, "background": b} for f, b in pairs]})
    return Studio(store)._palette_flags(Submission(sections={"summary": "A palette"}, palette=palette))


def test_the_studio_palette_flags_use_the_company_thresholds(root):
    colors = {"lead": ("#B3261E", "lead"), "paper": ("#FAF6EE", "neutral")}
    assert studio_flags(Store(company=root), colors, [("lead", "paper")]) == []
    settings(root, "[thresholds.contrast]\ntext = 7.0\n")
    assert studio_flags(Store(company=root), colors, [("lead", "paper")]) == [
        "accessibility: lead on paper has contrast 6.06:1, needs 7.0:1 (readable-contrast)"]


def test_the_studio_palette_flags_use_the_company_cvd_distance(root):
    """Closest per pair over every vision type: lead/alert 6.4 (under today's 8), alert/glow 26.3, lead/glow 29.6."""
    colors = {"lead": ("#1F5C4A", "lead"), "alert": ("#B3261E", "functional"), "glow": ("#E8A33D", "support"),
              "paper": ("#FAF6EE", "neutral")}
    alike = "(not-color-alone)"
    flagged = lambda: sorted(f.split(": ")[1].split(" look")[0] for f in studio_flags(Store(company=root), colors,
                                                                                       [("lead", "paper")]) if alike in f)
    assert flagged() == ["lead and alert"]
    settings(root, "[thresholds]\ncvd_distance = 6.0\n")
    assert flagged() == []
    settings(root, "[thresholds]\ncvd_distance = 30.0\n")
    assert flagged() == ["alert and glow", "lead and alert", "lead and glow"]


# --- negative space: every rule a check can cite can be switched off ---------------------------------------

def _cited_by_checks() -> set[str]:
    """Rule ids in every Finding(rule="...") that checks.py builds, read from its source rather than listed here."""
    tree = ast.parse(inspect.getsource(checks))
    return {k.value.value for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "Finding"
            for k in n.keywords if k.arg == "rule" and isinstance(k.value, ast.Constant)}


def _cited_by_studio() -> set[str]:
    """Rule ids the studio's palette flags cite, as '(rule-id)' at the end of a flag."""
    return set(re.findall(r"\(([a-z][a-z0-9-]*)\)\"", inspect.getsource(Studio._palette_flags)))


CITED = sorted(_cited_by_checks() | _cited_by_studio())


def provoke_everything(core: Core, store: Store, cfg: Config | None) -> tuple[set[str], list[str]]:
    """Every check run on input that breaks every rule it knows; returns the rule ids cited and the studio flags."""
    data = core.model_dump()
    data["colors"]["amber"] = {"value": "#E8A33E", "role": "support", "status": "flexible", "reason": "Near glow"}
    data["pairs"].append({"foreground": "glow", "background": "paper", "use": "text"})
    data["competitors"].append({"name": "Rival D", "lead_color": "#1F5C4B"})
    bad = Core.model_validate(data)
    pattern = Patterns.model_validate(yaml.safe_load((PROJECT / "brands/sample/patterns.yaml").read_text(encoding="utf-8"))).patterns[0]
    pairs = [DesignPair(foreground="#E8A33D", background="#FAF6EE")]
    colors, fonts = ["#123456", "#B3261E"], ["Comic Sans", "Inter"]
    findings = (check_core(bad, cfg) + check_design(bad, {}, colors, pairs, fonts, cfg)
                + check_pattern(bad, pattern, colors, pairs, fonts, "1x1", cfg))
    flags = studio_flags(store, {"glow": ("#E8A33D", "lead"), "amber": ("#E8A33E", "support"), "paper": ("#FAF6EE", "neutral")},
                         [("glow", "paper")])
    return {f.rule for f in findings}, flags


def test_every_cited_rule_is_provoked_by_default(root, core):
    """Without this, switching a rule off below would prove nothing: each rule must fire before it is switched off."""
    cited, flags = provoke_everything(core, Store(company=root), None)
    assert cited == _cited_by_checks()
    assert {r for r in _cited_by_studio() if any(f.endswith(f"({r})") for f in flags)} == _cited_by_studio()


@pytest.mark.parametrize("rule_id", CITED)
def test_a_switched_off_rule_is_cited_nowhere(root, core, rule_id):
    settings(root, f'[rules]\noff = ["{rule_id}"]\n')
    store = Store(company=root)
    cited, flags = provoke_everything(core, store, store.config)
    assert rule_id not in cited and not [f for f in flags if f"({rule_id})" in f]
    others, _ = provoke_everything(core, Store(company=root), Config())
    assert cited == others - {rule_id}  # only that rule is dropped


def test_review_cites_no_switched_off_rule(root):
    """The spec's acceptance example: with a rule off, no finding in a review cites it."""
    store = Store(company=root)
    pair = DesignPair(foreground="#E8A33D", background="#FAF6EE")
    before = {f["rule"] for f in review(store, "acme", colors=["#123456"], pairs=[pair])["code_findings"]}
    assert before == {"use-approved-values", "readable-contrast"}
    settings(root, '[rules]\noff = ["use-approved-values"]\n')
    result = review(store, "acme", colors=["#123456"], pairs=[pair])
    assert {f["rule"] for f in result["code_findings"]} == {"readable-contrast"}
    assert "use-approved-values" not in {r["id"] for r in result["judge_now"]}


# --- FR-P0-05: company.yaml ---------------------------------------------------------------------------------

def test_no_company_yaml_is_none(root):
    assert config.load_company(None, []) is None
    assert Store(company=root).company() is None


def test_people_and_roles_load(root):
    people(root, [{"id": "ana", "name": "Ana", "role": "founder"},
                  {"id": "priya", "name": "Priya", "role": "designer", "type": "freelance", "brands": ["acme"]},
                  {"id": "bot", "name": "Review bot", "role": "ai-agent", "projects": ["spring-2027"]}])
    company = Store(company=root).company()
    assert company.name == "Acme"
    assert [(p.id, p.role, p.type) for p in company.people] == [("ana", "founder", None), ("priya", "designer", "freelance"),
                                                                ("bot", "ai-agent", None)]


@pytest.mark.parametrize("role", ROLES)
def test_every_listed_role_is_accepted(root, role):
    people(root, [{"id": "ana", "name": "Ana", "role": role}])
    assert Store(company=root).company().people[0].role == role


def test_an_unknown_role_names_the_person_and_the_allowed_roles(root):
    path = people(root, [{"id": "ana", "name": "Ana", "role": "founder"}, {"id": "bo", "name": "Bo", "role": "boss"}])
    with pytest.raises(BrandError) as e:
        Store(company=root).company()
    message = str(e.value)
    assert str(path) in message and "people 2 (bo).role" in message
    assert all(f"'{r}'" in message for r in ROLES)


def test_an_unknown_brand_id_is_named(root):
    path = people(root, [{"id": "ana", "name": "Ana", "role": "designer", "brands": ["acme", "acme-pets"]}])
    with pytest.raises(BrandError) as e:
        Store(company=root).company()
    assert str(path) in str(e.value) and "people 'ana'.brands names unknown brands: acme-pets; brands here: acme" in str(e.value)


def test_a_duplicate_person_id_is_named(root):
    path = people(root, [{"id": "ana", "name": "Ana", "role": "founder"}, {"id": "ana", "name": "Ana B", "role": "designer"}])
    with pytest.raises(BrandError, match="people has the id 'ana' twice") as e:
        Store(company=root).company()
    assert str(path) in str(e.value)


@pytest.mark.parametrize(("entry", "expected"), [
    ({"id": "ana", "name": "Ana", "role": "founder", "email": "a@b.c"}, "unknown key 'people 1 (ana).email' (allowed: id, name, role"),
    ({"id": "ana", "name": "Ana", "role": "founder", "type": "contractor"}, "people 1 (ana).type:"),
    ({"id": "Ana Smith", "name": "Ana", "role": "founder"}, "people 1 (Ana Smith).id:"),
])
def test_bad_person_fields_name_the_person_and_the_key(root, entry, expected):
    path = people(root, [entry])
    with pytest.raises(BrandError) as e:
        Store(company=root).company()
    assert str(path) in str(e.value) and expected in str(e.value)


@pytest.mark.parametrize(("text", "expected"), [
    ("- just a list\n", "must be a mapping"),
    ("name: Acme\npeople: []\n", "schema_version: Field required"),
    ("schema_version: 1\nname: Acme\nname: Other\n", "duplicate"),
])
def test_a_malformed_company_yaml_names_the_file(root, text, expected):
    (root / "company.yaml").write_text(text, encoding="utf-8")
    with pytest.raises(BrandError, match=expected) as e:
        Store(company=root).company()
    assert str(root / "company.yaml") in str(e.value)

