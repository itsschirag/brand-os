"""Phase 1 review test set: the sample company, the samples and the runner (spec-phase1-test-set.md)."""
import ast
import importlib.util
import json
import re
import shutil
import subprocess
import sys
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
AUDIT_SAMPLES = {"alert-on-glow-large", "alert-on-glow-small-text", "unapproved-colour-on-shape",
                 "unapproved-colour-in-text-only", "alert-in-social-post", "font-case-variant",  # Phase 1 audit, findings 2-4
                 "grey-fine-print", "alert-on-ink-headline", "ui-faint-input-border", "ui-alert-icon-on-glow"}  # contrast limits
ALL_SAMPLES = PLAN_SAMPLES | AUDIT_SAMPLES
N = len(ALL_SAMPLES)
SVG = "{http://www.w3.org/2000/svg}"
SHAPES = {"rect", "circle", "ellipse", "path", "line", "polygon", "polyline"}
INHERITED = ("fill", "stroke", "font-family", "font-size", "font-weight", "data-bg", "data-use")
HEX_VALUE = re.compile(r"#[0-9A-Fa-f]{6}")
# SVG forms the values-vs-design test cannot read, refused so a sample cannot slip a colour past it (audit finding 5)
UNREADABLE = [(re.compile(r"\sstyle\s*="), "a style attribute"), (re.compile(r"<style"), "a <style> element"),
              (re.compile(r"stop-color"), "a gradient stop"), (re.compile(r"(rgba?|hsla?)\("), "an rgb() or hsl() colour"),
              (re.compile(r"<(image|use|pattern|mask|filter)\b"), "an image, use, pattern, mask or filter element"),
              (re.compile(r'\s(?:fill|stroke)="(?!#[0-9A-Fa-f]{6}"|none")[^"]*"'), "a colour that is not #rrggbb or none"),
              (re.compile(r'\s(?:fill-|stroke-)?opacity="(?!1(?:\.0*)?")[^"]*"'), "opacity under 1")]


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
        f"Code expectations met: {N} of {N} samples. Routing met: {N} of {N} samples."]


def test_the_set_passes_with_one_row_per_sample(capsys):
    assert runner.main([]) == 0
    table = [line for line in capsys.readouterr().out.splitlines() if line.startswith("| ") and "---" not in line][1:]
    assert len(table) == N
    assert {line.split("|")[1].strip() for line in table} == ALL_SAMPLES
    assert all(line.endswith("| yes | yes | none |") for line in table), table


def test_json_report_lists_every_sample_with_its_recorded_verdict(capsys):
    """BR-T1-02: no score, only matches counted per kind and the mismatches listed."""
    assert runner.main(["--format", "json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert set(report) == {"brand", "samples", "counts"} and "score" not in json.dumps(report)
    assert report["counts"] == {"samples": N, "code_match": N, "routed": N}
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
    # a rule that is routed, planted as one that must not be (audit finding 1)
    ("weaker-than-a-rival", lambda d: d["judgement"]["not_routed"].append("plain-words"),
     "plain-words is routed to judging but belongs to another stage or engine"),
    # a human pattern rule is for people, never in judge_now
    ("on-brand-post-b", lambda d: d["judgement"]["pattern_rules"].append("repeat-with-variety"),
     "repeat-with-variety is not in judge_now as a pattern rule"),
    # an AI rule is judged now, never listed first for people
    ("on-brand-post-b", lambda d: d["judgement"]["for_people_first"].append("plain-words"),
     "plain-words is not in for_people.first"),
])
def test_a_planted_wrong_expectation_fails_naming_the_sample(samples_copy, capsys, sample, edit, message):
    """FR-T1-07; BR-T1-01: a mismatch is reported and the expectation is left as written, never rewritten to match."""
    _edit_expected(samples_copy, sample, edit)
    before = _tree(samples_copy)
    assert runner.main(["--samples", str(samples_copy), "--quiet"]) == 1
    assert _tree(samples_copy) == before
    summary, *mismatches = capsys.readouterr().out.splitlines()
    assert f"of {N} samples" in summary and any(line.startswith(f"{sample}: {message}") for line in mismatches)
    assert all(line.startswith(f"{sample}: ") for line in mismatches)  # only the planted sample is named


def test_an_unknown_rule_id_is_bad_input(samples_copy, capsys):
    """OQ-T1-02: a rule the expectation needs but Brand OS lacks is reported, not treated as a mismatch."""
    _edit_expected(samples_copy, "on-brand-post-a", lambda d: d["judgement"]["route"].append("no-such-rule"))
    assert runner.main(["--samples", str(samples_copy)]) == 2
    assert "on-brand-post-a names rules that do not exist: no-such-rule" in capsys.readouterr().err


@pytest.mark.parametrize("broken", ["missing values", "id differs from folder", "rule both present and absent",
                                    "colour that is not a colour"])
def test_a_broken_sample_is_bad_input(samples_copy, capsys, broken):
    """FR-T1-05, FR-T1-06: a sample that breaks the schema exits 2 naming it."""
    folder = samples_copy / "on-brand-post-b"
    if broken == "missing values":
        (folder / "values.yaml").unlink()
    elif broken == "id differs from folder":
        _edit_expected(samples_copy, "on-brand-post-b", lambda d: d.update(id="on-brand-post-c"))
    elif broken == "rule both present and absent":
        _edit_expected(samples_copy, "on-brand-post-b",
                       lambda d: d["code"].update(present=[{"rule": "readable-contrast", "severity": "error"}]))
    else:
        (folder / "values.yaml").write_text('colors: ["lavender"]\n', encoding="utf-8")
    assert runner.main(["--samples", str(samples_copy)]) == 2
    assert "on-brand-post-b" in capsys.readouterr().err


def test_values_brand_os_refuses_are_a_mismatch(samples_copy, capsys):
    """Audit finding 6: a BrandError from the review is Brand OS refusing the values, reported as a mismatch (exit 1)."""
    (samples_copy / "on-brand-post-b" / "values.yaml").write_text("pattern: no-such-pattern\n", encoding="utf-8")
    assert runner.main(["--samples", str(samples_copy), "--quiet"]) == 1
    assert "on-brand-post-b: Brand OS refused the values: no pattern 'no-such-pattern'" in capsys.readouterr().out


def test_an_unexpected_error_exits_3(monkeypatch, capsys):
    """Audit finding 6: a failure that is neither a mismatch nor bad input is exit 3, never a pass or a mismatch."""
    def broken(*args, **kwargs):
        raise RuntimeError("planted failure")
    monkeypatch.setattr(runner, "review", broken)
    assert runner.main(["--quiet"]) == 3
    assert "unexpected error: RuntimeError: planted failure" in capsys.readouterr().err


def test_machine_settings_do_not_reach_the_run(monkeypatch, tmp_path, capsys):
    """Audit finding 7: BRANDOS_CONFIG and BRANDOS_HOME set on the machine change nothing, and are put back after."""
    monkeypatch.setenv("BRANDOS_CONFIG", str(tmp_path / "elsewhere"))
    monkeypatch.setenv("BRANDOS_HOME", str(tmp_path / "no-home"))
    assert runner.main(["--quiet"]) == 0, capsys.readouterr()
    assert runner.os.environ["BRANDOS_CONFIG"] == str(tmp_path / "elsewhere")


def test_machine_settings_do_not_reach_a_gate_run(tmp_path):
    """Audit finding 7, as the gate runs it: in its own process, before brandos is imported."""
    env = {k: v for k, v in runner.os.environ.items() if not k.startswith("BRANDOS_")}
    env |= {"BRANDOS_CONFIG": str(tmp_path / "elsewhere"), "BRANDOS_HOME": str(tmp_path / "no-home"),
            "BRANDOS_BRANDS": str(tmp_path / "no-brands")}
    found = subprocess.run([sys.executable, str(PROJECT / "scripts" / "run_testset.py"), "--quiet"], cwd=tmp_path, env=env,
                           capture_output=True, text=True, timeout=120)
    assert found.returncode == 0, found.stdout + found.stderr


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
    assert {p.name for p in SAMPLES.iterdir() if p.is_dir()} == ALL_SAMPLES
    for name in ALL_SAMPLES:
        assert {p.name for p in (SAMPLES / name).iterdir()} >= {"design.svg", "values.yaml", "expected.yaml"}, name


def read_svg(text: str) -> dict:
    """What a design SVG says, in the terms of values.yaml: size, shape colours, every colour, text pairs and fonts.

    Each <text> declares the background it sits on and its use (data-bg, data-use, on it or a parent group); its own
    fill is the foreground. A shape marked data-use="ui" (a field edge, an icon) is a ui pair: its stroke, or its fill
    when it has no stroke, on its data-bg. Forms this reader cannot follow are refused (UNREADABLE), so nothing is missed silently.
    """
    for pattern, what in UNREADABLE:
        if found := pattern.search(text):
            raise ValueError(f"the SVG uses {what}: {found.group(0).strip()}")
    root = ET.fromstring(text)
    _, _, width, height = root.get("viewBox").split()
    shapes, pairs, fonts = set(), set(), set()

    def walk(element, inherited):
        here = {**inherited, **{k: element.get(k) for k in INHERITED if element.get(k) is not None}}
        tag = element.tag.removeprefix(SVG)
        if tag in SHAPES:
            painted = {here.get("fill", "#000000"), here.get("stroke", "none")} - {"none"}
            shapes.update(c.upper() for c in painted)
            if element.get("data-use") == "ui":
                stroke = here.get("stroke", "none")
                assert element.get("data-bg"), "a ui shape has no data-bg"
                pairs.add(((stroke if stroke != "none" else here.get("fill", "#000000")).upper(), element.get("data-bg").upper(), "ui"))
        if tag == "text":
            for key in ("fill", "data-bg", "data-use", "font-family", "font-size"):
                assert here.get(key), f"text {element.text!r} has no {key}"
            fg, bg, use = here["fill"].upper(), here["data-bg"].upper(), here["data-use"]
            assert use in ("text", "large_text"), f"text {element.text!r} has use {use}"
            size = float(here["font-size"])
            bold = here.get("font-weight", "400") in ("bold", "600", "700", "800", "900")
            assert use == "text" or size >= 24 or (bold and size >= 18.66), f"text {element.text!r} is too small for {use}"
            pairs.add((fg, bg, use))
            fonts.add(font_family(here["font-family"]))
        for child in element:
            walk(child, here)

    walk(root, {})
    every = shapes | {fg for fg, _, _ in pairs}
    for _, bg, _ in pairs:
        assert bg in shapes, f"no shape is painted {bg}, the background a text declares"
    return {"size": f"{width}x{height}", "shapes": shapes, "every": every, "pairs": pairs, "fonts": fonts}


def compare(values: Values, svg: dict) -> None:
    """values.yaml against its design: same size, every shape colour listed, no colour the design lacks, the same
    text pairs (foreground, background, use) and the same fonts. colors may leave out a colour used only as text."""
    listed = {normalize(c) for c in values.colors}
    pairs = {(p.foreground, p.background, p.use) for p in values.pairs}
    assert values.size == svg["size"]
    assert svg["shapes"] <= listed, f"shape colours missing from colors: {svg['shapes'] - listed}"
    assert listed | {c for p in pairs for c in p[:2]} == svg["every"]
    assert pairs == svg["pairs"], f"pairs differ: values only {pairs - svg['pairs']}, design only {svg['pairs'] - pairs}"
    assert {font_family(f) for f in values.fonts} == svg["fonts"]


def _values(name: str) -> Values:
    return Values.model_validate(yaml.safe_load((SAMPLES / name / "values.yaml").read_text(encoding="utf-8")))


@pytest.mark.parametrize("name", sorted(ALL_SAMPLES))
def test_values_were_read_from_the_design(name):
    """values.yaml is typed by hand from design.svg: its size, colours, pairs and fonts are the drawing's own."""
    text = (SAMPLES / name / "design.svg").read_text(encoding="utf-8")
    root = ET.fromstring(text)
    assert root.tag == f"{SVG}svg" and root.find(f"{SVG}title").text
    compare(_values(name), read_svg(text))


def test_a_swapped_pair_does_not_match_its_design():
    """Audit finding 5: a pair typed with foreground and background swapped is caught."""
    values = _values("approved-colour-misused")
    swapped = values.model_copy(update={"pairs": [p.model_copy(update={"foreground": p.background, "background": p.foreground})
                                                  if p.foreground == "#1D1A2B" else p for p in values.pairs]})
    with pytest.raises(AssertionError, match="pairs differ"):
        compare(swapped, read_svg((SAMPLES / "approved-colour-misused" / "design.svg").read_text(encoding="utf-8")))


@pytest.mark.parametrize(("planted", "what"), [
    ('<rect width="9" height="9" style="fill:#3E8E41"/>', "a style attribute"),
    ("<style>rect { fill: #3E8E41 }</style>", "a <style> element"),
    ('<linearGradient id="g"><stop offset="0" stop-color="#3E8E41"/></linearGradient>', "a gradient stop"),
    ('<rect width="9" height="9" fill="rgb(62, 142, 65)"/>', "an rgb() or hsl() colour"),
    ('<rect width="9" height="9" fill="green"/>', "a colour that is not #rrggbb or none"),
    ('<rect width="9" height="9" fill="#4A3B8F" opacity="0.5"/>', "opacity under 1"),
    ('<rect width="9" height="9" fill="#4A3B8F" fill-opacity=".5"/>', "opacity under 1"),
])
def test_svg_forms_the_reader_cannot_follow_are_refused(planted, what):
    text = (SAMPLES / "on-brand-post-a" / "design.svg").read_text(encoding="utf-8").replace("</svg>", planted + "</svg>")
    with pytest.raises(ValueError, match=re.escape(what)):
        read_svg(text)
