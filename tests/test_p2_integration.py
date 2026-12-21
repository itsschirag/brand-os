"""What a project sees is computed once in meaning, twice in code (FR-P2-03, ADR-019, ADR-021): review._sourced
(lane C, what a review offers) and Store._sourced_patterns (lane A, what a submission and a decision record as the
pattern's source). These tests hold the two to the same list, ids, sources and holders included, for a sample-style
main brand and a sub-brand that adds its own pattern, each with a project that adds patterns, so the two cannot
drift. They also refuse the same things.
"""
import shutil
from pathlib import Path

import pytest
import yaml

import brandos.store as st
from brandos import scaffold
from brandos.builder import starter
from brandos.models import Patterns, Project
from brandos.review import _sourced
from brandos.store import BrandError, Store

PROJECT = Path(__file__).resolve().parent.parent
PEOPLE = [{"id": "chirag", "name": "Chirag", "role": "founder"},
          {"id": "priya", "name": "Priya", "role": "designer", "type": "in-house"}]
OFF_RULE = "open-color-space"   # a built-in rule a company may switch off; a pattern may still name it


@pytest.fixture
def company(tmp_path, monkeypatch) -> tuple[Path, Store]:
    """A temp company from `brandos init acme` (the sample template) with the starter patterns, and a sub-brand
    `kids` with one pattern of its own. Program data is a temp copy, so nothing is read from or written to the repo's
    brands/."""
    home = tmp_path / "program"
    for folder in ("rules", "art", "studio", "builder"):
        shutil.copytree(PROJECT / folder, home / folder, ignore=shutil.ignore_patterns("__pycache__", "*.py"))
    shutil.copytree(PROJECT / "brands" / "sample", home / "brands" / "sample")
    for name in ("BRANDOS_BRANDS", "BRANDOS_PROJECT", "BRANDOS_CLI", "BRANDOS_CONFIG", "BRANDOS_AS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("BRANDOS_HOME", str(home))
    monkeypatch.setattr(st, "ROOT", home)
    monkeypatch.setattr(Store.__init__, "__defaults__", (home, None, None))
    root = tmp_path / "acme-brand"
    (root / ".git").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    scaffold.init(root, "acme", "Acme")
    (root / "company.yaml").write_text(yaml.safe_dump({"schema_version": 1, "name": "Acme", "people": PEOPLE}), encoding="utf-8")
    store = Store(company=root)
    store.start_patterns("acme", starter.starter_patterns(store.core("acme")))
    scaffold.new_brand(store, "kids", "Acme Kids", "acme")
    _write_patterns(root / "brands/kids/patterns.yaml", store, ["kids-post"])   # a person writes a sub-brand's patterns
    for brand in ("acme", "kids"):
        store.new_project(brand, Project(schema_version=1, id="spring", name="Spring", lead="chirag", team=["priya"],
                                         version=1), "chirag", "chirag", "Spring launch")
    return root, store


def _write_patterns(path: Path, store: Store, ids: list[str], rules: list[str] | None = None) -> None:
    """A patterns.yaml as a person writes it: copies of the brand's first starter pattern under new ids."""
    social = starter.starter_patterns(store.core("acme")).patterns[0]
    update = {} if rules is None else {"rules": rules}
    patterns = Patterns(schema_version=1, version="0.1",
                        patterns=[social.model_copy(update={"id": i, "name": i, **update}) for i in ids])
    path.write_text(yaml.safe_dump(patterns.model_dump()), encoding="utf-8")


def _project_patterns(root: Path, store: Store, brand: str, ids: list[str], rules: list[str] | None = None) -> None:
    _write_patterns(root / f"brands/{brand}/projects/spring/patterns.yaml", store, ids, rules)


def _both(store: Store, brand: str, project: str = "spring"):
    """What review() offers inside the project and what the store records, side by side."""
    with store.pinned():   # as review() calls it
        offered = _sourced(store, brand, store.core(brand), store.patterns(brand), project)
    return offered, store._sourced_patterns(brand, project)


def _shape(sourced) -> list[tuple[str, str, str]]:
    return [(s.pattern.id, s.source, s.holder) for s in sourced]


def _starter_ids(store: Store) -> list[str]:
    return [p.id for p in store.patterns("acme").patterns]


@pytest.mark.parametrize("brand", ["acme", "kids"])
def test_a_project_without_its_own_patterns_sees_the_same_brand_chain_both_ways(company, brand):
    _, store = company
    offered, recorded = _both(store, brand)
    starters = [(i, "brand", "acme") for i in _starter_ids(store)]
    expected = starters if brand == "acme" else [("kids-post", "brand", "kids"), *starters]   # child first
    assert _shape(offered) == _shape(recorded) == expected
    assert offered == recorded


@pytest.mark.parametrize("brand", ["acme", "kids"])
def test_project_patterns_come_last_with_the_project_as_holder_both_ways(company, brand):
    root, store = company
    _project_patterns(root, store, brand, ["spring-post", "spring-story"])
    offered, recorded = _both(store, brand)
    assert _shape(offered) == _shape(recorded)
    assert _shape(offered)[-2:] == [("spring-post", "project", "spring"), ("spring-story", "project", "spring")]
    assert offered == recorded   # the patterns themselves, not only their ids


def test_a_project_pattern_naming_a_rule_that_is_off_is_accepted_both_ways(company):
    """review adds config.rules.off to the switched-on rules; the store reads every rule. Both must accept."""
    root, store = company
    toml = root / "brandos.toml"
    toml.write_text(toml.read_text(encoding="utf-8").replace("off = []", f'off = ["{OFF_RULE}"]'), encoding="utf-8")
    assert OFF_RULE not in {r.id for r in store.rules()}
    _project_patterns(root, store, "kids", ["spring-post"], rules=[OFF_RULE])
    offered, recorded = _both(store, "kids")
    assert offered == recorded and offered[-1].pattern.rules == [OFF_RULE]


@pytest.mark.parametrize(("ids", "rules", "why"), [
    (["social-post"], None, "has the id of a pattern in brand 'acme'"),      # a parent's pattern, seen from kids
    (["kids-post"], None, "has the id of a pattern in brand 'kids'"),
    (["spring-post", "spring-post"], None, "has the id of a pattern in this project"),
    (["spring-post"], ["no-such-rule"], "rules not in the brand: no-such-rule"),
])
def test_both_refuse_the_same_project_patterns_with_the_same_reason(company, ids, rules, why):
    root, store = company
    _project_patterns(root, store, "kids", ids, rules)
    with pytest.raises(BrandError, match=why) as offered:
        _both(store, "kids")
    with pytest.raises(BrandError) as recorded:
        store._sourced_patterns("kids", "spring")
    assert str(offered.value) == str(recorded.value)
