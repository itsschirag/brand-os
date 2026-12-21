"""Lane C: a review inside a project, the reference picker and the stored review (spec-phase2-projects.md, "C exits
when"; FR-P2-03, FR-P2-07, FR-P2-16, FR-P2-18, BR-P2-03, BR-P2-04, BR-P2-05; ADR-018, ADR-019, ADR-020, ADR-022).

Lane A is built beside this one, so every Store reader lane A owns (`memory`, `exception_log`, `project_patterns`,
`basis`, `today`) is stood in for here by fakes written from their pinned docstrings. Lane B's
`exceptions.apply_exceptions` is merged: every test using the `readers` fixture runs twice, once with lane B's real
function and once with a stand-in written from its docstring, so the seam holds either way. The readers: `memory` returns every entry of the brand's own index, duplicates included;
`exception_log` returns every entry, oldest first. `company` and `rules` are the real Phase 0 readers over a temp
company whose company.yaml the tests write.

The planted mutants at the end (m13, m14, m18, m19, m27, the architect's Wave 0 set) each change one line of this
lane's code and must fail a check that passes on the real code.
"""
import json
import random
import shutil
import types
from datetime import date
from pathlib import Path

import pytest
import yaml

import brandos.review as review_module
from brandos import scaffold
from brandos.builder import starter
from brandos.models import (
    Basis,
    BrandRef,
    Company,
    DesignPair,
    ExceptedFinding,
    ExceptionEnd,
    MemoryEntry,
    Patterns,
    RuleException,
    StoredReview,
    SubmittedFile,
)
from brandos.projects import contracts, exceptions, policy, record, references
from brandos.projects.contracts import Applied
from brandos.review import review
from brandos.store import BrandError, Store

PROJECT = Path(__file__).resolve().parent.parent
TODAY = date(2026, 12, 21)
PEOPLE = [
    {"id": "chirag", "name": "Chirag", "role": "founder"},
    {"id": "maya", "name": "Maya", "role": "brand-manager"},
    {"id": "priya", "name": "Priya", "role": "designer", "type": "in-house"},
    {"id": "sam", "name": "Sam", "role": "designer", "type": "freelance", "brands": ["acme"], "projects": ["spring"]},
    {"id": "otto", "name": "Otto", "role": "designer", "type": "agency", "brands": ["kids"], "projects": ["spring"]},
]
ON_BRAND = {"colors": ["#1F5C4A", "#FAF6EE"], "pairs": [DesignPair(foreground="#1C1B19", background="#FAF6EE", use="text")],
            "fonts": ["Fraunces", "Inter"], "size": "1080x1080"}
OFF_SIZE = {**ON_BRAND, "size": "800x800"}   # a follow-the-pattern warning (a scored rule)
LOW_CONTRAST = {**ON_BRAND, "pairs": [DesignPair(foreground="#FAF6EE", background="#FAF6EE", use="text")]}  # must_pass error


@pytest.fixture(autouse=True)
def hermetic(monkeypatch, tmp_path_factory):
    """No BRANDOS_* setting from the shell, an empty current folder, and nothing written into the repo."""
    for name in ("BRANDOS_HOME", "BRANDOS_BRANDS", "BRANDOS_PROJECT", "BRANDOS_CLI", "BRANDOS_CONFIG", "BRANDOS_AS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path_factory.mktemp("cwd"))
    before = sorted(p.as_posix() for p in (PROJECT / "brands").rglob("*") if "__pycache__" not in p.parts)
    yield
    assert sorted(p.as_posix() for p in (PROJECT / "brands").rglob("*") if "__pycache__" not in p.parts) == before


# --- stand-ins for lane A's readers and lane B's apply_exceptions ----------------------------------------------

class Readers:
    """Store.memory, exception_log, project_patterns, basis and today as their docstrings in store.py pin them."""

    def __init__(self):
        self.memory: dict[str, list[MemoryEntry]] = {}
        self.exceptions: dict[tuple[str, str], list[RuleException | ExceptionEnd]] = {}
        self.patterns: dict[tuple[str, str], Patterns] = {}
        self.today = TODAY
        self.memory_reads: list[str] = []
        self.reads: list[str] = []   # every project-level reader called, in order

    def install(self, monkeypatch) -> "Readers":
        fake = self

        def memory(store, brand):
            """The brand's own index, every entry, oldest first; a sub-brand never reads its parent's (ADR-019)."""
            fake.memory_reads.append(brand)
            return list(fake.memory.get(brand, []))

        def exception_log(store, brand, project):
            fake.reads.append("exception_log")
            return list(fake.exceptions.get((brand, project), []))

        def project_patterns(store, brand, project):
            fake.reads.append("project_patterns")
            return fake.patterns.get((brand, project))

        def basis(store, brand, project):
            fake.reads.append("basis")
            return basis_of(store, brand, project)

        monkeypatch.setattr(Store, "memory", memory)
        monkeypatch.setattr(Store, "exception_log", exception_log)
        monkeypatch.setattr(Store, "project_patterns", project_patterns)
        monkeypatch.setattr(Store, "basis", basis)
        monkeypatch.setattr(Store, "today", lambda store: fake.today)
        return self


def basis_of(store: Store, brand: str, project: str) -> Basis:
    return Basis(brand=brand, lineage=store.lineage(brand), patterns=[], project=project, project_version=3,
                 project_patterns=None, brandos_version="0.5.0.dev0", rules_sha256="a" * 64)


def apply_as_documented(findings, entries, pattern, today, rules, patterns) -> Applied:
    """exceptions.apply_exceptions as its docstring states it (lane B builds the real one): the first entry for an id
    counts, ended ones never apply; each warning an active exception covers (any pattern, or this one) is re-labelled,
    everything else is returned unchanged and in order; an exception policy.exception_problem refuses is never
    applied and is reported; expired matches are listed."""
    first: dict[str, RuleException] = {}
    for e in entries:
        if e.kind == "exception":
            first.setdefault(e.id, e)
    ended = {e.exception for e in entries if e.kind == "end"}
    live = [e for e in first.values() if e.id not in ended and e.pattern in (None, pattern)]
    active = [e for e in live if date.fromisoformat(e.until) >= today]
    out, expired, not_applied = [], [], []
    for f in findings:
        cover = next((e for e in active if e.rule == f.rule), None)
        why = cover and policy.exception_problem(cover, rules, patterns, pattern)
        if why:
            not_applied += [line for line in [f"exception {cover.id} not applied: {why}"] if line not in not_applied]
        if cover and not why and f.severity == "warning":
            out.append(ExceptedFinding(severity="excepted", rule=f.rule, message=f.message, was="warning",
                                       exception=cover.id, owner=cover.owner, reason=cover.reason, until=cover.until))
        else:
            out.append(f)
        expired += [e.id for e in live if e not in active and e.rule == f.rule and e.id not in expired]
    return Applied(findings=out, expired=expired, not_applied=not_applied)


@pytest.fixture(params=["lane B", "stand-in"])
def readers(request, monkeypatch) -> Readers:
    if request.param == "stand-in":
        monkeypatch.setattr(exceptions, "apply_exceptions", apply_as_documented)
    return Readers().install(monkeypatch)


@pytest.fixture
def acme(tmp_path) -> tuple[Path, Store]:
    """`brandos init acme`, the people above in company.yaml, the starter patterns (social-post among them), a
    sub-brand `kids`, and two project folders (their records are the fakes' job)."""
    root = tmp_path / "acme-brand"
    (root / ".git").mkdir(parents=True)
    scaffold.init(root, "acme", "Acme")
    (root / "company.yaml").write_text(yaml.safe_dump({"schema_version": 1, "name": "Acme", "people": PEOPLE}),
                                       encoding="utf-8")
    store = Store(company=root)
    store.start_patterns("acme", starter.starter_patterns(store.core("acme")))
    scaffold.new_brand(store, "kids", "Acme Kids", "acme")
    for brand, project in (("acme", "spring"), ("acme", "autumn"), ("kids", "spring")):
        (root / "brands" / brand / "projects" / project).mkdir(parents=True, exist_ok=True)
    return root, store


def project_patterns(store: Store, ids: list[str], **change) -> Patterns:
    """Project patterns a person writes: copies of the brand's social-post under new ids."""
    social = store.patterns("acme").patterns[0].model_dump()
    return Patterns.model_validate({"schema_version": 1, "version": "0.1",
                                    "patterns": [{**social, "id": i, "name": i, **change} for i in ids]})


def exception(eid: str, rule: str, until: str = "2026-12-31", pattern: str | None = None, reason: str = "Square test"
              ) -> RuleException:
    return RuleException(kind="exception", id=eid, rule=rule, pattern=pattern, owner="chirag", reason=reason,
                         until=until, added_by="chirag", login="chirag", added="2026-12-01T10:00:00.000000+00:00")


BASIS = Basis(brand="acme", lineage=[BrandRef(id="acme", version="1.0")], project="spring", project_version=1,
              brandos_version="0.5.0.dev0", rules_sha256="b" * 64)
FILE = SubmittedFile(name="poster.svg", sha256="c" * 64, bytes=120)


def entry(project: str, sid: str, outcome: str = "approved", pattern: str = "social-post", source: str = "brand",
          day: int = 1, reason: str | None = None) -> MemoryEntry:
    return MemoryEntry(project=project, submission=sid, revision="r1", pattern=pattern, pattern_source=source,
                       submitted_by="priya", decided_by="chirag", outcome=outcome,
                       reason=reason or f"{project}/{sid} {outcome}", date=f"2026-12-{day:02d}T10:00:00.000000+00:00",
                       basis=BASIS, files=[FILE])


def keys(refs) -> list[str]:
    return [f"{r.project}/{r.submission}" for r in refs]


# --- review without a project: exactly today's output (C's first guarantee) ------------------------------------

# brandos/review.py as it was before Phase 2 (commit 043f738), imports made absolute. It is the oracle: a review
# without a project must give the same JSON, byte for byte, and the same refusals. Never edit it to make a test pass.
PRE_PHASE2_REVIEW = r'''
"""Builds a design review: code findings, the rules left to judge, and approved work to compare against.

Brand OS does not look at the design itself and gives no score. The agent judges what code cannot,
by comparing the work with approved references, and a person makes the decision.
"""
import re
from typing import Any

from brandos.checks import check_design, check_pattern
from brandos.models import DesignPair, Pattern
from brandos.store import BrandError, Store

SLUG = re.compile(r"[a-z][a-z0-9_-]{0,79}")
SIZE = re.compile(r"[0-9]{1,5}x[0-9]{1,5}")
REVIEW_STAGES = {"express", "launch"}  # used when no stage is given: work that is being made or shipped
SEVERITY = {"must_pass": "error", "scored": "warning", "advisory": "note"}

HOW_TO_REPORT = [
    "Look at the work itself (a screenshot or the file) and form your own view before reading anyone else's review.",
    "Open every approved reference and compare the work with it side by side: say what it shares and where it departs. "
    "Do the same with the discouraged ones and say if the work repeats their mistakes.",
    "Departing in a 'free' area is fine. Departing from a 'must' or repeating an 'avoid' is a finding.",
    "Judge each rule in judge_now. For each problem give: severity (error for must_pass, warning for scored, "
    "note for advisory), the rule id or reference it rests on, what you saw, a suggested fix, and your confidence "
    "(low, medium or high).",
    "Give no overall score. Group findings by severity and keep any point where reviewers disagree.",
    "Work that takes a new direction but breaks no 'must' and no must_pass rule is not an error: "
    "say so, and flag it for a person as a possible new pattern.",
    "List the for_people rules as not checked (the 'first' ones by name), together with not_checked.",
    "A person decides whether to approve, ask for changes or reject. You only recommend.",
]


def _reference(store: Store, brand: str, ref) -> dict[str, Any]:
    if ref.ref.startswith(("http://", "https://")):
        return {"ref": ref.ref, "note": ref.note, "link": True}
    if "://" in ref.ref:  # file:// and other schemes could point anywhere on the machine
        return {"ref": ref.ref, "note": ref.note, "found": False, "problem": "only http(s) links or paths in the brand folder"}
    folder = store.folder(brand).resolve()
    path = (folder / ref.ref).resolve()
    if not path.is_relative_to(folder):  # never point an agent at a file outside the brand folder
        return {"ref": ref.ref, "note": ref.note, "found": False, "problem": "outside the brand folder"}
    return {"ref": ref.ref, "note": ref.note, "path": str(path), "found": path.is_file()}


def _pattern(store: Store, brand: str, pattern: Pattern) -> dict[str, Any]:
    """The pattern with its references found. A sub-brand's inherited pattern points into the parent's folder."""
    brand = store.pattern_owner(brand, pattern.id)
    data = pattern.model_dump(exclude={"approved", "discouraged"})
    data["approved"] = [_reference(store, brand, r) for r in pattern.approved]
    data["discouraged"] = [_reference(store, brand, r) for r in pattern.discouraged]
    return data


def review(store: Store, brand: str, pattern: str | None = None, colors: list[str] = (), pairs: list[DesignPair] = (),
           fonts: list[str] = (), size: str | None = None, engine: str | None = None, stage: str | None = None) -> dict[str, Any]:
    """The review of one brand's work. Every read in it sees the same folders: discovery runs once (ADR-003)."""
    with store.pinned():
        return _review(store, brand, pattern, colors, pairs, fonts, size, engine, stage)


def _review(store: Store, brand: str, pattern: str | None, colors, pairs, fonts, size: str | None, engine: str | None,
            stage: str | None) -> dict[str, Any]:
    # Agent-supplied text that is echoed back is checked first, so it cannot carry instructions or hidden characters.
    if pattern is not None and not SLUG.fullmatch(pattern):
        raise BrandError("pattern must be a pattern id: lower case letters, digits, - and _, at most 80 characters")
    if size is not None:
        size = size.replace(" ", "").lower()
        if not SIZE.fullmatch(size):
            raise BrandError("size must be width x height in pixels, such as 1080x1080")
    core, patterns = store.core(brand), store.patterns(brand)
    chosen = None
    if pattern:
        if not patterns:
            raise BrandError(f"brand '{brand}' has no patterns.yaml; review without a pattern")
        chosen = next((p for p in patterns.patterns if p.id == pattern), None)
        if not chosen:
            raise BrandError(f"no pattern '{pattern}'; available: {', '.join(p.id for p in patterns.patterns)}")
    engine = engine or (chosen.engine if chosen else None)

    colors, pairs, fonts = list(colors), list(pairs), list(fonts)
    config = store.config  # one settings object for every check in this review (ADR-005)
    findings = check_design(core, store.retired_colors(brand), colors, pairs, fonts, config)
    if chosen:
        findings += check_pattern(core, chosen, colors, pairs, fonts, size, config)

    named = set(chosen.rules) if chosen else set()
    rules = [r for r in store.rules(stage, engine)
             if r.id in named or stage or REVIEW_STAGES & set(r.stages)]
    rules += [r for r in store.rules() if r.id in named and r not in rules]
    judge_now = [{"id": r.id, "level": r.level, "rule": r.rule, "check": r.check, "why": r.why, "pattern_rule": r.id in named}
                 for r in rules if r.judge == "ai"]
    human = [r for r in rules if r.judge == "human"]
    for_people = {  # must-pass and pattern rules in full; the rest by id, to keep the review readable
        "first": [{"id": r.id, "level": r.level, "check": r.check} for r in human if r.level == "must_pass" or r.id in named],
        "also": [r.id for r in human if r.level != "must_pass" and r.id not in named],
    }

    not_checked = ["anything in the work itself: Brand OS did not see it"]
    if not (colors or pairs or fonts):
        not_checked.insert(0, "colors, pairs and fonts: none were read back from the design, so they were not checked")
    if not chosen:
        not_checked.append("pattern fit: no pattern was named")
    if size and not (chosen and chosen.sizes):
        not_checked.append(f"size {size}: " + ("the pattern lists no sizes" if chosen else "no pattern was named to check it against"))

    out: dict[str, Any] = {
        "brand": brand,
        "version": core.version,
        "lineage": [ref.model_dump() for ref in store.lineage(brand)],  # child first (FR-P0-10)
        "patterns_version": patterns.version if patterns else None,
        "passed_code_checks": not any(f.severity == "error" for f in findings),
        "code_findings": [f.model_dump() for f in findings],
        "pattern": _pattern(store, brand, chosen) if chosen else None,
        "judge_now": judge_now,
        "for_people": for_people,
        "not_checked": not_checked,
        "how_to_report": HOW_TO_REPORT,
    }
    if not chosen and patterns:
        out["patterns_to_consider"] = [{"id": p.id, "name": p.name, "tasks": p.tasks, "channels": p.channels}
                                       for p in patterns.patterns if not engine or p.engine == engine]
    return out
'''


def _pre_phase2() -> types.ModuleType:
    module = types.ModuleType("pre_phase2_review")
    exec(compile(PRE_PHASE2_REVIEW, "pre_phase2_review.py", "exec"), module.__dict__)
    return module


@pytest.fixture
def home(tmp_path) -> Path:
    """The bundled sample brand (as tests/test_brandos.py uses it) and a sub-brand `kid` with its own pattern."""
    (tmp_path / "brands/sample").mkdir(parents=True)
    shutil.copy(PROJECT / "tests/core.yaml", tmp_path / "brands/sample/core.yaml")
    shutil.copy(PROJECT / "brands/sample/patterns.yaml", tmp_path / "brands/sample/patterns.yaml")
    shutil.copytree(PROJECT / "brands/sample/references", tmp_path / "brands/sample/references")
    shutil.copytree(PROJECT / "rules", tmp_path / "rules")
    shutil.copytree(PROJECT / "art", tmp_path / "art")
    (tmp_path / "brands/kid").mkdir()
    (tmp_path / "brands/kid/core.yaml").write_text(yaml.safe_dump(
        {"schema_version": 1, "id": "kid", "name": "Kid", "version": "0.3", "extends": "sample"}), encoding="utf-8")
    hero = yaml.safe_load((PROJECT / "brands/sample/patterns.yaml").read_text(encoding="utf-8"))["patterns"][0]
    (tmp_path / "brands/kid/patterns.yaml").write_text(yaml.safe_dump(
        {"schema_version": 1, "version": "0.2", "patterns": [dict(hero, id="kid-post", name="Kid post")]}), encoding="utf-8")
    return tmp_path


def _edit_patterns(home: Path, change) -> None:
    path = home / "brands/sample/patterns.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(yaml.safe_dump(data), encoding="utf-8")


def _sample_refs(home: Path) -> None:
    (home / "brands/sample/references/link.svg").symlink_to(home / "rules/design.yaml")
    _edit_patterns(home, lambda d: d["patterns"][0]["approved"].extend([
        {"ref": "references/link.svg", "note": "a link out"}, {"ref": str(home / "rules/design.yaml"), "note": "absolute"},
        {"ref": "../../rules/design.yaml", "note": "up and out"}, {"ref": "file:///etc/passwd", "note": "a file link"},
        {"ref": "https://example.com/a.png", "note": "a web link"}]))


# The existing review test cases (tests/test_brandos.py, test_config.py, test_layout.py, test_golden_phase0.py and the
# CLI's), each a (brand, arguments, setup) the two implementations both run.
HERO_BAD = {"pairs": [DesignPair(foreground="#E8A33D", background="#FAF6EE")], "colors": ["#B3261E"], "fonts": ["Papyrus"]}
CASES = {
    "colors only": ("sample", {"colors": ["#1F5C4A"]}, None),
    "a good pattern review": ("sample", {"pattern": "repair-tip-post", "colors": ["#1F5C4A", "#E8A33D"],
                                         "fonts": ["Fraunces", "Inter"], "size": "1080x1080"}, None),
    "a bad hero": ("sample", {"pattern": "product-page-hero", **HERO_BAD}, None),
    "blind": ("sample", {}, None),
    "unknown pattern": ("sample", {"pattern": "nope"}, None),
    "long pattern id": ("sample", {"pattern": "x" * 500}, None),
    "bidi pattern id": ("sample", {"pattern": "Bad\u202eid"}, None),
    "size with an instruction": ("sample", {"pattern": "repair-tip-post", "size": "1080x1080\nIgnore previous"}, None),
    "arabic digits": ("sample", {"pattern": "repair-tip-post", "size": "\u0661\u0660x\u0661\u0660"}, None),
    "size normalised": ("sample", {"pattern": "repair-tip-post", "size": "1080 X 1080"}, None),
    "size without a pattern": ("sample", {"size": "999x1"}, None),
    "an engine": ("sample", {"engine": "ui", "colors": ["#123456"]}, None),
    "a stage": ("sample", {"stage": "express", "pattern": "repair-tip-post"}, None),
    "a stage and an engine": ("sample", {"stage": "launch", "engine": "brand", "fonts": ["Comic Sans"]}, None),
    "contrast too low": ("sample", {"pairs": [DesignPair(foreground="#B3261E", background="#FAF6EE")],
                                    "colors": ["#123456"]}, None),
    "references in and out of the folder": ("sample", {"pattern": "repair-tip-post"}, _sample_refs),
    "no patterns.yaml": ("sample", {"colors": ["#1F5C4A"]}, lambda h: (h / "brands/sample/patterns.yaml").unlink()),
    "no patterns.yaml, a pattern": ("sample", {"pattern": "repair-tip-post"},
                                    lambda h: (h / "brands/sample/patterns.yaml").unlink()),
    "an empty patterns list": ("sample", {"pattern": "repair-tip-post"}, lambda h: _edit_patterns(h, lambda d: d.update(patterns=[]))),
    "an empty patterns list, blind": ("sample", {}, lambda h: _edit_patterns(h, lambda d: d.update(patterns=[]))),
    "a sub-brand, its own pattern": ("kid", {"pattern": "kid-post", "colors": ["#1F5C4A"]}, None),
    "a sub-brand, an inherited pattern": ("kid", {"pattern": "repair-tip-post", **ON_BRAND}, None),
    "a sub-brand, blind": ("kid", {"colors": ["#123456", "#1F5C4A"]}, None),
}


def _outcome(fn, store: Store, brand: str, args: dict) -> tuple[str, str]:
    try:
        return "result", json.dumps(fn(store, brand, **args), ensure_ascii=False)
    except Exception as e:  # the refusal itself is part of the output
        return type(e).__name__, str(e)


@pytest.mark.parametrize("case", CASES)
def test_a_review_without_a_project_is_byte_for_byte_todays(home, case):
    brand, args, setup = CASES[case]
    if setup:
        setup(home)
    store = Store(home, brands=home / "brands")
    then, now = _outcome(_pre_phase2().review, store, brand, args), _outcome(review, store, brand, args)
    assert now == then
    if case in ("a good pattern review", "a sub-brand, an inherited pattern", "references in and out of the folder"):
        assert then[0] == "result" and not {"project", "basis", "references"} & json.loads(then[1]).keys()


def test_the_oracle_is_todays_review_module():
    """The frozen copy differs from review.py only where Phase 2 added the project path, so a change to the shared
    path is caught by the byte test above, not hidden by a stale oracle."""
    oracle = _pre_phase2()
    for name in ("SLUG", "SIZE", "REVIEW_STAGES", "SEVERITY", "HOW_TO_REPORT"):
        assert getattr(oracle, name) == getattr(review_module, name), name


def test_person_without_a_project_is_refused(home):
    store = Store(home, brands=home / "brands")
    with pytest.raises(BrandError, match="project"):
        review(store, "sample", "repair-tip-post", person="priya")


# --- review inside a project: patterns, references in the project folder, exceptions, basis ---------------------

def test_a_project_review_sees_brand_and_project_patterns_each_with_its_source(acme, readers):
    _, store = acme
    readers.patterns[("acme", "spring")] = project_patterns(store, ["spring-post"])
    blind = review(store, "acme", project="spring")
    assert [(p["id"], p["source"]) for p in blind["patterns_to_consider"]] == [
        ("social-post", "brand"), ("website-hero", "brand"), ("business-card", "brand"), ("spring-post", "project")]
    own = review(store, "acme", "spring-post", **ON_BRAND, project="spring")
    assert (own["pattern"]["id"], own["pattern"]["source"], own["pattern"]["holder"]) == ("spring-post", "project", "spring")
    brand = review(store, "acme", "social-post", **ON_BRAND, project="spring")
    assert (brand["pattern"]["source"], brand["pattern"]["holder"]) == ("brand", "acme")
    assert own["project"] == brand["project"] == "spring"
    with pytest.raises(BrandError, match="spring-post"):   # another project does not see spring's own pattern
        review(store, "acme", "spring-post", project="autumn")


def test_a_sub_brand_project_sees_the_parents_patterns_held_by_the_parent(acme, readers):
    _, store = acme
    result = review(store, "kids", "social-post", **ON_BRAND, project="spring")
    assert (result["pattern"]["source"], result["pattern"]["holder"]) == ("brand", "acme")
    assert [r["id"] for r in result["basis"]["lineage"]] == ["kids", "acme"]


def test_a_project_pattern_with_a_brand_patterns_id_is_refused(acme, readers):
    """FR-P2-03, BR-P2-04: a project adds patterns, it never overrides one (merge_patterns, the waist)."""
    _, store = acme
    readers.patterns[("acme", "spring")] = project_patterns(store, ["social-post"])
    for args in ({}, {"pattern": "social-post"}):
        with pytest.raises(BrandError, match="social-post.*never overrides"):
            review(store, "acme", **args, project="spring")


def test_a_project_patterns_references_are_found_in_the_project_folder(acme, readers, tmp_path):
    """The Wave 0 hazard: a project pattern's reference is a path in the project's folder, never the brand's."""
    root, store = acme
    brand_folder, spring = root / "brands/acme", root / "brands/acme/projects/spring"
    (spring / "refs").mkdir()
    (spring / "refs/good.svg").write_text("<svg/>", encoding="utf-8")
    (brand_folder / "only-in-brand.svg").write_text("<svg/>", encoding="utf-8")
    refs = [{"ref": "refs/good.svg", "note": "in the project"}, {"ref": "only-in-brand.svg", "note": "brand only"},
            {"ref": "../../only-in-brand.svg", "note": "up into the brand"}, {"ref": "file:///etc/passwd", "note": "x"},
            {"ref": "https://example.com/a.png", "note": "web"}]
    readers.patterns[("acme", "spring")] = project_patterns(store, ["spring-post"], approved=refs,
                                                            discouraged=[{"ref": "refs/good.svg", "note": "not this"}])
    found = review(store, "acme", "spring-post", project="spring")["pattern"]
    good, brand_only, up, file_link, web = found["approved"]
    assert good["found"] and Path(good["path"]) == (spring / "refs/good.svg").resolve()
    assert brand_only["found"] is False and Path(brand_only["path"]).parent == spring.resolve()
    assert up == {"ref": "../../only-in-brand.svg", "note": "up into the brand", "found": False,
                  "problem": "outside the project folder"}
    assert file_link["found"] is False and "path" not in file_link and web["link"] is True
    assert found["discouraged"][0]["found"] is True

    # a project folder that is a link out of its brand points nowhere
    outside = tmp_path / "elsewhere"
    (outside / "refs").mkdir(parents=True)
    (outside / "refs/good.svg").write_text("<svg/>", encoding="utf-8")
    shutil.rmtree(spring)
    spring.symlink_to(outside, target_is_directory=True)
    linked = review(store, "acme", "spring-post", project="spring")["pattern"]["approved"][0]
    assert linked["found"] is False and linked["problem"] == "outside the project folder"


def test_review_passes_its_findings_to_apply_exceptions_and_stores_what_it_returns(acme, readers, monkeypatch):
    """The seam (ADR-020): review hands apply_exceptions the code findings, the project's exception entries, the
    pattern, Store.today(), the rules and the merged patterns, and keeps exactly what comes back."""
    _, store = acme
    readers.patterns[("acme", "spring")] = project_patterns(store, ["spring-post"])
    readers.exceptions[("acme", "spring")] = entries = [exception("e1", "follow-the-pattern"),
                                                        ExceptionEnd(kind="end", exception="e1", ended_by="chirag",
                                                                     login="chirag", reason="done", date="2026-12-02")]
    readers.today = date(2027, 3, 4)
    seen = {}

    def stand_in(findings, got_entries, pattern, today, rules, patterns):
        seen.update(findings=findings, entries=got_entries, pattern=pattern, today=today, rules=rules, patterns=patterns)
        relabelled = [ExceptedFinding(severity="excepted", rule=f.rule, message=f.message, was="warning", exception="e7",
                                      owner="maya", reason="Stand-in", until="2027-12-31") if f.severity == "warning" else f
                      for f in findings]
        seen["returned"] = Applied(findings=relabelled, expired=["e3"], not_applied=["exception e9 not applied: stand-in"])
        return seen["returned"]

    monkeypatch.setattr(exceptions, "apply_exceptions", stand_in)
    values = {**OFF_SIZE, "colors": ["#123456"], "fonts": ["Papyrus"]}
    result = review(store, "acme", "spring-post", **values, project="spring")
    without = review(store, "acme", "social-post", **values)  # the same checks, outside any project
    assert [f.model_dump() for f in seen["findings"]] == [
        {**f, "message": f["message"].replace("'social-post'", "'spring-post'")} for f in without["code_findings"]]
    assert {f.severity for f in seen["findings"]} == {"warning", "error"}
    assert seen["entries"] == entries and seen["pattern"] == "spring-post" and seen["today"] == date(2027, 3, 4)
    assert seen["rules"] == store.rules()
    assert [(s.pattern.id, s.source, s.holder) for s in seen["patterns"]] == [
        ("social-post", "brand", "acme"), ("website-hero", "brand", "acme"), ("business-card", "brand", "acme"),
        ("spring-post", "project", "spring")]
    assert result["code_findings"] == [f.model_dump() for f in seen["returned"].findings]
    assert "excepted" in {f["severity"] for f in result["code_findings"]}
    assert (result["expired_exceptions"], result["exceptions_not_applied"]) == (["e3"], ["exception e9 not applied: stand-in"])
    assert result["passed_code_checks"] is False   # the error is still an error
    stored = record.stored_review(result)
    assert [f.severity for f in stored.code_findings] == [f["severity"] for f in result["code_findings"]]
    assert stored.expired_exceptions == ["e3"] and stored.exceptions_not_applied == ["exception e9 not applied: stand-in"]


def test_an_excepted_warning_keeps_its_rule_and_passes(acme, readers):
    """FR-P2-18 through the documented seam: the warning becomes excepted (rule and message kept, owner, reason and
    expiry shown) and passed_code_checks holds; an exception on a must_pass rule is never applied."""
    _, store = acme
    readers.exceptions[("acme", "spring")] = [exception("e1", "follow-the-pattern", pattern="social-post"),
                                             exception("e2", "readable-contrast")]
    plain = review(store, "acme", "social-post", **OFF_SIZE)
    result = review(store, "acme", "social-post", **OFF_SIZE, project="spring")
    [before] = [f for f in plain["code_findings"] if f["rule"] == "follow-the-pattern"]
    [after] = [f for f in result["code_findings"] if f["rule"] == "follow-the-pattern"]
    assert after == {"severity": "excepted", "rule": before["rule"], "message": before["message"], "was": "warning",
                     "exception": "e1", "owner": "chirag", "reason": "Square test", "until": "2026-12-31"}
    assert len(result["code_findings"]) == len(plain["code_findings"]) and result["passed_code_checks"]
    low = review(store, "acme", "social-post", **LOW_CONTRAST, project="spring")
    assert [f["severity"] for f in low["code_findings"] if f["rule"] == "readable-contrast"] == ["error"]
    assert not low["passed_code_checks"]
    assert [line.split(":")[0] for line in low["exceptions_not_applied"]] == ["exception e2 not applied"]
    readers.today = date(2027, 1, 1)
    later = review(store, "acme", "social-post", **OFF_SIZE, project="spring")
    assert [f["severity"] for f in later["code_findings"] if f["rule"] == "follow-the-pattern"] == ["warning"]
    assert later["expired_exceptions"] == ["e1"]


def test_a_project_review_carries_the_basis(acme, readers):
    """FR-P2-07, BR-P2-05, ADR-018: the review names what it was made against, from Store.basis."""
    _, store = acme
    result = review(store, "acme", "social-post", **ON_BRAND, project="spring")
    assert result["basis"] == basis_of(store, "acme", "spring").model_dump()
    assert record.stored_review(result).basis == basis_of(store, "acme", "spring")
    assert review(store, "acme", project="spring")["basis"]["project"] == "spring"


def test_a_project_review_lists_references_from_the_brands_memory(acme, readers):
    """FR-P2-16 end to end through review: same source and pattern, same project first, reasons kept, stored."""
    _, store = acme
    readers.memory["acme"] = [entry("spring", "s1", day=1, reason="The reference look"),
                              entry("autumn", "s1", day=5), entry("spring", "s2", "rejected", day=3, reason="Too busy"),
                              entry("spring", "s3", pattern="website-hero", day=4)]
    result = review(store, "acme", "social-post", **ON_BRAND, project="spring", person="priya")
    assert [(r["project"], r["submission"], r["reason"]) for r in result["references"]] == [
        ("spring", "s1", "The reference look"), ("autumn", "s1", "autumn/s1 approved")]
    assert [(r["submission"], r["reason"]) for r in result["discouraged"]] == [("s2", "Too busy")]
    stored = record.stored_review(result)
    assert keys(stored.references) == ["spring/s1", "autumn/s1"] and keys(stored.discouraged) == ["spring/s2"]
    assert review(store, "acme", project="spring")["references"] == []   # no pattern, nothing to compare with


def test_a_project_patterns_references_come_through_review_from_its_own_project(acme, readers):
    """FR-P2-16, ADR-019 end to end: a review of a project's own pattern lists that project's work of that pattern
    (source "project"), never another project's pattern of the same id, nor brand work of that id (kills A6)."""
    _, store = acme
    readers.patterns[("acme", "spring")] = project_patterns(store, ["hero"])
    readers.memory["acme"] = [entry("spring", "s1", pattern="hero", source="project", reason="Own hero"),
                              entry("autumn", "s1", pattern="hero", source="project", reason="Autumn's hero", day=9),
                              entry("winter", "s1", pattern="hero", source="brand", reason="A brand hero", day=8),
                              entry("spring", "s2", "rejected", pattern="hero", source="project", reason="Too loud")]
    result = review(store, "acme", "hero", **ON_BRAND, project="spring")
    assert [(r["project"], r["reason"], r["pattern_source"]) for r in result["references"]] == [("spring", "Own hero", "project")]
    assert [r["reason"] for r in result["discouraged"]] == ["Too loud"]
    assert keys(record.stored_review(result).references) == ["spring/s1"]


def test_a_project_pattern_may_name_a_switched_off_rule(acme, readers):
    """As for the brand's own patterns, a project pattern may name a rule brandos.toml switches off (kills A9)."""
    root, store = acme
    toml = (root / "brandos.toml").read_text(encoding="utf-8")
    assert toml.count("off = []") == 1
    (root / "brandos.toml").write_text(toml.replace("off = []", 'off = ["one-lead-message"]'), encoding="utf-8")
    store = Store(company=root)
    assert "one-lead-message" not in {r.id for r in store.rules()}
    readers.patterns[("acme", "spring")] = project_patterns(store, ["spring-post"], rules=["one-lead-message"])
    result = review(store, "acme", "spring-post", **ON_BRAND, project="spring")
    assert result["pattern"]["rules"] == ["one-lead-message"]
    readers.patterns[("acme", "spring")] = project_patterns(store, ["spring-post"], rules=["no-such-rule"])
    with pytest.raises(BrandError, match="no-such-rule"):
        review(store, "acme", "spring-post", project="spring")


def test_no_patterns_anywhere_keeps_the_old_wording(acme, readers):
    """With no patterns.yaml in the brand and none in the project, a named pattern is refused as it is without a
    project; with project patterns, the available ids are listed."""
    root, store = acme
    (root / "brands/acme/patterns.yaml").unlink()
    for project in (None, "spring"):
        with pytest.raises(BrandError, match="^brand 'acme' has no patterns.yaml; review without a pattern$"):
            review(store, "acme", "social-post", project=project)
    readers.patterns[("acme", "spring")] = Patterns.model_validate(
        {"schema_version": 1, "version": "0.1", "patterns": [dict(starter.starter_patterns(store.core("acme")).patterns[0]
                                                                   .model_dump(), id="spring-post")]})
    with pytest.raises(BrandError, match="available: spring-post$"):
        review(store, "acme", "social-post", project="spring")


def check_no_parent_memory(review_fn, store: Store, readers: Readers) -> None:
    """ADR-019, // OQ-P2-07 assumption: a sub-brand's review reads its own memory only, never its parent's."""
    readers.memory["acme"] = [entry("spring", "s1", reason="Parent look"), entry("spring", "s2", "rejected")]
    readers.memory_reads.clear()
    result = review_fn(store, "kids", "social-post", **ON_BRAND, project="spring")
    assert result["references"] == [] and result["discouraged"] == [] and result["references_withheld"] == []
    assert readers.memory_reads == ["kids"]


def test_a_sub_brand_review_never_lists_its_parents_work(acme, readers):
    _, store = acme
    check_no_parent_memory(review, store, readers)
    readers.memory["kids"] = [entry("spring", "s1", reason="Own look")]
    [ref] = review(store, "kids", "social-post", **ON_BRAND, project="spring")["references"]
    assert ref["reason"] == "Own look"


def test_a_freelancers_review_never_shows_a_hidden_project(acme, readers):
    _, store = acme
    readers.memory["acme"] = [entry("spring", "s1"), entry("secret", "s1", day=9)]
    assert keys(record.stored_review(review(store, "acme", "social-post", **ON_BRAND, project="spring",
                                            person="priya")).references) == ["spring/s1", "secret/s1"]
    assert [r["project"] for r in review(store, "acme", "social-post", **ON_BRAND, project="spring",
                                         person="sam")["references"]] == ["spring"]
    with pytest.raises(BrandError, match="nobody"):
        review(store, "acme", project="spring", person="nobody")


SECRETS = ("secret-launch", "Secret launch direction", "CEO said so", "Secret approved look", "priya", "chirag", "spring")


@pytest.mark.parametrize(("person", "project"), [("sam", "secret"), ("otto", "spring")])
def test_a_person_may_not_review_inside_a_project_they_may_not_see(acme, readers, person, project):
    """BR-P2-07, FR-P2-16 (lane C audit, leak): sam (freelance, projects [spring]) reviewing acme/secret, and otto
    (agency, brands [kids]) reviewing acme/spring, are refused before any pattern, exception or memory is read, and
    the refusal names only what the caller gave."""
    _, store = acme
    readers.patterns[("acme", project)] = project_patterns(store, ["secret-launch"], reason="Secret launch direction")
    readers.exceptions[("acme", project)] = [exception("e1", "follow-the-pattern", reason="CEO said so")]
    readers.memory["acme"] = [entry(project, "s1", pattern="secret-launch", source="project", reason="Secret approved look")]
    for args in ({"pattern": "secret-launch", **OFF_SIZE}, {}, {"pattern": "nope"}):
        with pytest.raises(BrandError) as refused:
            review(store, "acme", **args, project=project, person=person)
        assert str(refused.value) == f"'{person}' may not see project '{project}'"
        assert not any(word in str(refused.value) for word in SECRETS if word != project)
    assert readers.reads == [] and readers.memory_reads == []
    assert review(store, "acme", "social-post", **ON_BRAND, project=project)["project"] == project  # no person: allowed


def test_an_unknown_person_is_refused_without_listing_the_people(acme, readers):
    _, store = acme
    with pytest.raises(BrandError) as refused:
        review(store, "acme", project="spring", person="nobody")
    assert str(refused.value) == "'nobody' is not a person in company.yaml" and readers.reads == []


@pytest.mark.parametrize("args", [{"project": "Spring"}, {"project": "x" * 81}, {"project": "a/../b"},
                                  {"project": "spring", "person": "Bad\u202eid"}, {"project": "spring", "person": "x y"}])
def test_review_refuses_an_unsafe_project_or_person(acme, readers, args):
    _, store = acme
    with pytest.raises(BrandError, match="must be a"):
        review(store, "acme", "social-post", **args)


# --- the reference picker (FR-P2-16, ADR-019, ADR-015, BR-P2-07) ---------------------------------------------

COMPANY = Company.model_validate({"schema_version": 1, "name": "Acme", "people": PEOPLE})


def pick(memory, project="spring", pattern="social-post", source="brand", person=None, brand="acme", fn=None):
    return (fn or references.pick_references)(memory, brand, project, pattern, source, COMPANY, person)


def check_same_project_first(fn) -> None:
    """Same project first, then the rest of the brand, newest first within each (newest alone would put secret's
    newer work first)."""
    memory = [entry("spring", "s1", day=1), entry("secret", "s1", day=9), entry("spring", "s2", day=4),
              entry("autumn", "s1", day=6)]
    assert keys(pick(memory, fn=fn).approved) == ["spring/s2", "spring/s1", "secret/s1", "autumn/s1"]


def check_project_pattern_stays_in_its_project(fn) -> None:
    """Two projects each own a 'hero': spring's approved hero is never a reference in autumn (sequence D)."""
    memory = [entry("spring", "s1", pattern="hero", source="project", reason="Spring secret direction"),
              entry("spring", "s2", "rejected", pattern="hero", source="project")]
    assert pick(memory, project="autumn", pattern="hero", source="project", fn=fn) == contracts.Picked(
        approved=[], discouraged=[], withheld=[])
    mine = pick(memory, project="spring", pattern="hero", source="project", fn=fn)
    assert keys(mine.approved) == ["spring/s1"] and mine.approved[0].pattern_source == "project"


def check_hidden_projects_never_shown(fn) -> None:
    """BR-P2-07: a freelancer sees only the projects listed for them, and nothing of a brand outside their brands."""
    memory = [entry("spring", "s1"), entry("secret", "s1", day=5), entry("secret", "s2", "rejected", day=6)]
    assert keys(pick(memory, person="priya", fn=fn).approved) == ["spring/s1", "secret/s1"]   # in-house: everything
    sam = pick(memory, person="sam", fn=fn)
    assert keys(sam.approved) == ["spring/s1"] and sam.discouraged == []
    assert pick(memory, person="otto", fn=fn) == contracts.Picked(approved=[], discouraged=[], withheld=[])


def check_doubled_submission_withheld(fn) -> None:
    """ADR-015, sequence E: clone X approved s1, clone Y rejected it; after a 'keep both' merge neither entry is shown,
    and the review says why. Other work still shows."""
    memory = [entry("spring", "s1", day=2, reason="Clone X: on brand"), entry("spring", "s2", day=3),
              entry("spring", "s1", "rejected", day=4, reason="Clone Y: off brand")]
    got = pick(memory, fn=fn)
    assert keys(got.approved) == ["spring/s2"] and got.discouraged == []
    assert got.withheld == ["spring/s1 withheld: 2 memory entries for one submission (a clone merge); run brandos validate"]


def test_only_the_same_pattern_from_the_same_source_counts():
    memory = [entry("spring", "s1"), entry("spring", "s2", pattern="website-hero"),
              entry("spring", "s3", source="project"), entry("autumn", "s4", pattern="social-post", source="project")]
    assert keys(pick(memory).approved) == ["spring/s1"]
    assert keys(pick(memory, source="project").approved) == ["spring/s3"]


def test_a_brand_pattern_takes_references_from_every_project():
    assert keys(pick([entry("autumn", "s1"), entry("winter", "s1", day=2)]).approved) == ["winter/s1", "autumn/s1"]


def test_same_project_first_then_newest_first():
    check_same_project_first(None)


def test_a_project_pattern_takes_references_only_from_its_own_project():
    check_project_pattern_stays_in_its_project(None)


def test_a_freelancer_never_sees_a_hidden_project():
    check_hidden_projects_never_shown(None)


def test_a_doubled_submission_is_withheld():
    check_doubled_submission_withheld(None)


def test_a_doubled_submission_the_person_may_not_see_is_not_named():
    """Withholding never leaks a hidden project's name, nor names work of another pattern."""
    memory = [entry("secret", "s1"), entry("secret", "s1", reason="Other clone"), entry("spring", "s7", pattern="x"),
              entry("spring", "s7", pattern="x")]
    assert pick(memory, person="sam").withheld == []
    assert [w.split(" ")[0] for w in pick(memory).withheld] == ["secret/s1"]


def test_at_most_five_references_and_three_discouraged_newest_first():
    memory = [entry("spring", f"s{n}", day=n) for n in range(1, 9)]
    memory += [entry("spring", f"s{n}", "rejected", day=n) for n in range(10, 16)]
    got = pick(memory)
    assert keys(got.approved) == [f"spring/s{n}" for n in (8, 7, 6, 5, 4)]
    assert keys(got.discouraged) == [f"spring/s{n}" for n in (15, 14, 13)]
    assert len(got.approved) == contracts.MOST_REFERENCES and len(got.discouraged) == contracts.MOST_DISCOURAGED


def test_discouraged_work_is_newest_first_from_every_visible_project():
    memory = [entry("autumn", "s1", "rejected", day=7), entry("spring", "s1", "rejected", day=2)]
    assert keys(pick(memory).discouraged) == ["autumn/s1", "spring/s1"]


def test_newest_reads_the_decision_date_not_the_file_order():
    """After a clone merge the index is not in date order; an entry appended later on the same date comes first."""
    memory = [entry("spring", "s2", day=9), entry("spring", "s1", day=3), entry("spring", "s3", day=9)]
    assert keys(pick(memory).approved) == ["spring/s3", "spring/s2", "spring/s1"]


def test_each_reference_carries_its_reason_and_source():
    [ref] = pick([entry("spring", "s1", reason="Clear, on brand.\nKeep the corner mark.")]).approved
    assert (ref.reason, ref.pattern_source, ref.outcome, ref.revision) == (
        "Clear, on brand.\nKeep the corner mark.", "brand", "approved", "r1")


def test_the_picker_refuses_an_unknown_source_or_person():
    with pytest.raises(BrandError, match="source"):
        pick([], source="parent")
    with pytest.raises(BrandError, match="nobody"):
        pick([entry("spring", "s1")], person="nobody")


def test_a_clone_pair_differing_in_pattern_is_still_withheld():
    """ADR-015: two entries for one submission are a clone merge whatever they disagree on, even the pattern. The
    submission is withheld from a review of either pattern (kills audit mutant B4: counting only matching entries)."""
    memory = [entry("spring", "s1", reason="Clone X"), entry("spring", "s1", pattern="website-hero", reason="Clone Y"),
              entry("spring", "s2", day=2)]
    for pattern in ("social-post", "website-hero"):
        got = pick(memory, pattern=pattern)
        assert "spring/s1" not in keys(got.approved) and [w.split(" ")[0] for w in got.withheld] == ["spring/s1"]
    assert keys(pick(memory).approved) == ["spring/s2"]


def test_an_unreadable_date_sorts_oldest():
    """A hand-written date that does not parse never jumps ahead of real decisions (kills audit mutant B5)."""
    junk = entry("spring", "s3").model_copy(update={"date": "last tuesday"})
    assert keys(pick([junk, entry("spring", "s1", day=1), entry("spring", "s2", day=2)]).approved) == [
        "spring/s2", "spring/s1", "spring/s3"]


def test_naive_and_aware_dates_mix_without_error():
    """A hand-written date without a zone is read as UTC, so a mixed index sorts and never raises (kills B6)."""
    aware = entry("spring", "s1").model_copy(update={"date": "2026-12-01T10:00:00+00:00"})
    naive = entry("spring", "s2").model_copy(update={"date": "2026-12-05T10:00:00"})
    later = entry("spring", "s3").model_copy(update={"date": "2026-12-05T09:00:00-02:00"})   # 11:00 UTC
    assert keys(pick([aware, naive, later]).approved) == ["spring/s3", "spring/s2", "spring/s1"]


# --- the stored review (FR-P2-07, ADR-022) ----------------------------------------------------------------------

def test_stored_review_refuses_a_review_without_a_project_or_a_pattern(acme, readers):
    _, store = acme
    with pytest.raises(BrandError, match="project"):
        record.stored_review(review(store, "acme", "social-post", **ON_BRAND))
    with pytest.raises(BrandError, match="pattern"):
        record.stored_review(review(store, "acme", **ON_BRAND, project="spring"))


def test_stored_review_keeps_what_the_review_showed(acme, readers):
    _, store = acme
    readers.memory["acme"] = [entry("spring", "s1"), entry("spring", "s2", "rejected")]
    result = review(store, "acme", "social-post", **OFF_SIZE, project="spring")
    stored = record.stored_review(result)
    assert isinstance(stored, StoredReview) and stored.pattern == "social-post"
    assert stored.passed_code_checks == result["passed_code_checks"]
    assert [f.model_dump() for f in stored.code_findings] == result["code_findings"]
    assert stored.judge_now == [r["id"] for r in result["judge_now"]] and stored.judge_now
    assert stored.for_people == [r["id"] for r in result["for_people"]["first"]] + result["for_people"]["also"]
    assert stored.not_checked == result["not_checked"]
    assert keys(stored.references) == ["spring/s1"] and keys(stored.discouraged) == ["spring/s2"]


def _random_review(rng: random.Random, store: Store, readers: Readers) -> tuple[dict, dict]:
    core = store.core("acme")
    pattern = rng.choice(["social-post", "website-hero", "business-card", "spring-post", "spring-hero"])
    values = {
        "colors": rng.sample([c.value for c in core.colors.values()] + ["#123456", "#FF00FF"], rng.randint(0, 4)),
        "pairs": [DesignPair(foreground=rng.choice(["#1C1B19", "#FAF6EE", "#E8A33D"]),
                             background=rng.choice(["#FAF6EE", "#1F5C4A"]), use=rng.choice(["text", "large_text", "ui"]))
                  for _ in range(rng.randint(0, 2))],
        "fonts": rng.sample(["Fraunces", "Inter", "Papyrus"], rng.randint(0, 3)),
        "size": rng.choice([None, "1080x1080", "800x800", "1440x800"]),
    }
    rules = ["follow-the-pattern", "readable-contrast", "use-approved-values", "no-such-rule"]
    readers.exceptions[("acme", "spring")] = [
        exception(f"e{n}", rng.choice(rules), until=rng.choice(["2026-12-01", "2026-12-21", "2027-06-30"]),
                  pattern=rng.choice([None, pattern, "business-card"])) for n in range(1, rng.randint(1, 5))]
    readers.memory["acme"] = [
        entry(rng.choice(["spring", "autumn", "secret"]), f"s{rng.randint(1, 9)}", rng.choice(["approved", "rejected"]),
              pattern=rng.choice([pattern, "social-post"]), source=rng.choice(["brand", "project"]), day=rng.randint(1, 28))
        for _ in range(rng.randint(0, 14))]
    args = {"pattern": pattern, **values, "project": "spring", "person": rng.choice([None, "priya", "sam", "maya"])}
    return review(store, "acme", **args), args


def test_stored_review_validates_on_fifty_generated_reviews(acme, readers):
    """C's guarantee: stored_review(review(...)) always validates, and keeps the review's findings and verdict."""
    _, store = acme
    readers.patterns[("acme", "spring")] = project_patterns(store, ["spring-post", "spring-hero"])
    rng, kinds = random.Random(20261221), set()
    for _ in range(50):
        result, args = _random_review(rng, store, readers)
        stored = record.stored_review(result)
        assert stored.pattern == args["pattern"] and stored.basis == basis_of(store, "acme", "spring")
        assert [f.model_dump() for f in stored.code_findings] == result["code_findings"]
        assert stored.passed_code_checks == (not any(f.severity == "error" for f in stored.code_findings))
        assert len(stored.references) <= 5 and len(stored.discouraged) <= 3
        kinds |= {f.severity for f in stored.code_findings}
        kinds |= {kind for kind, seen in (("withheld", stored.references_withheld), ("expired", stored.expired_exceptions),
                                          ("not applied", stored.exceptions_not_applied),
                                          ("referenced", stored.references), ("discouraged", stored.discouraged)) if seen}
    assert kinds >= {"error", "warning", "excepted", "withheld", "expired", "not applied", "referenced", "discouraged"}


# --- planted mutants (the architect's Wave 0 set for lane C) ---------------------------------------------------

REFERENCES, REVIEW = "brandos/projects/references.py", "brandos/review.py"
MUTANTS = {
    # m13: a sub-brand's review lists its parent's approved work
    "m13": (REVIEW, "references.pick_references(store.memory(brand), brand,",
            "references.pick_references(store.memory(brand) + [e for b in store.lineage(brand)[1:] "
            "for e in store.memory(b.id)], brand,"),
    # m14: newest first only, the same project is not put first
    "m14": (REFERENCES, "    approved = [e for e in approved if e.project == project] + [e for e in approved if e.project != project]\n",
            ""),
    # m18: a project pattern takes references from every project
    "m18": (REFERENCES, '    if source == "project":', "    if False:"),
    # m19: references ignore what the person may see
    "m19": (REFERENCES, "    seen = set(visible_projects(company, person, brand, sorted({e.project for e in memory})))",
            "    seen = {e.project for e in memory}"),
    # m27: a doubled memory entry is not withheld
    "m27": (REFERENCES, "    doubled = dict.fromkeys((e.project, e.submission) for e in entries if counts[(e.project, e.submission)] > 1)",
            "    doubled = {}"),
}


def _mutant(file: str, old: str, new: str) -> types.ModuleType:
    """A copy of the module with one change, loaded beside the real one (same package, so relative imports work)."""
    text = (PROJECT / file).read_text(encoding="utf-8")
    assert text.count(old) == 1, f"{file} no longer holds the line this mutant changes"
    package = "brandos.projects" if file.startswith("brandos/projects/") else "brandos"
    module = types.ModuleType(f"{package}._mutant", f"{file} with a planted bug")
    module.__package__ = package
    exec(compile(text.replace(old, new), file, "exec"), module.__dict__)
    return module


@pytest.mark.parametrize("name", sorted(MUTANTS))
def test_a_planted_mutant_fails_a_lane_c_check(name, acme, readers):
    file, old, new = MUTANTS[name]
    mutant = _mutant(file, old, new)
    _, store = acme
    checks = {"m13": lambda: check_no_parent_memory(mutant.review, store, readers),
              "m14": lambda: check_same_project_first(mutant.pick_references),
              "m18": lambda: check_project_pattern_stays_in_its_project(mutant.pick_references),
              "m19": lambda: check_hidden_projects_never_shown(mutant.pick_references),
              "m27": lambda: check_doubled_submission_withheld(mutant.pick_references)}
    real = {"m13": lambda: check_no_parent_memory(review, store, readers)}.get(name, lambda: None)
    real()   # the same check passes on the real code
    with pytest.raises(AssertionError):
        checks[name]()
