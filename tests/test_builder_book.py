"""Lane D: starter patterns and the brand book (FR-BB-08, FR-BB-10).

book_html must be self-contained (no URL with '://' except the SVG namespace, no script, link or @import), escape every
brand string, show every approved colour and pair with its contrast number, inline logo files, and keep pending
proposals apart from approved values (spec Part 2, lane D)."""
import base64
import re
from pathlib import Path

import pytest
import yaml

from brandos.builder.book import book_html
from brandos.builder.starter import starter_patterns
from brandos.color import contrast
from brandos.errors import BrandError
from brandos.models import BrandRef, ChangeSet, Core, Logo, Proposal
from brandos.store import Store

PROJECT = Path(__file__).resolve().parent.parent
SAMPLE = yaml.safe_load((PROJECT / "brands" / "sample" / "core.yaml").read_text())
CORE = Core.model_validate(SAMPLE)
RULES = Store().rules()
LINEAGE = [BrandRef(id="sample", version="1.0")]
SVG_NS = 'xmlns="http://www.w3.org/2000/svg"'
HOSTILE = '<script>alert(1)</script><link rel="stylesheet" href="https://evil.example/x.css"> @import url(x)'


def book(core: Core = CORE, pending=(), patterns=None, logo=None, files=None) -> str:
    return book_html(core, LINEAGE, list(pending), patterns, logo, files or {}, RULES)


def assert_self_contained(html: str) -> None:
    assert "://" not in html.replace(SVG_NS, "")
    lowered = html.lower()
    assert "<script" not in lowered and "<link" not in lowered and "@import" not in lowered
    assert "<iframe" not in lowered and "<object" not in lowered and "<embed" not in lowered
    assert not re.search(r"""\bsrc=["'](?!data:)""", html), "every src is an inlined data: image"


def section(html: str, anchor: str) -> str:
    start = html.index(f'<section id="{anchor}">')
    return html[start:html.index("</section>", start)]


def change_set(changes, cid: str = "p7", status: str = "open") -> ChangeSet:
    return ChangeSet.model_validate({"kind": "change_set", "id": cid, "changes": changes, "reason": "Warmer glow",
                                     "proposed_by": "agent", "created": "2026-12-19", "base_version": "1.0", "status": status})


# --- starter patterns (FR-BB-08) -----------------------------------------------------------------------------

def assert_valid_against(patterns, core: Core) -> None:
    """The checks Store.patterns applies to each pattern: colours, fonts and rules must exist (store.py)."""
    rule_ids = {r.id for r in RULES}
    for p in patterns.patterns:
        assert set(p.colors) <= set(core.colors), p.id
        assert set(p.fonts) <= set(core.type), p.id
        assert set(p.rules) <= rule_ids, p.id
    assert len({p.id for p in patterns.patterns}) == len(patterns.patterns)


def test_starter_patterns_are_the_three_jobs_and_valid_against_the_core():
    draft = starter_patterns(CORE)
    assert [p.id for p in draft.patterns] == ["social-post", "website-hero", "business-card"]
    assert_valid_against(draft, CORE)
    assert all(p.status == "experimental" for p in draft.patterns)  # a draft for a person to decide on
    assert "alert" not in {k for p in draft.patterns for k in p.colors}  # functional colours stay for errors


def test_starter_patterns_follow_a_core_with_other_keys():
    """A brand's own palette and type keys, not the sample's, end up in the draft."""
    data = {**SAMPLE,
            "colors": {"forest": {**SAMPLE["colors"]["lead"]}, "snow": {**SAMPLE["colors"]["paper"]},
                       "coal": {**SAMPLE["colors"]["ink"]}},
            "type": {"headline": SAMPLE["type"]["display"], "text": SAMPLE["type"]["body"]},
            "pairs": [{"foreground": "coal", "background": "snow", "use": "text"},
                      {"foreground": "snow", "background": "forest", "use": "text"}]}
    core = Core.model_validate(data)
    draft = starter_patterns(core)
    assert_valid_against(draft, core)
    hero = next(p for p in draft.patterns if p.id == "website-hero")
    assert any("forest with snow text" in m for m in hero.must)  # the button uses an approved pair on the lead
    assert set(hero.colors) == {"forest", "snow", "coal"} and set(hero.fonts) == {"headline", "text"}


def test_every_colour_a_must_line_names_is_in_the_patterns_colours():
    """The audit's core: the only text pair uses a functional colour, so the pattern must list it (store.py refuses a
    pattern naming a colour it does not list only for colors, but a maker reads the must lines)."""
    data = {**SAMPLE, "colors": {"lead": SAMPLE["colors"]["lead"], "alert": SAMPLE["colors"]["alert"],
                                 "paper": {**SAMPLE["colors"]["paper"], "role": "functional"}},
            "pairs": [{"foreground": "paper", "background": "lead", "use": "text"}], "type": {"x": SAMPLE["type"]["display"]}}
    core = Core.model_validate(data)
    for p in starter_patterns(core).patterns:
        named = {k for line in p.must + p.free for k in core.colors if re.search(rf"\b{k}\b", line)}
        assert named <= set(p.colors), (p.id, named - set(p.colors))
    sample = starter_patterns(CORE)  # with brand pairs available, functional pairs are not named at all
    assert all("alert" not in line for p in sample.patterns for line in p.must)


def test_starter_patterns_need_type():
    with pytest.raises(BrandError, match="type"):
        starter_patterns(CORE.model_copy(update={"type": {}}))


# --- the book: approved values --------------------------------------------------------------------------------

def test_the_book_holds_every_approved_colour_and_pair_with_its_contrast_number():
    colours = section(book(), "colours")
    for c in CORE.colors.values():
        assert c.value in colours
    for p in CORE.pairs:
        ratio = int(contrast(CORE.colors[p.foreground].value, CORE.colors[p.background].value) * 100) / 100
        assert f"{p.foreground} on {p.background}</strong>" in colours
        assert f"{ratio:.2f}:1" in colours
    assert "meets WCAG AA minimum 4.5:1" in colours  # no Config in the signature: the floor is labelled as the default
    assert "may be stricter" in colours


def test_the_book_shows_strategy_voice_type_and_art():
    html = book(CORE.model_copy(update={"art": {"medium": CORE.strategy["promise"].model_copy(update={"value": "Ink drawing"})}}))
    for item in [*CORE.strategy.values(), *CORE.voice.values(), *CORE.type.values()]:
        assert item.value.replace("'", "&#x27;") in html
    assert "Ink drawing" in section(html, "art")


def test_voice_examples_are_listed_one_per_line():
    voice = {**CORE.voice, "examples": CORE.voice["tone"].model_copy(update={"value": "First line. | Second line. | Third."})}
    examples = section(book(CORE.model_copy(update={"voice": voice})), "voice")
    assert "<li>First line.</li><li>Second line.</li><li>Third.</li>" in examples


def test_the_book_lists_every_must_pass_rule_and_the_patterns_key_rules():
    patterns = starter_patterns(CORE)
    rules = section(book(patterns=patterns), "rules")
    assert all(r.id in rules for r in RULES if r.level == "must_pass")
    assert all(rid in rules for p in patterns.patterns for rid in p.rules)


def test_the_book_shows_patterns():
    html = section(book(patterns=starter_patterns(CORE)), "patterns")
    assert "Social post" in html and "Website hero" in html and "Business card" in html


# --- the book: self-contained and escaped ---------------------------------------------------------------------

def test_the_book_is_self_contained():
    html = book(patterns=starter_patterns(CORE))
    assert html.startswith("<!DOCTYPE html>")
    assert_self_contained(html)
    assert "default-src 'none'" in html  # the browser itself refuses any fetch


def hostile_core() -> Core:
    data = yaml.safe_load(yaml.safe_dump(SAMPLE))
    data["name"] = HOSTILE
    data["strategy"]["positioning"]["value"] = HOSTILE
    data["voice"]["tone"]["value"] = HOSTILE
    data["type"]["display"]["value"] = "Evil'; } body { background: url(https://evil.example/x) } /*"
    data["colors"]["lead"]["reason"] = HOSTILE
    data["competitors"][0]["name"] = HOSTILE
    return Core.model_validate(data)


def test_every_brand_string_is_escaped():
    core = hostile_core()
    patterns = starter_patterns(core).model_copy(update={"patterns": [
        starter_patterns(core).patterns[0].model_copy(update={"name": "<b>x</b>", "must": [HOSTILE]})]})
    pending = [Proposal(id="p1", path="voice.tone", old_value="a", new_value=HOSTILE, reason="<i>why</i>",
                        proposed_by="<agent>", created="2026-12-19")]
    html = book(core, pending=pending, patterns=patterns)
    assert_self_contained(html)
    assert "<b>x</b>" not in html and "<i>why</i>" not in html and "<agent>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "evil.example/x)" not in html.split("<style>")[1].split("</style>")[0]  # no brand text in the style sheet


def test_escaping_keeps_urls_readable_as_text():
    """'://' and '@' become character references: the page shows them, the source holds no URL."""
    html = book(hostile_core())
    assert "https&#58;//evil.example" in html and "&#64;import" in html


# --- the book: logo -------------------------------------------------------------------------------------------

LOGO = Logo.model_validate({"schema_version": 1, "min_size_px": 24, "clear_space": 0.25, "versions": [
    {"id": "full", "kind": "full-color", "file": "full.svg", "colors": ["lead"], "background": "paper"},
    {"id": "rev", "kind": "reversed", "file": "rev.png", "colors": ["paper"], "background": "lead"},
    {"id": "gone", "kind": "one-color", "file": "gone.svg", "colors": ["ink"]}]})


def test_logo_files_are_inlined_as_data_images_with_sizes():
    full = f'<svg {SVG_NS}><script>alert(1)</script><rect fill="#1F5C4A"/></svg>'.encode()
    png = b"\x89PNG\r\n\x1a\n" + b"\x01" * 40
    html = book(logo=LOGO, files={"full.svg": full, "rev.png": png})
    logo = section(html, "logo")
    assert f'src="data:image/svg+xml;base64,{base64.b64encode(full).decode()}"' in logo
    assert f'src="data:image/png;base64,{base64.b64encode(png).decode()}"' in logo
    assert "gone.svg is missing" in logo
    assert "24 px" in logo and "0.25 &times; the logo&#x27;s height" not in logo and "0.25 &times;" in logo
    assert_self_contained(html)  # an SVG's own <script> stays inside base64 in an <img>, where it cannot run


def test_no_logo_says_so():
    assert "No logo yet" in section(book(), "logo")


# --- the book: pending proposals apart ------------------------------------------------------------------------

def test_pending_proposals_are_listed_apart_and_never_as_approved():
    pending = [change_set([{"op": "set", "path": "colors.glow", "value": "#E9A43E", "old": "#E8A33D"},
                           {"op": "remove", "path": "colors.alert"},
                           {"op": "replace", "path": "pairs", "value": [{"foreground": "ink", "background": "paper", "use": "text"}]}]),
               Proposal(id="p8", path="type.body", old_value="Inter", new_value="Atkinson", reason="Readability",
                        proposed_by="agent", created="2026-12-19"),
               change_set([{"op": "set", "path": "colors.lead", "value": "#ABCDEF"}], cid="p2", status="rejected")]
    html = book(pending=pending)
    waiting = section(html, "pending")
    before = html[:html.index('<section id="pending">')]
    assert "p7" in waiting and "#E9A43E" in waiting and "colors.alert" in waiting and "Atkinson" in waiting
    assert "#E9A43E" not in before and "Atkinson" not in before  # pending values never appear among approved ones
    assert "p2" not in waiting and "#ABCDEF" not in html          # a decided proposal is not pending
    assert CORE.colors["alert"].value in section(html, "colours")  # the approved value stays until approval


def test_nothing_pending_says_so():
    assert "Nothing is waiting" in section(book(), "pending")


def test_a_sub_brand_book_names_its_lineage():
    html = book_html(CORE.model_copy(update={"extends": "parent"}), [BrandRef(id="sample", version="1.0"),
                     BrandRef(id="parent", version="2.1")], [], None, None, {}, RULES)
    assert "sample 1.0 extends parent 2.1" in html
