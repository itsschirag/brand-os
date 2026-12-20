"""Phase 1 review test set: the sample company, the samples and the runner (spec-phase1-test-set.md)."""
import ast
import importlib.util
import json
import re
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
import yaml

from brandos.checks import font_family
from brandos.color import normalize
from testset import company
from testset.expected import Values

PROJECT = Path(__file__).resolve().parent.parent
SAMPLES = PROJECT / "testset" / "samples"
PLAN_SAMPLES = {"on-brand-post-a", "on-brand-post-b", "unapproved-font", "approved-colour-misused",
                "off-brand-agency-campaign", "new-excellent-direction", "two-approved-differ-a", "two-approved-differ-b",
                "looks-like-a-rival", "weaker-than-a-rival"}  # FR-T1-04, PLAN item 13
HEX = re.compile(r'(?:fill|stroke)="(#[0-9A-Fa-f]{3,8})"')
FONT = re.compile(r'font-family="([^"]+)"')


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


runner = _load(PROJECT / "scripts" / "run_testset.py", "run_testset")


def _tree(folder: Path) -> dict[str, bytes]:
    """Every file under folder, by relative path, with its bytes (the store's lock file aside)."""
    return {p.relative_to(folder).as_posix(): p.read_bytes()
            for p in sorted(folder.rglob("*")) if p.is_file() and p.name != ".brandos.lock"}


@pytest.fixture(autouse=True)
def brands_untouched():
    """BR-T1-04: nothing in the test set writes under the bundled brands/ folder."""
    before = _tree(PROJECT / "brands")
    yield
    assert _tree(PROJECT / "brands") == before, "the test set wrote into brands/"


@pytest.fixture
def samples_copy(tmp_path) -> Path:
    folder = tmp_path / "samples"
    shutil.copytree(SAMPLES, folder)
    return folder


def _edit_expected(folder: Path, sample: str, edit) -> None:
    path = folder / sample / "expected.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    edit(data)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


# --- FR-T1-06, FR-T1-07: the runner over the real set ----------------------------------------------------------

def test_the_gate_command_is_green(capsys):
    """FR-T1-08: the `testset` gate runs `run_testset.py --quiet`; on the real set it prints one line and exits 0."""
    assert runner.main(["--quiet"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "Code expectations met: 10 of 10 samples. Routing met: 10 of 10 samples."]


def test_the_set_passes_with_one_row_per_sample(capsys):
    assert runner.main([]) == 0
    table = [line for line in capsys.readouterr().out.splitlines() if line.startswith("| ") and "---" not in line][1:]
    assert len(table) == len(PLAN_SAMPLES)
    assert {line.split("|")[1].strip() for line in table} == PLAN_SAMPLES
    assert all(line.endswith("| yes | yes | none |") for line in table), table


def test_json_report_lists_every_sample_with_its_recorded_verdict(capsys):
    """BR-T1-02: no score, only matches counted per kind and the mismatches listed."""
    assert runner.main(["--format", "json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert set(report) == {"brand", "samples", "counts"} and "score" not in json.dumps(report)
    assert report["counts"] == {"samples": 10, "code_match": 10, "routed": 10}
    verdicts = {r["id"]: r["expected_verdict"] for r in report["samples"]}
    assert verdicts["new-excellent-direction"] == "new_direction" and verdicts["looks-like-a-rival"] == "off_brand"


@pytest.mark.parametrize(("sample", "edit", "message"), [
    # the spec's acceptance plant: the contrast failure is a code error, so the sample cannot pass
    ("approved-colour-misused", lambda d: d["code"].update(passed=True), "passed_code_checks is false, expected true"),
    # an absent rule that does fire: the font error is moved from present to absent
    ("unapproved-font", lambda d: d["code"].update(present=[], absent=["use-approved-values"]),
     "unexpected error finding for use-approved-values"),
    # a present finding at the wrong severity
    ("off-brand-agency-campaign", lambda d: d["code"].update(present=[{"rule": "follow-the-pattern", "severity": "error"}]),
     "no error finding for follow-the-pattern"),
    # a rule for the discover stage is never routed in a review of finished advertising work
    ("weaker-than-a-rival", lambda d: d["judgement"]["route"].append("study-rivals-first"),
     "study-rivals-first is not routed to judging"),
])
def test_a_planted_wrong_expectation_fails_naming_the_sample(samples_copy, capsys, sample, edit, message):
    """FR-T1-07; BR-T1-01: a mismatch is reported and the expectation is left as written, never rewritten to match."""
    _edit_expected(samples_copy, sample, edit)
    before = _tree(samples_copy)
    assert runner.main(["--samples", str(samples_copy), "--quiet"]) == 1
    assert _tree(samples_copy) == before
    summary, *mismatches = capsys.readouterr().out.splitlines()
    assert "of 10 samples" in summary and any(line.startswith(f"{sample}: {message}") for line in mismatches)
    assert all(line.startswith(f"{sample}: ") for line in mismatches)  # only the planted sample is named


def test_an_unknown_rule_id_is_bad_input(samples_copy, capsys):
    """OQ-T1-02: a rule the expectation needs but Brand OS lacks is reported, not treated as a mismatch."""
    _edit_expected(samples_copy, "on-brand-post-a", lambda d: d["judgement"]["route"].append("no-such-rule"))
    assert runner.main(["--samples", str(samples_copy)]) == 2
    assert "on-brand-post-a names rules that do not exist: no-such-rule" in capsys.readouterr().err


@pytest.mark.parametrize("broken", ["missing values", "id differs from folder", "rule both present and absent",
                                    "values the review refuses"])
def test_a_broken_sample_is_bad_input(samples_copy, capsys, broken):
    """FR-T1-05, FR-T1-06: a sample that breaks the schema, or that the review refuses, exits 2 naming it."""
    folder = samples_copy / "on-brand-post-b"
    if broken == "missing values":
        (folder / "values.yaml").unlink()
    elif broken == "id differs from folder":
        _edit_expected(samples_copy, "on-brand-post-b", lambda d: d.update(id="on-brand-post-c"))
    elif broken == "rule both present and absent":
        _edit_expected(samples_copy, "on-brand-post-b",
                       lambda d: d["code"].update(present=[{"rule": "readable-contrast", "severity": "error"}]))
    else:
        (folder / "values.yaml").write_text("pattern: no-such-pattern\n", encoding="utf-8")
    assert runner.main(["--samples", str(samples_copy)]) == 2
    assert "on-brand-post-b" in capsys.readouterr().err


# --- FR-T1-02, FR-T1-03: the sample company ----------------------------------------------------------------------

def test_two_builds_are_byte_identical(tmp_path):
    first, second = tmp_path / "one" / "repo", tmp_path / "two" / "elsewhere"
    for target in (first, second):
        target.mkdir(parents=True)
        company.build(target)
    assert _tree(first) == _tree(second)
    assert any(name.startswith("brands/larkspur/proposals/") for name in _tree(first))


def test_the_company_holds_what_the_spec_lists(tmp_path):
    store = company.build(tmp_path)
    assert store.brands() == [company.BRAND]
    core = store.core(company.BRAND)
    assert {k: c.value for k, c in core.colors.items() if k in company.COLORS} == {k: v for k, (v, _) in company.COLORS.items()}
    assert {k: t.value for k, t in core.type.items()} == {k: v for k, (v, _) in company.TYPE.items()}
    assert core.voice["tone"].value == company.VOICE["tone"][0]
    # each value arrived by an approved decision, never by a file written by hand
    assert {d.outcome for d in store.decisions(company.BRAND)} == {"approved"} and len(store.decisions(company.BRAND)) == 5
    rivals = store.rivals(company.BRAND)
    assert [(r.name, r.lead_color) for r in rivals] == [("Clarimop", "#0F8B8D"), ("Sudsworth", "#1F6FEB")]
    # BR-T1-03: invented rivals; every link is on the reserved .example domain, so none is a real brand's site
    links = [r.site for r in rivals] + [e.source for r in rivals for e in r.examples]
    assert links and all(re.match(r"https://[a-z]+\.example(/|$)", link) for link in links), links
    assert all(r.examples and all(e.file.endswith(".svg") for e in r.examples) for r in rivals)
    assert [c.lead_color for c in core.competitors] == ["#1F6FEB", "#0F8B8D"]
    assert [p.id for p in store.patterns(company.BRAND).patterns] == ["social-post", "website-hero", "business-card", "offer-post"]
    assert store.logo(company.BRAND) is not None


def test_the_builder_writes_no_file_itself():
    """FR-T1-02: company.py holds none of the file-writing idioms the single-writer gate knows; the store writes."""
    gate = _load(PROJECT / "company" / "checks" / "single_writer.py", "single_writer")
    path = PROJECT / "testset" / "company.py"
    assert gate.uses(ast.parse(path.read_text(encoding="utf-8")), "testset/company.py") == []


# --- FR-T1-01, FR-T1-04: the samples ------------------------------------------------------------------------------

def test_every_sample_has_its_three_files():
    assert {p.name for p in SAMPLES.iterdir() if p.is_dir()} == PLAN_SAMPLES
    for name in PLAN_SAMPLES:
        assert {p.name for p in (SAMPLES / name).iterdir()} >= {"design.svg", "values.yaml", "expected.yaml"}, name


@pytest.mark.parametrize("name", sorted(PLAN_SAMPLES))
def test_values_were_read_from_the_design(name):
    """values.yaml is typed by hand from design.svg: its size, colours and fonts are the drawing's own."""
    svg_text = (SAMPLES / name / "design.svg").read_text(encoding="utf-8")
    root = ET.fromstring(svg_text)
    assert root.tag == "{http://www.w3.org/2000/svg}svg" and root.find("{http://www.w3.org/2000/svg}title").text
    values = Values.model_validate(yaml.safe_load((SAMPLES / name / "values.yaml").read_text(encoding="utf-8")))
    _, _, width, height = root.get("viewBox").split()
    assert values.size == f"{width}x{height}"
    assert {normalize(c) for c in HEX.findall(svg_text)} == {normalize(c) for c in values.colors}
    assert {font_family(f) for f in FONT.findall(svg_text)} == set(values.fonts)
    for pair in values.pairs:
        assert {pair.foreground, pair.background} <= {normalize(c) for c in values.colors}
