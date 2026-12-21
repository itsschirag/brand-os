"""Lane C: the designer brief (FR-P2-04, PLAN section 7 step 2; spec-phase2-projects.md, "C exits when").

brief_md and brief_html are pure: they get the resolved core, the lineage, the project, the patterns the project sees
(brand and project, sourced, as patterns.merge_patterns gives them) and the brand's memory entries. Brand strings are
text, never markup: a hostile brand name or project goal must not become a link, an image, a tag or a fetch.
"""
import html
import re
from pathlib import Path

import pytest
import yaml

from brandos.models import Basis, BrandRef, Core, MemoryEntry, Patterns, Project, SubmittedFile
from brandos.projects import brief
from brandos.projects.contracts import SourcedPattern

PROJECT = Path(__file__).resolve().parent.parent
LINEAGE = [BrandRef(id="sample", version="1.0")]
SVG_NS = "http://www.w3.org/2000/svg"
BASIS = Basis(brand="sample", lineage=LINEAGE, project="spring", project_version=1, brandos_version="0.5.0.dev0",
              rules_sha256="b" * 64)
FILE = SubmittedFile(name="poster.svg", sha256="c" * 64, bytes=120)
HOSTILE = ('<script>alert(1)</script> [click](https://evil.example/x) ![img](http://evil.example/a.png) '
           '<img src=x onerror=alert(1)> www.evil.example a@evil.example @import url(evil.css); </style> **bold** `tick`')


def _core(**change) -> Core:
    data = yaml.safe_load((PROJECT / "tests/core.yaml").read_text(encoding="utf-8"))
    data["art"] = {"medium": {"value": "Ink drawing on warm paper", "status": "flexible", "reason": "Feels handmade"}}
    return Core.model_validate({**data, **change})


def _patterns(**project_change) -> list[SourcedPattern]:
    """The sample brand's two patterns (repair-tip-post on instagram and linkedin, product-page-hero on web) and one
    project pattern on print."""
    found = Patterns.model_validate(yaml.safe_load((PROJECT / "brands/sample/patterns.yaml").read_text(encoding="utf-8")))
    own = found.patterns[0].model_dump()
    own.update({"id": "spring-flyer", "name": "Spring flyer", "channels": ["print"],
                "approved": [{"ref": "refs/flyer-a.svg", "note": "The calm flyer"}], "discouraged": [], **project_change})
    return ([SourcedPattern(pattern=p, source="brand", holder="sample") for p in found.patterns]
            + [SourcedPattern(pattern=Patterns.model_validate({"schema_version": 1, "version": "0.1", "patterns": [own]}).patterns[0],
                              source="project", holder="spring")])


def _project(**change) -> Project:
    return Project.model_validate({"schema_version": 1, "id": "spring", "name": "Spring campaign",
                                   "goal": "Launch the spring lamp\nto repair fans", "channels": ["instagram"],
                                   "lead": "chirag", "team": ["priya", "sam"], "start": "2027-01-04", "due": "2027-03-01",
                                   "version": 2, **change})


def _work(project: str, sid: str, outcome: str = "approved", day: int = 1, reason: str | None = None,
          pattern: str = "repair-tip-post") -> MemoryEntry:
    return MemoryEntry(project=project, submission=sid, revision="r2", pattern=pattern, pattern_source="brand",
                       submitted_by="priya", decided_by="chirag", outcome=outcome, reason=reason or f"{project}/{sid}",
                       date=f"2026-12-{day:02d}T10:00:00.000000+00:00", basis=BASIS, files=[FILE])


WORK = [_work("spring", "s1", day=3, reason="The reference look"), _work("spring", "s2", "rejected", day=4, reason="Too busy"),
        _work("autumn", "s1", day=5, reason="Autumn only"), _work("spring", "s3", day=8, reason="Newer look")]


def _both(core=None, project=None, patterns=None, work=WORK) -> dict[str, str]:
    """The brief in each format, as the text a person reads."""
    args = (core or _core(), LINEAGE, project or _project(), _patterns() if patterns is None else patterns, work)
    md = brief.brief_md(*args)
    page = brief.brief_html(*args)
    return {"md": re.sub(r"\\(.)", r"\1", md), "html": html.unescape(re.sub(r"<[^>]+>", " ", page))}


@pytest.mark.parametrize("form", ["md", "html"])
def test_the_brief_names_what_a_designer_needs(form):
    text = _both()[form]
    core = _core()
    for wanted in ("Spring campaign", "Launch the spring lamp", "to repair fans", "instagram",       # goal, channels
                   core.strategy["promise"].value, core.strategy["audience"].value,                   # strategy
                   core.voice["tone"].value, core.voice["avoid"].value,                               # voice
                   *(c.value for c in core.colors.values()),                                          # colours
                   core.type["display"].value, core.type["body"].value,                               # fonts
                   "Ink drawing on warm paper",                                                       # art
                   "repair-tip-post", "spring-flyer",                                                 # patterns
                   "Switch swap: one step", "Glow background, three steps", "The calm flyer",         # examples
                   "The reference look", "Newer look", "poster.svg",                                  # approved work
                   "chirag", "priya", "2027-03-01", "sample 1.0"):
        assert wanted in text, wanted


@pytest.mark.parametrize("form", ["md", "html"])
def test_the_brief_lists_the_patterns_by_channel_and_the_projects_own(form):
    """// OQ-P2-11 assumption: the project's own patterns, and the brand's whose channels meet the project's."""
    text = _both(work=[])[form]
    assert "repair-tip-post" in text and "spring-flyer" in text and "product-page-hero" not in text
    web = _both(project=_project(channels=["web"]), work=[])[form]
    assert "product-page-hero" in web and "repair-tip-post" not in web and "spring-flyer" in web


@pytest.mark.parametrize("form", ["md", "html"])
def test_every_brand_pattern_when_the_project_lists_no_channel(form):
    text = _both(project=_project(channels=[]), work=[])[form]
    assert all(p in text for p in ("repair-tip-post", "product-page-hero", "spring-flyer"))
    assert "every brand pattern below may be used" in text


@pytest.mark.parametrize("form", ["md", "html"])
def test_no_pattern_for_the_channels_says_so(form):
    text = _both(project=_project(channels=["tv"]), patterns=_patterns()[:2])[form]
    assert "No pattern meets the project's channels" in text


@pytest.mark.parametrize("form", ["md", "html"])
def test_only_the_projects_approved_work_is_listed_newest_first(form):
    text = _both()[form]
    assert "Too busy" not in text and "Autumn only" not in text
    assert text.index("Newer look") < text.index("The reference look")
    empty = _both(work=[])[form]
    assert "None yet." in empty


@pytest.mark.parametrize("form", ["md", "html"])
def test_a_doubled_submission_is_left_out_with_the_reason(form):
    """A clone merge (ADR-015): the brief, like a review, never shows either entry of a doubled submission."""
    text = _both(work=[*WORK, _work("spring", "s1", "rejected", day=9, reason="Other clone")])[form]
    assert "The reference look" not in text and "Other clone" not in text and "Newer look" in text
    assert "s1: 2 memory entries for one submission" in text


def test_missing_goal_and_art_are_said_plainly():
    text = _both(core=_core(art={}), project=_project(goal=None))["md"]
    assert "No goal written yet" in text and "No art direction approved yet." in text


def _hostile():
    return _core(name=HOSTILE), _project(goal=HOSTILE + "\nsecond line", name="Spring <b>launch</b> [x](https://e.example)")


def test_brief_html_is_self_contained_and_escapes_every_brand_string():
    core, project = _hostile()
    patterns = _patterns(reason=HOSTILE, must=[HOSTILE])
    work = [_work("spring", "s1", reason=HOSTILE)]
    page = brief.brief_html(core, LINEAGE, project, patterns, work)
    assert page.startswith("<!DOCTYPE html>") and "Content-Security-Policy" in page and "default-src 'none'" in page
    assert "://" not in page.replace(SVG_NS, "")
    for banned in ("<script", "<link", "@import", "<img", "<b>", "<a "):
        assert banned not in page.lower(), banned
    assert page.lower().count("<style>") == 1 and page.lower().count("</style>") == 1
    seen = html.unescape(page)
    assert HOSTILE in seen and "Spring <b>launch</b> [x](https://e.example)" in seen   # shown as text, word for word


def test_brief_md_never_turns_brand_text_into_markup():
    core, project = _hostile()
    patterns = _patterns(reason=HOSTILE, must=[HOSTILE], approved=[{"ref": "https://evil.example/a.png", "note": HOSTILE}])
    work = [_work("spring", "s1", reason=HOSTILE)]
    text = brief.brief_md(core, LINEAGE, project, patterns, work)
    assert "://" not in text and "www." not in text.lower()
    assert not re.search(r"(?<!\\)[\[\]<>!@*]", text)   # no link, image, tag, autolink or emphasis can open
    unescaped = text.replace("\\`", "")
    assert all(re.fullmatch(r"[a-z0-9#A-F._-]+", span) for span in re.findall(r"`([^`\n]*)`", unescaped))  # ids we wrote
    assert "`" not in re.sub(r"`[^`\n]*`", "", unescaped)
    shown = re.sub(r"\\(.)", r"\1", text)
    assert HOSTILE in shown and "Spring <b>launch</b> [x](https://e.example)" in shown


def test_brief_md_keeps_a_multi_line_value_inside_its_list_item():
    text = brief.brief_md(_core(), LINEAGE, _project(), _patterns(), [_work("spring", "s1", reason="One\n# Two\n- three")])
    [line] = [n for n, line in enumerate(text.splitlines()) if "One" in line]
    following = text.splitlines()[line + 1: line + 3]
    assert following == ["  \\# Two  ", "  \\- three  "]


def _text_only(page: str) -> str:
    """What a reader sees with no stylesheet: the tags and the style block gone."""
    return html.unescape(re.sub(r"<[^>]+>", "\n", re.sub(r"<style>.*?</style>", "", page, flags=re.S)))


def test_html_examples_are_labelled_in_words_not_by_colour():
    """Lane C audit: approved and discouraged examples sit under their own headings, as in the Markdown, so the page
    reads right without CSS, in print and to a screen reader."""
    page = brief.brief_html(_core(), LINEAGE, _project(), _patterns(), [])
    text = _text_only(page)
    like, unlike = text.index("Like this"), text.index("Not like this")
    approved, discouraged = text.index("Switch swap: one step"), text.index("Glow background, three steps")
    assert like < approved < unlike < discouraged
    assert "<h4>Like this</h4>" in page and "<h4>Not like this</h4>" in page
    md = brief.brief_md(_core(), LINEAGE, _project(), _patterns(), [])
    assert re.search(r"^- Like this: Switch swap", md, re.M) and re.search(r"^- Not like this: Glow background", md, re.M)
    flyer = text[text.index("Spring flyer"):]
    assert "The calm flyer" in flyer and "Not like this" not in flyer   # no heading for an empty list


# The lane C audit's payloads (md_render.py, md_one.py): every one must come out with no character that a CommonMark
# or GFM renderer, or a linkifier, could read as a URL, domain, e-mail address, tag, maths or emphasis.
MD_PAYLOADS = [
    "<script>alert(1)</script>", "[x](https://evil.example)", "![i](http://evil.example/a.png)", "<http://evil.example>",
    "www.evil.example", "WWW.EVIL.EXAMPLE/x", "evil.example", "a@evil.example", "mailto:a@evil.example",
    "[ref]: http://evil.example", "[x][ref]", "&#60;img src=x&#62;", "javascript:alert(1)", "data:text/html,<b>x</b>",
    "`code`", "**b** __b__ *i* _i_ ~~s~~", "| a | b |", "ftp://evil.example", "http:\\/\\/evil.example",
    "evil\uff0eexample", "\uff57\uff57\uff57.evil.example", "https\uff1a//evil.example", "evil.example/path?x=1",
    "http://127.0.0.1", "$x^2$", "$$\\Huge X$$", "Visit evil.com today", "see //evil.com/x", "mail a.b@evil.com",
    "ip 10.0.0.1/x", "evil.co.uk", "http\uff1a\uff0f\uff0fevil\u3002com", "x//evil.com", "a\uff20evil\uff0ecom",
]


@pytest.mark.parametrize("payload", MD_PAYLOADS)
def test_brief_md_breaks_every_link_shape(payload):
    text = brief.brief_md(_core(), LINEAGE, _project(goal=payload), [], [])
    goal = text.split("## Goal\n\n", 1)[1].split("\n\n## ", 1)[0]
    assert not re.search(r"(?<!\\)[.:/@$\[\]<>!*_`|~]", goal), goal          # every ASCII marker is escaped
    assert not re.search("[\uff1a\uff0f\uff0e\u3002\uff20]", goal), goal    # look-alikes are character references
    # a renderer resolves our character references (an unescaped '&#n;') and the backslash escapes, nothing else
    shown = re.sub(r"\\(.)", r"\1", re.sub(r"(?<!\\)&#(\d+);", lambda m: chr(int(m.group(1))), goal))
    assert shown == payload                                                      # and the reader sees it word for word
