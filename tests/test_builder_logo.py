"""Lane D: the logo brief, check_logo on bytes, and rival warnings (FR-BB-07, FR-BB-11, BR-BB-04).

check_logo takes the bytes Store.logo_files read and must stay safe and fast on hostile SVG (spec Part 2, lane D)."""
import time
from pathlib import Path

import pytest
import yaml

from brandos.builder import logo as logo_mod
from brandos.builder.logo import check_logo, logo_brief
from brandos.builder.rivals import rival_warnings
from brandos.models import REQUIRED_LOGO_KINDS, Core, Logo, Rival
from brandos.store import Store

PROJECT = Path(__file__).resolve().parent.parent
CORE = Core.model_validate(yaml.safe_load((PROJECT / "brands" / "sample" / "core.yaml").read_text()))
LEAD, INK, PAPER = CORE.colors["lead"].value, CORE.colors["ink"].value, CORE.colors["paper"].value
NS = 'xmlns="http://www.w3.org/2000/svg"'
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def svg(body: str) -> bytes:
    return f'<svg {NS} viewBox="0 0 10 10">{body}</svg>'.encode()


GOOD = svg(f'<rect width="10" height="10" fill="{LEAD}"/>')


def record(**sizes) -> Logo:
    """Three versions, one per required kind, with both sizes set unless overridden."""
    return Logo.model_validate({"schema_version": 1, "min_size_px": 24, "clear_space": 0.25, **sizes, "versions": [
        {"id": "full", "kind": "full-color", "file": "full.svg", "colors": ["lead"]},
        {"id": "mono", "kind": "one-color", "file": "mono.svg", "colors": ["ink"]},
        {"id": "rev", "kind": "reversed", "file": "rev.png", "colors": ["paper"], "background": "lead"}]})


def files(full: bytes = GOOD) -> dict[str, bytes]:
    return {"full.svg": full, "mono.svg": svg(f'<path d="M0 0h1" fill="{INK}"/>'), "rev.png": PNG}


def errors(result) -> list[str]:
    return [f.message for f in result.findings if f.severity == "error"]


RULE_IDS = {r.id for r in Store().rules()}


# --- check_logo: the passing case and what it still leaves to a person ----------------------------------------

def test_a_complete_logo_in_brand_colours_passes():
    result = check_logo(CORE, record(), files())
    assert result.passed and errors(result) == []
    assert {"simple-mark", "protect-logo-space"} <= set(result.judge) <= RULE_IDS
    assert any("rev.png" in line and "person" in line for line in result.person)  # PNG colours are not read by code


def test_brand_colours_match_in_any_hex_spelling():
    """#rgb, lower case and opaque #rrggbbaa all name the same colour; the check compares normalised values."""
    short = svg('<rect fill="#fff"/>')
    core = CORE.model_copy(update={"colors": {**CORE.colors, "white": CORE.colors["paper"].model_copy(update={"value": "#FFFFFF"})}})
    for full in (short, svg(f'<rect fill="{LEAD.lower()}"/>'), svg(f'<rect fill="{LEAD}ff"/>'), svg('<rect fill="rgb(31, 92, 74)"/>')):
        assert check_logo(core, record(), files(full)).passed, full


# --- check_logo: what it must report --------------------------------------------------------------------------

def test_a_listed_file_missing_from_the_bytes_is_reported():
    given = files()
    del given["mono.svg"]
    result = check_logo(CORE, record(), given)
    assert not result.passed and any("mono.svg" in m and "missing" in m for m in errors(result))


def test_a_jpeg_is_refused_by_content_not_by_name():
    result = check_logo(CORE, record(), files(b"\xff\xd8\xff\xe0" + b"\x00" * 64))
    assert not result.passed and any("full.svg" in m and "JPEG" in m for m in errors(result))


def test_a_file_whose_content_differs_from_its_name_is_reported():
    result = check_logo(CORE, record(), files(PNG))
    assert not result.passed and any("named .svg but holds PNG" in m for m in errors(result))


OFF_BRAND = "#123456"


@pytest.mark.parametrize("body", [
    f'<rect fill="{OFF_BRAND}"/>',
    f'<rect fill="{LEAD}" stroke="{OFF_BRAND}"/>',
    f'<rect style="fill: {OFF_BRAND}"/>',
    f'<rect fill="{LEAD}" style="stroke:{OFF_BRAND.lower()} !important; stroke-width: 2"/>',
    f'<style>.a {{ fill: {OFF_BRAND}; }}</style><rect class="a"/>',
    f'<style><![CDATA[ .a {{ stroke: {OFF_BRAND} }} ]]></style><rect fill="{LEAD}" class="a"/>',
    f'<defs><linearGradient id="g"><stop offset="0" stop-color="{OFF_BRAND}"/></linearGradient></defs><rect fill="url(#g)"/>',
    f'<g fill="{LEAD}"><g><rect fill="{OFF_BRAND}"/></g></g>',
    f'<rect fill="url(#missing) {OFF_BRAND}"/>',
    '<rect fill="rgb(18, 52, 86)"/>',
], ids=["fill", "stroke", "style-fill", "style-stroke", "sheet-fill", "sheet-cdata-stroke", "gradient-stop", "nested",
        "url-fallback", "rgb"])
def test_each_off_brand_fill_and_stroke_is_reported(body):
    result = check_logo(CORE, record(), files(svg(body)))
    assert not result.passed and any(OFF_BRAND in m and "full.svg" in m for m in errors(result)), result.findings
    assert any(f.rule == "use-approved-values" for f in result.findings)


def test_every_distinct_off_brand_colour_is_reported_once():
    body = '<rect fill="#123456"/><rect fill="#123456"/><rect stroke="#654321" fill="none"/>'
    found = errors(check_logo(CORE, record(), files(svg(body))))
    assert sum("#123456" in m for m in found) == 1 and sum("#654321" in m for m in found) == 1


def test_a_shape_with_no_fill_paints_svg_default_black():
    """SVG fills a shape black when nothing sets a fill; that black is not the brand's ink."""
    result = check_logo(CORE, record(), files(svg('<path d="M0 0h5v5z"/>')))
    assert any("#000000" in m and "default" in m for m in errors(result))
    assert check_logo(CORE, record(), files(svg(f'<g fill="{LEAD}"><path d="M0 0h5v5z"/></g>'))).passed


def test_colours_that_are_never_painted_are_not_reported():
    """Mask and clip shapes are not drawn, so their colours (often white or black) are not brand colours."""
    body = (f'<defs><mask id="m"><rect fill="#FFFFFF"/></mask><clipPath id="c"><circle r="3"/></clipPath></defs>'
            f'<rect fill="{LEAD}" mask="url(#m)" clip-path="url(#c)"/><rect fill="none" stroke="currentColor" color="{LEAD}"/>')
    assert check_logo(CORE, record(), files(svg(body))).passed


@pytest.mark.parametrize("value", ["red", "hsl(120, 50%, 50%)", "#1F5C4A80", "rgba(31, 92, 74, 0.5)"])
def test_a_colour_code_cannot_read_is_an_error_not_a_pass(value):
    result = check_logo(CORE, record(), files(svg(f'<rect fill="{value}"/>')))
    assert not result.passed and any("cannot be checked" in m for m in errors(result))


@pytest.mark.parametrize("kind", REQUIRED_LOGO_KINDS)
def test_each_missing_required_kind_is_reported(kind):
    rec = record()
    rec = rec.model_copy(update={"versions": [v for v in rec.versions if v.kind != kind]})
    result = check_logo(CORE, rec, files())
    assert not result.passed and [m for m in errors(result) if kind in m and "no " in m]


def test_no_logo_record_reports_every_kind_and_both_sizes():
    found = errors(check_logo(CORE, None, {}))
    assert all(any(f"no {kind} version" in m for m in found) for kind in REQUIRED_LOGO_KINDS)
    assert any("minimum size" in m for m in found) and any("clear space" in m for m in found)


@pytest.mark.parametrize("unset, words", [({"min_size_px": None}, "minimum size"), ({"clear_space": None}, "clear space")])
def test_unset_sizes_are_reported(unset, words):
    result = check_logo(CORE, record(**unset), files())
    assert not result.passed and errors(result) == [m for m in errors(result) if words in m] != []


def test_a_version_naming_a_colour_the_brand_lacks_is_reported():
    """The store checks colours when a person adds a version; an inherited logo can outlive a colour."""
    core = CORE.model_copy(update={"colors": {k: c for k, c in CORE.colors.items() if k != "ink"},
                                   "pairs": [p for p in CORE.pairs if "ink" not in (p.foreground, p.background)]})
    result = check_logo(core, record(), files())
    assert any("'ink'" in m for m in errors(result))


def test_every_finding_cites_a_loaded_rule():
    results = [check_logo(CORE, None, {}), check_logo(CORE, record(), files(svg('<rect fill="red"/><path d="M0"/>'))),
               check_logo(CORE, record(), files(b"GIF89a")), check_logo(CORE, record(), files(b"<html/>"))]
    assert {f.rule for r in results for f in r.findings} <= RULE_IDS


# --- check_logo: hostile SVG ----------------------------------------------------------------------------------

def _timed(data: bytes):
    start = time.perf_counter()
    result = check_logo(CORE, record(), files(data))
    return result, time.perf_counter() - start


def test_entity_expansion_is_refused_within_a_second():
    entities = "".join(f'<!ENTITY e{i} "{f"&e{i - 1};" * 10 if i else "lol"}">' for i in range(10))
    bomb = f'<?xml version="1.0"?><!DOCTYPE svg [{entities}]><svg {NS}><text>&e9;</text></svg>'.encode()
    result, took = _timed(bomb)
    assert took < 1.0 and not result.passed and any("DOCTYPE" in m for m in errors(result))


def test_an_external_entity_is_never_read():
    xxe = f'<?xml version="1.0"?><!DOCTYPE svg [<!ENTITY x SYSTEM "file:///etc/passwd">]><svg {NS}><text>&x;</text></svg>'
    result = check_logo(CORE, record(), files(xxe.encode()))
    assert not result.passed and not any("root:" in f.message for f in result.findings)


def test_a_25_mb_file_returns_within_a_second():
    huge = svg(f'<rect fill="{LEAD}"/>' * (25 * 1024 * 1024 // 22))
    assert len(huge) >= 25 * 1024 * 1024
    result, took = _timed(huge)
    assert took < 1.0 and not result.passed and any("bytes" in m for m in errors(result))


def test_a_file_just_under_the_size_cap_is_stopped_by_the_element_cap_within_a_second():
    many = svg(f'<rect fill="{LEAD}"/>' * ((logo_mod.MAX_SVG_BYTES - 200) // 22))
    assert len(many) <= logo_mod.MAX_SVG_BYTES
    result, took = _timed(many)
    assert took < 1.0 and any("elements" in m for m in errors(result))


def test_deep_nesting_is_refused():
    deep = svg("<g>" * (logo_mod.MAX_SVG_DEPTH + 5) + "</g>" * (logo_mod.MAX_SVG_DEPTH + 5))
    assert any("deeper" in m for m in errors(check_logo(CORE, record(), files(deep))))


@pytest.mark.parametrize("data", [b"<svg", b"<svg xmlns='x'><rect></svg>", b"<html><body/></html>", b"\x1f\x8b\x08\x00", b""])
def test_malformed_or_foreign_bytes_are_errors_not_crashes(data):
    result = check_logo(CORE, record(), files(data))
    assert not result.passed and any("full.svg" in m for m in errors(result))


# --- the brief ------------------------------------------------------------------------------------------------

def test_the_brief_names_the_brand_positioning_colours_rivals_and_kinds():
    rival = Rival(schema_version=1, id="northlight", name="Northlight", lead_color="#1D3F8F", positioning="Light for all")
    brief = logo_brief(CORE, [rival])
    assert CORE.name in brief and CORE.strategy["positioning"].value in brief
    assert all(c.value in brief for c in CORE.colors.values())
    assert all(kind in brief for kind in REQUIRED_LOGO_KINDS)
    # rival records and core competitors without a folder are both named, as things to stand apart from
    assert "Northlight" in brief and all(c.name in brief for c in CORE.competitors)
    assert "never a template" in brief  # BR-BB-04
    assert "minimum size" in brief.lower() and "clear space" in brief.lower()


def test_the_brief_keeps_brand_text_on_one_line_per_entry():
    """Multi-line brand values must not break the Markdown list or table the designer reads."""
    strategy = {**CORE.strategy, "positioning": CORE.strategy["positioning"].model_copy(update={"value": "Line one\n# Not a heading"})}
    brief = logo_brief(CORE.model_copy(update={"strategy": strategy}), [])
    assert "\n# Not a heading" not in brief and "Line one # Not a heading" in brief


# --- rival warnings (FR-BB-11) --------------------------------------------------------------------------------

def rival(rid: str, name: str, lead: str) -> Rival:
    return Rival(schema_version=1, id=rid, name=name, lead_color=lead)


def test_rival_warnings_name_unmatched_rivals_and_competitors():
    warnings = rival_warnings(CORE, [rival("northlight", "Northlight", "#1D3F8F")])
    assert any("northlight" in w and "matches no competitor" in w for w in warnings)
    assert all(any(c.name in w and "no rival folder" in w for w in warnings) for c in CORE.competitors)


def test_matching_rivals_give_no_warning_and_names_match_case_and_spacing_insensitively():
    rivals = [rival("a", "rival  a", "#1D3F8F"), rival("b", "Rival B", "#D9482B"), rival("c", "RIVAL C", "#222222")]
    assert rival_warnings(CORE, rivals) == []


def test_a_rival_whose_lead_differs_from_its_competitor_entry_is_reported():
    rivals = [rival("a", "Rival A", "#000099"), rival("b", "Rival B", "#D9482B"), rival("c", "Rival C", "#222222")]
    assert rival_warnings(CORE, rivals) == [
        "rival 'a' (Rival A) has lead colour #000099, but core.yaml lists #1D3F8F; the colour check uses core.yaml"]


def test_two_folders_for_one_rival_are_reported():
    rivals = [rival("a", "Rival A", "#1D3F8F"), rival("a2", "Rival A", "#1D3F8F"), rival("b", "Rival B", "#D9482B"),
              rival("c", "Rival C", "#222222")]
    assert rival_warnings(CORE, rivals) == ["rival folders 'a' and 'a2' both name Rival A; keep one"]
