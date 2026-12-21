"""The designer brief (FR-P2-04, PLAN section 7 step 2): what a designer needs before starting project work.

Lane C. Pure: markdown or one offline HTML page; the CLI writes the file (`brandos project brief --out`).

Brand text is never markup. In Markdown, `_md` backslash-escapes every ASCII character that can open CommonMark or GFM
markup (links, images, autolinks, inline HTML, emphasis, code, tables, maths) and also every '.', '/', ':' and '@',
so a linkifier finds no scheme, domain or e-mail address; look-alike colons, slashes, dots and at-signs become numeric
character references. Ids (slugs) and colour values (validated hex) go in code spans. Proven: tests/test_projects_brief.py
checks the escaped text; the lane C audit rendered its payloads with markdown-it 3.0 (linkify and HTML on) and found no
link and no image. Other renderers are not tested. In HTML every brand string goes through `_e`, as in the brand book
(FR-BB-10): escaped, with '://' and '@' as character references, under a Content-Security-Policy that allows no fetch.

Neither function takes a person: the caller shows a brief only to a person policy.visible_projects lets see the
project (BR-P2-07; service.brief_view and brief_page, lane E).
"""
import html
import re
from collections import Counter

from ..models import BrandRef, Core, Item, MemoryEntry, Pattern, Project, Reference
from .contracts import SourcedPattern
from .references import newest_first

_MD_SPECIAL = re.compile(r"([\\`*_\[\]<>!|#~&@{}$.:/])")
_MD_LINE_START = re.compile(r"^([-+=])")
_MD_NUMBERED = re.compile(r"^(\d+)(\))")      # "1." is already broken: every '.' is escaped
# Characters a reader or a lenient linkifier may take for ':', '/', '.' or '@': shown as themselves, never as syntax.
_LOOK_ALIKES = re.compile("[\uff1a\ufe55\ufe13\u2236\ua789\u0589\u05c3\uff0f\u2215\u2044\u29f8\u2571"
                          "\uff0e\u3002\uff61\u2024\ufe52\uff20\ufe6b]")


# --- what the brief shows, for both formats ---------------------------------------------------------------------

def used_patterns(project: Project, patterns: list[SourcedPattern]) -> list[SourcedPattern]:
    """The project's own patterns, and the brand's whose channels meet the project's; every brand pattern when the
    project lists no channel. // OQ-P2-11 assumption"""
    wanted = set(project.channels)
    return [s for s in patterns if s.source == "project" or not wanted or wanted & set(s.pattern.channels)]


def approved_work(project: Project, work: list[MemoryEntry]) -> tuple[list[MemoryEntry], list[str]]:
    """(the project's approved work, newest first; one line per submission left out). A submission with two memory
    entries (a clone merge, ADR-015) is left out, as review references leave it out."""
    counts = Counter((e.project, e.submission) for e in work)
    mine = [e for e in work if e.project == project.id and e.outcome == "approved"]
    doubled = list(dict.fromkeys(e.submission for e in mine if counts[(e.project, e.submission)] > 1))
    shown = newest_first([e for e in mine if e.submission not in doubled])
    return shown, [f"{s}: {counts[(project.id, s)]} memory entries for one submission; run brandos validate" for s in doubled]


def _brand_line(core: Core, lineage: list[BrandRef]) -> str:
    """The brand and each parent with the version read, child first (slugs and versions: no markup possible)."""
    return ", from ".join(f"{b.id} {b.version}" for b in lineage) if lineage else f"{core.id} {core.version}"


# --- Markdown ---------------------------------------------------------------------------------------------------

def _md(value: object) -> str:
    """Brand text as Markdown text: nothing in it becomes a link, an image, HTML or emphasis."""
    lines = []
    for line in str(value).splitlines() or [""]:
        line = _MD_SPECIAL.sub(r"\\\1", line.strip())
        line = _LOOK_ALIKES.sub(lambda m: f"&#{ord(m.group(0))};", line)
        line = _MD_NUMBERED.sub(r"\1\\\2", _MD_LINE_START.sub(r"\\\1", line))
        lines.append(line)
    return "  \n  ".join(lines)  # a hard break, indented to stay inside its list item


def _code(slug: str) -> str:
    """An id or a validated value (slugs, hex colours, sizes): no backtick can occur in one."""
    return f"`{slug}`"


def _md_items(items: dict[str, Item], empty: str) -> list[str]:
    if not items:
        return [f"_{empty}_"]
    return [f"- {_code(k)} ({i.status}): {_md(i.value)}  \n  Why: {_md(i.reason)}" for k, i in items.items()]


def _md_refs(refs: list[Reference]) -> str:
    return "; ".join(f"{_md(r.note)} ({_md(r.ref)})" for r in refs)


def _md_pattern(s: SourcedPattern, core: Core) -> list[str]:
    p: Pattern = s.pattern
    where = "this project" if s.source == "project" else f"brand {s.holder}"
    colours = ", ".join(f"{_code(k)} {_code(core.colors[k].value)}" if k in core.colors else _code(k) for k in p.colors)
    fonts = ", ".join(f"{_code(k)} {_md(core.type[k].value)}" if k in core.type else _code(k) for k in p.fonts)
    out = [f"### {_md(p.name)} ({_code(p.id)})", "",
           f"- From {where}; {p.status}; engine {_code(p.engine)}; channels {', '.join(_code(c) for c in p.channels)}"
           + (f"; sizes {', '.join(_code(z) for z in p.sizes)}" if p.sizes else ""),
           f"- Why: {_md(p.reason)}",
           f"- Colours: {colours}",
           f"- Fonts: {fonts}"]
    for title, entries in (("Always", p.must), ("Free to choose", p.free), ("Avoid", p.avoid)):
        if entries:
            out.append(f"- {title}: " + "; ".join(_md(e) for e in entries))
    out.append(f"- Like this: {_md_refs(p.approved)}" if p.approved else "- Like this: no approved example yet")
    if p.discouraged:
        out.append(f"- Not like this: {_md_refs(p.discouraged)}")
    if p.rules:
        out.append(f"- Key rules: {', '.join(_code(r) for r in p.rules)}")
    return [*out, ""]


def brief_md(core: Core, lineage: list[BrandRef], project: Project, patterns: list[SourcedPattern],
             work: list[MemoryEntry]) -> str:
    """Goal, channels, strategy, voice, colours, fonts, art direction, the patterns the project uses (its own, and
    the brand's whose channels meet the project's; all of them when it lists none, // OQ-P2-11 assumption), each
    pattern's approved and discouraged examples, and the project's approved work so far (`work`). Every brand string
    is shown as text, never as Markdown that could become a link or an image. It takes no person: the caller shows
    it only to a person policy.visible_projects lets see the project (BR-P2-07)."""
    used = used_patterns(project, patterns)
    shown, left_out = approved_work(project, work)
    team = ", ".join(_code(t) for t in project.team) or "nobody else yet"
    dates = ", ".join(f"{word} {_md(day)}" for word, day in (("start", project.start), ("due", project.due)) if day)
    lines = [
        f"# Designer brief: {_md(project.name)}", "",
        f"Brand {_md(core.name)} ({_brand_line(core, lineage)}). Project {_code(project.id)} version {project.version}, "
        f"{project.status}. Lead {_code(project.lead)}; team {team}." + (f" Dates: {dates}." if dates else ""), "",
        "Every value below is approved. Use these exact values; nothing else is a brand value.", "",
        "## Goal", "", _md(project.goal) if project.goal else "_No goal written yet: ask the lead._", "",
        "## Channels", "",
        ", ".join(_code(c) for c in project.channels) if project.channels
        else "_None listed: every brand pattern below may be used._", "",
        "## Strategy", "", *_md_items(core.strategy, "none"), "",
        "## Voice", "", *_md_items(core.voice, "none"), "",
        "## Colours", "",
        *[f"- {_code(k)} {_code(c.value)}, {c.role} colour ({c.status}): {_md(c.reason)}" for k, c in core.colors.items()],
        "", "Approved pairs: " + "; ".join(f"{_code(p.foreground)} on {_code(p.background)} for {p.use}" for p in core.pairs), "",
        "## Fonts", "", *_md_items(core.type, "none"), "",
        "## Art direction", "", *_md_items(core.art, "No art direction approved yet."), "",
        "## Patterns this project uses", "",
    ]
    if used:
        for s in used:
            lines += _md_pattern(s, core)
    else:
        lines += ["_No pattern meets the project's channels. Ask the lead which pattern to follow._", ""]
    lines += ["## Approved project work so far", ""]
    if shown:
        lines += [f"- {_code(e.submission)}/{_code(e.revision)} {_code(e.pattern)} by {_code(e.submitted_by)}, approved by "
                  f"{_code(e.decided_by)} on {_md(e.date[:10])}: {_md(e.reason)}  \n  Files: "
                  + ", ".join(_md(f.name) for f in e.files) for e in shown]
    else:
        lines.append("_None yet._")
    lines += [f"- Left out: {_md(line)}" for line in left_out]
    return "\n".join(lines) + "\n"


# --- HTML -------------------------------------------------------------------------------------------------------

_CSP = "default-src 'none'; img-src data:; style-src 'unsafe-inline'"
_CSS = """
:root{--ink:#1b1b1a;--muted:#62625e;--line:#e3e2dc;--page:#fff;--wash:#f5f4ef}
*{box-sizing:border-box}
html{font:16px/1.6 system-ui,-apple-system,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;color:var(--ink);
background:var(--wash);-webkit-print-color-adjust:exact;print-color-adjust:exact}
body{margin:0}
main{background:var(--page);max-width:960px;margin:32px auto;padding:48px 40px;border-radius:6px}
h1{font-size:2.4rem;line-height:1.15;margin:0 0 .4rem}h2{font-size:1.5rem;margin:0 0 .8rem}
h3{font-size:1.15rem;margin:0 0 .3rem}
section{border-top:1px solid var(--line);padding-top:24px;margin-top:32px}
code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.9em}
.meta,.why{color:var(--muted);font-size:.9rem}.why{white-space:pre-line}
.value{white-space:pre-line}
.empty{color:var(--muted);font-style:italic}
ul{padding-left:1.2rem}li{margin:.3rem 0}
.dot{display:inline-block;width:.9rem;height:.9rem;border-radius:50%;border:1px solid rgba(0,0,0,.15);
vertical-align:-2px;margin-right:.25rem}
.pattern{border:1px solid var(--line);border-radius:6px;padding:1rem 1.2rem;margin-bottom:1rem}
.bad{color:var(--muted)}
@media print{html{background:#fff}main{margin:0;padding:0}section,.pattern{break-inside:avoid}}
"""


def _e(value: object) -> str:
    """Brand text for HTML text and attributes: escaped, and '://' and '@' as character references, so the page
    source holds no network URL and no CSS at-rule from brand text (the brand book's rule, FR-BB-10)."""
    return html.escape(str(value), quote=True).replace("://", "&#58;//").replace("@", "&#64;")


def _html_items(items: dict[str, Item], empty: str) -> str:
    if not items:
        return f'<p class="empty">{empty}</p>'
    return "<ul>" + "".join(f'<li><code>{_e(k)}</code> <span class="meta">{_e(i.status)}</span> '
                            f'<span class="value">{_e(i.value)}</span><div class="why">{_e(i.reason)}</div></li>'
                            for k, i in items.items()) + "</ul>"


def _dot(value: str) -> str:
    return f'<span class="dot" style="background:{_e(value)}"></span>'  # a validated #RRGGBB from the core


def _html_refs(refs: list[Reference]) -> str:
    return "".join(f"<li>{_e(r.note)} <code>{_e(r.ref)}</code></li>" for r in refs)


def _html_pattern(s: SourcedPattern, core: Core) -> str:
    p = s.pattern
    where = "this project" if s.source == "project" else f"brand {s.holder}"
    colours = ", ".join((_dot(core.colors[k].value) + f"<code>{_e(k)}</code> <code>{_e(core.colors[k].value)}</code>")
                        if k in core.colors else f"<code>{_e(k)}</code>" for k in p.colors)
    fonts = ", ".join(f"<code>{_e(k)}</code> {_e(core.type[k].value)}" if k in core.type else f"<code>{_e(k)}</code>"
                      for k in p.fonts)
    rows = "".join(f"<li>{title}: {_e('; '.join(entries))}</li>"
                   for title, entries in (("Always", p.must), ("Free to choose", p.free), ("Avoid", p.avoid)) if entries)
    examples = (f"<h4>Like this</h4><ul>{_html_refs(p.approved)}</ul>" if p.approved
                else '<p class="empty">No approved example yet.</p>')
    if p.discouraged:
        examples += f'<h4>Not like this</h4><ul class="bad">{_html_refs(p.discouraged)}</ul>'
    return (f'<article class="pattern"><h3>{_e(p.name)} <code>{_e(p.id)}</code></h3>'
            f'<p class="meta">From {_e(where)} &middot; {_e(p.status)} &middot; {_e(p.engine)} &middot; '
            f'{_e(", ".join(p.channels))}{" &middot; " + _e(", ".join(p.sizes)) if p.sizes else ""}</p>'
            f'<p class="why">{_e(p.reason)}</p><ul><li>Colours: {colours}</li><li>Fonts: {fonts}</li>{rows}'
            + (f"<li>Key rules: {_e(', '.join(p.rules))}</li>" if p.rules else "") + "</ul>"
            + examples
            + "</article>")


def brief_html(core: Core, lineage: list[BrandRef], project: Project, patterns: list[SourcedPattern],
               work: list[MemoryEntry]) -> str:
    """The same brief as one self-contained HTML page: every brand string escaped, no script, no external link or
    stylesheet (the book's rules, FR-BB-10). It takes no person: the caller shows it only to a person
    policy.visible_projects lets see the project (BR-P2-07)."""
    used = used_patterns(project, patterns)
    shown, left_out = approved_work(project, work)
    team = ", ".join(project.team) or "nobody else yet"
    dates = " &middot; ".join(f"{w} {_e(d)}" for w, d in (("start", project.start), ("due", project.due)) if d)
    colours = "".join(f"<li>{_dot(c.value)}<code>{_e(k)}</code> <code>{_e(c.value)}</code>, {_e(c.role)} colour "
                      f'<span class="meta">{_e(c.status)}</span><div class="why">{_e(c.reason)}</div></li>'
                      for k, c in core.colors.items())
    pairs = "; ".join(f"{_e(p.foreground)} on {_e(p.background)} for {_e(p.use)}" for p in core.pairs)
    work_items = "".join(
        f"<li><code>{_e(e.submission)}/{_e(e.revision)}</code> <code>{_e(e.pattern)}</code> by {_e(e.submitted_by)}, "
        f"approved by {_e(e.decided_by)} on {_e(e.date[:10])}: <span class=\"value\">{_e(e.reason)}</span>"
        f'<div class="meta">Files: {_e(", ".join(f.name for f in e.files))}</div></li>' for e in shown)
    work_items += "".join(f'<li class="bad">Left out: {_e(line)}</li>' for line in left_out)
    sections = [
        ("Goal", f'<p class="value">{_e(project.goal)}</p>' if project.goal else '<p class="empty">No goal written yet: ask the lead.</p>'),
        ("Channels", f"<p>{_e(', '.join(project.channels))}</p>" if project.channels
         else '<p class="empty">None listed: every brand pattern below may be used.</p>'),
        ("Strategy", _html_items(core.strategy, "none")),
        ("Voice", _html_items(core.voice, "none")),
        ("Colours", f"<ul>{colours}</ul><p>Approved pairs: {pairs}</p>"),
        ("Fonts", _html_items(core.type, "none")),
        ("Art direction", _html_items(core.art, "No art direction approved yet.")),
        ("Patterns this project uses", "".join(_html_pattern(s, core) for s in used)
         or '<p class="empty">No pattern meets the project&#39;s channels. Ask the lead which pattern to follow.</p>'),
        ("Approved project work so far", f"<ul>{work_items}</ul>" if work_items else '<p class="empty">None yet.</p>'),
    ]
    body = "".join(f"<section><h2>{title}</h2>{content}</section>" for title, content in sections)
    return ("<!DOCTYPE html>\n"
            '<html lang="en"><head><meta charset="utf-8">'
            f'<meta http-equiv="Content-Security-Policy" content="{_CSP}">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>{_e(project.name)}: designer brief</title><style>{_CSS}</style></head><body><main>"
            f"<h1>Designer brief: {_e(project.name)}</h1>"
            f'<p class="meta">Brand {_e(core.name)} ({_e(_brand_line(core, lineage))}) &middot; project '
            f"<code>{_e(project.id)}</code> version {project.version}, {_e(project.status)} &middot; lead "
            f"{_e(project.lead)} &middot; team {_e(team)}{' &middot; ' + dates if dates else ''}</p>"
            "<p>Every value below is approved. Use these exact values; nothing else is a brand value.</p>"
            f"{body}</main></body></html>\n")
