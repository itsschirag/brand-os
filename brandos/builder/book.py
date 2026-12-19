"""The brand book (FR-BB-10). Lane D.

One HTML page that works offline and prints cleanly. Safety, in order of reliance:
- every brand string goes through `_e`, which HTML-escapes it and also breaks '://' and '@', so brand text can never
  form a network URL, a tag or an @import in the page source;
- colours reach CSS only as validated #RRGGBB values, and a font name only when it is plain letters and spaces;
- logo files are inlined as base64 `data:` images in <img>, where an SVG cannot run script or load anything;
- a Content-Security-Policy that allows no network fetch backs all of this up.
"""
import base64
import html
import re

from ..checks import MIN_COMPETITOR_DISTANCE, MIN_CONTRAST, font_family  # WCAG AA defaults: no Config here
from ..color import contrast, distance
from ..models import AnyProposal, BrandRef, ChangeSet, Color, Core, Item, Logo, Pattern, Patterns, Rule
from .contracts import VOICE_KEYS, VOICE_SEPARATOR
from .logo import file_type

_SAFE_FONT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,59}$")
_MIME = {"svg": "image/svg+xml", "png": "image/png"}
_LOGO_HEIGHT = 64  # px the logo is drawn at, so clear space can be drawn to scale


def _e(value: object) -> str:
    """Escape brand text for HTML text and attributes. '://' and '@' become character references, so the page
    source holds no network URL and no CSS at-rule from brand text, while the reader sees the text unchanged."""
    return html.escape(str(value), quote=True).replace("://", "&#58;//").replace("@", "&#64;")


def _ink(background: str) -> str:
    """Black or white, whichever reads better on the colour (for labels drawn on swatches)."""
    return "#111111" if contrast("#111111", background) >= contrast("#FFFFFF", background) else "#FFFFFF"


def _ratio(fg: str, bg: str) -> str:
    return f"{int(contrast(fg, bg) * 100) / 100:.2f}:1"  # truncated, as checks.py reports it


def _font_css(value: str, fallback: str) -> str:
    """A CSS font stack using the brand's family when it is installed locally; nothing is downloaded."""
    family = font_family(value)
    return f"'{family}', {fallback}" if _SAFE_FONT.fullmatch(family) else fallback


def _status(item: Item) -> str:
    return f'<span class="status status-{item.status}">{_e(item.status)}</span>'


def _section(anchor: str, number: int, title: str, body: str, intro: str = "") -> str:
    lead = f'<p class="intro">{intro}</p>' if intro else ""
    return (f'<section id="{anchor}"><header class="section-head"><span class="num">{number:02d}</span>'
            f"<h2>{title}</h2></header>{lead}{body}</section>")


def _items(items: dict[str, Item]) -> str:
    rows = "".join(f'<div class="item"><div class="item-key">{_e(k)} {_status(i)}</div>'
                   f'<div class="item-value">{_e(i.value)}</div><div class="why">{_e(i.reason)}</div></div>'
                   for k, i in items.items())
    return f'<div class="items">{rows}</div>'


# --- sections ---------------------------------------------------------------------------------------------------

def _cover(core: Core, lineage: list[BrandRef]) -> str:
    lead = next(c.value for c in core.colors.values() if c.role == "lead")
    on_lead = next((core.colors[p.foreground].value for p in core.pairs
                    if p.use == "text" and core.colors[p.background].value == lead), _ink(lead))
    chain = " extends ".join(f"{_e(b.id)} {_e(b.version)}" for b in lineage)
    chain = f" Read from: {chain}." if len(lineage) > 1 else ""
    family = f"; part of {_e(core.extends)}" if core.extends else ""
    return (f'<header class="cover" style="background:{lead};color:{on_lead}"><div class="wrap">'
            f'<p class="eyebrow">Brand book</p><h1>{_e(core.name)}</h1>'
            f'<p class="cover-meta">Brand <code>{_e(core.id)}</code>, version {_e(core.version)}{family}. '
            f"{chain}</p></div></header>")


def _contents(sections: list[tuple[str, str]]) -> str:
    links = "".join(f'<li><a href="#{a}"><span class="num">{i:02d}</span> {t}</a></li>'
                    for i, (a, t) in enumerate(sections, 1))
    return (f'<nav class="contents" aria-label="Contents"><ol>{links}</ol>'
            '<p class="note">Every value in this book is approved. Changes still waiting for a person are listed '
            'at the end, apart from the brand.</p></nav>')


def _strategy(core: Core) -> str:
    s = core.strategy
    head = (f'<blockquote class="position">{_e(s["positioning"].value)}</blockquote>'
            f'<div class="why center">{_e(s["positioning"].reason)} {_status(s["positioning"])}</div>')
    rest = {k: v for k, v in s.items() if k != "positioning"}
    return head + _items(rest)


def _voice(core: Core) -> str:
    if not core.voice:
        return '<p class="empty">No voice is approved yet.</p>'
    out = []
    for key, item in core.voice.items():
        parts = [p for p in item.value.split(VOICE_SEPARATOR) if p.strip()] if key in VOICE_KEYS else [item.value]
        if key == "examples":
            body = "".join(f"<li>{_e(p)}</li>" for p in parts)
            body = f'<ul class="examples">{body}</ul>'
        elif key in VOICE_KEYS:
            body = '<ul class="chips">' + "".join(f'<li class="chip chip-{_e(key)}">{_e(p)}</li>' for p in parts) + "</ul>"
        else:
            body = f'<div class="item-value">{_e(item.value)}</div>'
        out.append(f'<div class="voice-row"><div class="item-key">{_e(key)} {_status(item)}</div>{body}'
                   f'<div class="why">{_e(item.reason)}</div></div>')
    return "".join(out)


def _rgb(value: str) -> str:
    return ", ".join(str(int(value[i:i + 2], 16)) for i in (1, 3, 5))


def _swatch(key: str, c: Color) -> str:
    return (f'<figure class="swatch"><div class="chip-big" style="background:{c.value};color:{_ink(c.value)}">'
            f'<span>{_e(c.role)}</span></div><figcaption><strong>{_e(key)}</strong> {_status(c)}'
            f'<code class="hex">{c.value}</code><span class="rgb">RGB {_rgb(c.value)}</span>'
            f'<span class="why">{_e(c.reason)}</span></figcaption></figure>')


def _colors(core: Core) -> str:
    order = {"lead": 0, "support": 1, "neutral": 2, "functional": 3}
    swatches = "".join(_swatch(k, c) for k, c in sorted(core.colors.items(), key=lambda kv: order[kv[1].role]))
    pairs = []
    for p in core.pairs:
        fg, bg = core.colors[p.foreground].value, core.colors[p.background].value
        need = MIN_CONTRAST[p.use]
        ok = contrast(fg, bg) >= need
        pairs.append(f'<div class="pair"><div class="pair-sample" style="background:{bg};color:{fg}">'
                     f'<span class="pair-big">Aa</span><span>Text set in {_e(p.foreground)} on {_e(p.background)}</span>'
                     f'</div><div class="pair-meta"><strong>{_e(p.foreground)} on {_e(p.background)}</strong>'
                     f'<span>{_e(p.use.replace("_", " "))}</span><span class="ratio">{_ratio(fg, bg)}</span>'
                     f'<span class="{"pass" if ok else "fail"}">{"meets" if ok else "below"} WCAG AA minimum {need}:1</span></div></div>')
    body = (f'<div class="swatches">{swatches}</div><h3>Approved pairs</h3>'
            '<p class="intro">Set text only in these pairs. The number is the WCAG contrast ratio, measured from the '
            'approved values, shown against the WCAG 2.2 AA minimum for that use. The company&#x27;s own settings '
            '(brandos.toml) may be stricter; <code>brandos validate</code> checks the pairs against those.</p>'
            f'<div class="pairs">{"".join(pairs)}</div>')
    if core.competitors:
        lead = next(c.value for c in core.colors.values() if c.role == "lead")
        rows = "".join(f'<tr><td>{_e(r.name)}</td><td><span class="dot" style="background:{r.lead_color}"></span>'
                       f'<code>{r.lead_color}</code></td><td>{distance(lead, r.lead_color):.1f}</td></tr>'
                       for r in core.competitors)
        body += ('<h3>Rivals to stand apart from</h3><p class="intro">Their lead colours, and how far our lead is from '
                 f'each (OKLab distance; under {MIN_COMPETITOR_DISTANCE:g} reads as the same colour). Never use these '
                 'as brand colours.</p><table class="rivals"><thead><tr><th>Rival</th><th>Lead colour</th>'
                 f'<th>Distance from our lead</th></tr></thead><tbody>{rows}</tbody></table>')
    return body


def _type(core: Core) -> str:
    if not core.type:
        return '<p class="empty">No type is approved yet.</p>'
    out = []
    for key, item in core.type.items():
        stack = _font_css(item.value, "Georgia, serif" if key == "display" else "system-ui, sans-serif")
        size = "2.4rem" if key == "display" else "1.15rem"
        out.append(f'<div class="type-row"><div class="item-key">{_e(key)} {_status(item)}</div>'
                   f'<div class="type-name">{_e(item.value)}</div>'
                   f'<div class="type-sample" style="font-family:{_e(stack)};font-size:{size}">'
                   'The quick brown fox jumps over the lazy dog 0123456789</div>'
                   f'<div class="why">{_e(item.reason)}</div></div>')
    return ("".join(out) + '<p class="note">Samples use the font only when it is installed on this computer; this '
            "book downloads nothing. A person confirms each font's licence covers every use (licensed-fonts-only).</p>")


def _art(core: Core) -> str:
    return _items(core.art) if core.art else '<p class="empty">No art direction is approved yet.</p>'


def _logo(core: Core, logo: Logo | None, files: dict[str, bytes]) -> str:
    if logo is None or not logo.versions:
        return '<p class="empty">No logo yet. A person adds each version with <code>brandos logo add</code>.</p>'
    pad = round((logo.clear_space or 0) * _LOGO_HEIGHT)
    cards = []
    for v in logo.versions:
        bg = core.colors[v.background].value if v.background in core.colors else "#FFFFFF"
        data = files.get(v.file)
        kind = file_type(data) if data is not None else None
        if kind in _MIME:
            src = f"data:{_MIME[kind]};base64,{base64.b64encode(data).decode('ascii')}"
            art = (f'<div class="clear" style="padding:{pad}px"><img src="{src}" alt="{_e(v.id)} logo" '
                   f'style="height:{_LOGO_HEIGHT}px"></div>')
        else:
            art = f'<p class="empty">{_e(v.file)} {"is missing" if data is None else "cannot be shown"}.</p>'
        used = ", ".join(_e(k) for k in v.colors) or "not listed"
        cards.append(f'<figure class="logo-card"><div class="logo-stage" style="background:{bg}">{art}</div>'
                     f'<figcaption><strong>{_e(v.kind)}</strong> <code>{_e(v.file)}</code>'
                     f'<span>Colours: {used}{"; on " + _e(v.background) if v.background else ""}</span>'
                     f'{"<span>" + _e(v.note) + "</span>" if v.note else ""}</figcaption></figure>')
    size = f"{logo.min_size_px} px" if logo.min_size_px else "not set yet"
    space = f"{logo.clear_space:g} &times; the logo's height on every side" if logo.clear_space else "not set yet"
    return (f'<div class="logo-rules"><div><span class="label">Minimum size</span><strong>{size}</strong></div>'
            f'<div><span class="label">Clear space</span><strong>{space}</strong></div></div>'
            f'<div class="logos">{"".join(cards)}</div><p class="note">The dashed line marks the clear space. '
            "Keep it empty in every layout.</p>")


def _list(title: str, entries: list[str], cls: str) -> str:
    if not entries:
        return ""
    return f'<div class="{cls}"><h4>{title}</h4><ul>{"".join(f"<li>{_e(x)}</li>" for x in entries)}</ul></div>'


def _pattern(p: Pattern, core: Core) -> str:
    chips = "".join(f'<span class="dot" style="background:{core.colors[k].value}" title="{_e(k)}"></span>'
                    for k in p.colors if k in core.colors)
    refs = "".join(f"<li>{_e(r.note)} <code>{_e(r.ref)}</code></li>" for r in p.approved)
    refs += "".join(f'<li class="bad">Not like this: {_e(r.note)} <code>{_e(r.ref)}</code></li>' for r in p.discouraged)
    return (f'<article class="pattern"><header><h3>{_e(p.name)}</h3><span class="status status-{_e(p.status)}">'
            f'{_e(p.status)}</span></header><p class="meta">{_e(p.engine)} &middot; {_e(", ".join(p.channels))}'
            f'{" &middot; " + _e(", ".join(p.sizes)) if p.sizes else ""}</p><p class="why">{_e(p.reason)}</p>'
            f'<p class="meta">Colours {chips} {_e(", ".join(p.colors))} &middot; Fonts {_e(", ".join(p.fonts))}</p>'
            f'<div class="rules-cols">{_list("Always", p.must, "must")}{_list("Free to choose", p.free, "free")}'
            f'{_list("Avoid", p.avoid, "avoid")}</div>'
            f'{"<ul class=refs>" + refs + "</ul>" if refs else ""}'
            f'{"<p class=meta>Key rules: " + _e(", ".join(p.rules)) + "</p>" if p.rules else ""}</article>')


def _patterns(core: Core, patterns: Patterns | None) -> str:
    if patterns is None or not patterns.patterns:
        return ('<p class="empty">No patterns yet. A person starts them with <code>brandos patterns start</code>.</p>')
    return "".join(_pattern(p, core) for p in patterns.patterns)


def _rule(r: Rule) -> str:
    who = {"code": "checked by code", "ai": "judged by AI, confirmed by a person", "human": "judged by a person"}[r.judge]
    return (f'<li><strong>{_e(r.rule)}</strong> <span class="meta">{_e(r.id)} &middot; {who}</span>'
            f'<div class="why">{_e(r.check)}</div></li>')


def _rules(rules: list[Rule], patterns: Patterns | None) -> str:
    must = [r for r in rules if r.level == "must_pass"]
    by_id = {r.id: r for r in rules}
    key_ids = list(dict.fromkeys(i for p in (patterns.patterns if patterns else []) for i in p.rules))
    key = [by_id[i] for i in key_ids if i in by_id and by_id[i].level != "must_pass"]
    out = ('<h3>Must pass</h3><p class="intro">Work that breaks one of these is not used.</p>'
           f'<ul class="rule-list">{"".join(_rule(r) for r in must)}</ul>')
    if key:
        out += ('<h3>Key rules of the patterns</h3>'
                f'<ul class="rule-list">{"".join(_rule(r) for r in key)}</ul>')
    return out


def _change(c) -> str:
    if c.op == "set":
        old = f"{_e(c.old)} &rarr; " if c.old else ""
        return f"<li>Set <code>{_e(c.path)}</code>: {old}<strong>{_e(c.value)}</strong></li>"
    if c.op == "add":
        return f"<li>Add <code>{_e(c.path)}</code>: <strong>{_e(c.item.value)}</strong></li>"
    if c.op == "remove":
        return f"<li>Remove <code>{_e(c.path)}</code></li>"
    if c.path == "pairs":
        named = ", ".join(f"{p.foreground} on {p.background} ({p.use})" for p in c.value)
    else:
        named = ", ".join(f"{r.name} {r.lead_color}" for r in c.value)
    return f"<li>Replace <code>{_e(c.path)}</code> with: {_e(named)}</li>"


def _pending(pending: list[AnyProposal]) -> str:
    waiting = [p for p in pending if p.status == "open"]
    if not waiting:
        return '<p class="empty">Nothing is waiting for a decision.</p>'
    out = []
    for p in waiting:
        if isinstance(p, ChangeSet):
            body = f'<ul>{"".join(_change(c) for c in p.changes)}</ul>'
        else:
            body = (f"<ul><li>Set <code>{_e(p.path)}</code>: {_e(p.old_value)} &rarr; "
                    f"<strong>{_e(p.new_value)}</strong></li></ul>")
        out.append(f'<article class="proposal"><header><code>{_e(p.id)}</code> <span>{_e(p.reason)}</span></header>'
                   f'{body}<p class="meta">Proposed by {_e(p.proposed_by)} on {_e(p.created)}. Not approved.</p></article>')
    return "".join(out)


# --- the page ---------------------------------------------------------------------------------------------------

_CSP = "default-src 'none'; img-src data:; style-src 'unsafe-inline'"

_CSS = """
:root{--ink:#1b1b1a;--muted:#62625e;--line:#e3e2dc;--page:#fff;--wash:#f5f4ef}
*{box-sizing:border-box}
html{font:16px/1.6 system-ui,-apple-system,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;color:var(--ink);
background:var(--wash);-webkit-print-color-adjust:exact;print-color-adjust:exact}
body{margin:0}
.wrap{max-width:1040px;margin:0 auto;padding:0 40px}
h1,h2,h3{font-family:HEADING;line-height:1.15;font-weight:600;margin:0}
h1{font-size:clamp(2.6rem,7vw,4.8rem);letter-spacing:-.02em;margin:.2em 0 .3em}
h2{font-size:2rem}h3{font-size:1.25rem;margin:2.2rem 0 .6rem}h4{font-size:.8rem;text-transform:uppercase;
letter-spacing:.08em;color:var(--muted);margin:0 0 .4rem}
code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.9em}
.cover{padding:120px 0 80px}
.eyebrow{text-transform:uppercase;letter-spacing:.14em;font-size:.8rem;opacity:.85;margin:0}
.cover-meta{max-width:640px;opacity:.9;margin:0}
main{background:var(--page);max-width:1120px;margin:-32px auto 64px;padding:56px 40px;border-radius:6px;
box-shadow:0 1px 3px rgba(0,0,0,.06)}
.contents ol{list-style:none;padding:0;margin:0 0 1rem;display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));
gap:.4rem 1.5rem}
.contents a{color:var(--ink);text-decoration:none;border-bottom:1px solid var(--line)}
.num{font-variant-numeric:tabular-nums;color:var(--muted);font-size:.85rem;margin-right:.4rem}
section{padding:56px 0 8px;border-top:1px solid var(--line);margin-top:48px}
.section-head{display:flex;align-items:baseline;gap:.6rem;margin-bottom:1.2rem}
.intro{color:var(--muted);max-width:680px;margin:.2rem 0 1.2rem}
.note{color:var(--muted);font-size:.9rem;margin-top:1.2rem}
.empty{color:var(--muted);font-style:italic}
.why{color:var(--muted);font-size:.9rem;white-space:pre-line}
.center{text-align:center}
.position{font-family:HEADING;font-size:clamp(1.6rem,3.5vw,2.4rem);line-height:1.25;text-align:center;
max-width:820px;margin:1rem auto .6rem;white-space:pre-line}
.items{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:1rem;margin-top:2rem}
.item,.voice-row,.type-row{border:1px solid var(--line);border-radius:6px;padding:1rem 1.2rem}
.voice-row,.type-row{margin-bottom:1rem}
.item-key{font-size:.8rem;text-transform:uppercase;letter-spacing:.08em;color:var(--muted);margin-bottom:.35rem}
.item-value{font-size:1.1rem;white-space:pre-line;margin-bottom:.4rem}
.status{display:inline-block;font-size:.68rem;letter-spacing:.06em;text-transform:uppercase;padding:.05rem .45rem;
border-radius:99px;border:1px solid var(--line);color:var(--muted);vertical-align:middle;margin-left:.3rem}
.status-locked{border-color:#1b1b1a;color:#1b1b1a}
.chips{list-style:none;padding:0;margin:.2rem 0 .5rem;display:flex;flex-wrap:wrap;gap:.4rem}
.chip{border:1px solid var(--line);border-radius:99px;padding:.15rem .7rem;background:var(--wash)}
.chip-avoid{text-decoration:line-through;text-decoration-color:#b3261e}
.examples{padding-left:1.1rem;margin:.3rem 0 .6rem}.examples li{margin:.25rem 0;font-size:1.05rem}
.swatches{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:1.2rem}
.swatch{margin:0;border:1px solid var(--line);border-radius:6px;overflow:hidden}
.chip-big{height:120px;display:flex;align-items:flex-end;padding:.6rem .8rem;font-size:.75rem;
text-transform:uppercase;letter-spacing:.08em}
.swatch figcaption{padding:.7rem .8rem;display:flex;flex-direction:column;gap:.15rem}
.swatch .status{align-self:flex-start;margin-left:0}
.hex{font-size:1rem}.rgb{color:var(--muted);font-size:.8rem}
.pairs{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:1rem}
.pair{border:1px solid var(--line);border-radius:6px;overflow:hidden}
.pair-sample{padding:1.1rem 1.2rem;display:flex;align-items:center;gap:1rem}
.pair-big{font-family:HEADING;font-size:2.4rem;line-height:1}
.pair-meta{display:flex;flex-wrap:wrap;gap:.3rem .9rem;padding:.6rem 1.2rem;font-size:.85rem;align-items:baseline}
.ratio{font-variant-numeric:tabular-nums;font-weight:600}
.pass{color:#1e6b3a}.fail{color:#b3261e;font-weight:600}
.dot{display:inline-block;width:.9rem;height:.9rem;border-radius:50%;border:1px solid rgba(0,0,0,.15);
vertical-align:-2px;margin-right:.2rem}
table{border-collapse:collapse;width:100%;font-size:.95rem}
th,td{text-align:left;padding:.5rem .6rem;border-bottom:1px solid var(--line)}
th{font-size:.75rem;text-transform:uppercase;letter-spacing:.08em;color:var(--muted);font-weight:600}
.type-name{font-size:1.1rem;font-weight:600}.type-sample{margin:.5rem 0;line-height:1.3}
.logo-rules{display:flex;gap:2.5rem;margin-bottom:1.4rem}
.label{display:block;font-size:.75rem;text-transform:uppercase;letter-spacing:.08em;color:var(--muted)}
.logos{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:1.2rem}
.logo-card{margin:0;border:1px solid var(--line);border-radius:6px;overflow:hidden}
.logo-stage{min-height:220px;display:flex;align-items:center;justify-content:center;padding:1.5rem}
.clear{outline:1px dashed rgba(127,127,127,.8);display:inline-block;line-height:0;max-width:100%}
.clear img{max-width:100%;width:auto}
.logo-card figcaption{padding:.7rem .9rem;display:flex;flex-direction:column;gap:.15rem;font-size:.9rem}
.pattern{border:1px solid var(--line);border-radius:6px;padding:1.2rem 1.4rem;margin-bottom:1.2rem}
.pattern header{display:flex;align-items:center;gap:.6rem}.pattern h3{margin:0}
.meta{color:var(--muted);font-size:.85rem}
.rules-cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:1rem;margin-top:.8rem}
.rules-cols ul{padding-left:1.1rem;margin:0}.rules-cols li{margin:.2rem 0}
.avoid h4{color:#b3261e}
.refs{font-size:.9rem;padding-left:1.1rem}.refs .bad{color:var(--muted)}
.rule-list{list-style:none;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:.8rem}
.rule-list li{border-left:3px solid var(--line);padding:.2rem 0 .2rem .8rem}
.proposal{border:1px dashed #b07d1a;background:#fffaf0;border-radius:6px;padding:1rem 1.2rem;margin-bottom:1rem}
.proposal header{display:flex;gap:.6rem;align-items:baseline}
.pending-head{background:#fff3d6;border-radius:6px;padding:.6rem 1rem;color:#6b4a00}
footer.colophon{max-width:1120px;margin:0 auto 48px;padding:0 40px;color:var(--muted);font-size:.85rem}
@media (max-width:640px){.wrap,main{padding-left:20px;padding-right:20px}main{padding-top:32px}}
@media print{html{background:#fff}main{box-shadow:none;margin:0;padding:0 0 0}.contents{display:none}
section{break-before:page;border-top:0;margin-top:0;padding-top:0}.swatch,.pair,.pattern,.logo-card,.item,
.proposal{break-inside:avoid}.cover{padding:80px 0 60px}}
"""


def book_html(core: Core, lineage: list[BrandRef], pending: list[AnyProposal], patterns: Patterns | None,
              logo: Logo | None, logo_files: dict[str, bytes], rules: list[Rule]) -> str:
    """One self-contained HTML page: no network URL, no external font or script; logo files (from
    Store.logo_files) inlined. Name, strategy, voice with examples, colours with approved pairs and contrast numbers,
    type, art, logo versions with clear space and minimum size, patterns, and the rules a designer must know. Every
    value from the approved core; pending proposals listed apart. All brand text HTML-escaped (FR-BB-10)."""
    display = core.type.get("display")
    heading = _font_css(display.value, "Georgia, 'Times New Roman', serif") if display else "Georgia, serif"
    parts = [
        ("strategy", "Strategy", _strategy(core), "Who the brand is for, what it stands for and what it promises."),
        ("voice", "Voice", _voice(core), "How the brand sounds, with lines written in its voice."),
        ("colours", "Colours", _colors(core), "Use these exact values. Nothing else is a brand colour."),
        ("type", "Type", _type(core), ""),
        ("art", "Art direction", _art(core), ""),
        ("logo", "Logo", _logo(core, logo, logo_files), ""),
        ("patterns", "Patterns", _patterns(core, patterns), "How the brand looks for each recurring job."),
        ("rules", "Rules every designer must know", _rules(rules, patterns), ""),
        ("pending", "Waiting for a person",
         '<p class="pending-head">These changes are proposed, not approved. Nothing in them is part of the brand '
         "until a person approves it with <code>brandos approve</code>.</p>" + _pending(pending), ""),
    ]
    sections = "".join(_section(a, i, t, body, intro) for i, (a, t, body, intro) in enumerate(parts, 1))
    css = _CSS.replace("HEADING", heading)
    return ("<!DOCTYPE html>\n"
            f'<html lang="en"><head><meta charset="utf-8">'
            f'<meta http-equiv="Content-Security-Policy" content="{_CSP}">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>{_e(core.name)} brand book</title><style>{css}</style></head><body>"
            f"{_cover(core, lineage)}<main>{_contents([(a, t) for a, t, _, _ in parts])}{sections}</main>"
            f'<footer class="colophon">Made by Brand OS from <code>{_e(core.id)}</code> version {_e(core.version)}. '
            "Print this page to make a PDF.</footer></body></html>\n")
