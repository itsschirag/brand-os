"""The logo step (FR-BB-07). Lane D. Logo files change only through a person (ADR-009); the store reads them.

check_logo reads SVG with xml.parsers.expat (the only XML parser the builder allow-table permits, ADR-011), treats
every file as hostile and fails closed: whatever it cannot check with certainty is an error, never a pass.
- Safety: a size cap before parsing, no DOCTYPE or entity declaration (so no expansion and no external entity),
  no processing instruction, and caps on nesting depth and element count while parsing.
- Certainty: only plain SVG elements are read (an allow-list; animation, images, filters and foreign content are
  refused); every <style> in the file applies to every element; CSS with comments, escapes or at-rules is refused;
  a colour below full opacity is refused; a <use> into a mask or clip path is refused; and a shape whose fill only
  a complex style-sheet selector could set is refused, since it may be SVG's default black.
"""
import re
import xml.parsers.expat as expat

from ..color import distance, normalize
from ..models import REQUIRED_LOGO_KINDS, Core, Finding, Logo, LogoVersion, Rival
from .contracts import Check

# Bounds for one SVG. A logo is a few kilobytes; these leave room for detailed marks and stop hostile files early.
MAX_SVG_BYTES = 2 * 1024 * 1024
MAX_SVG_DEPTH = 100
MAX_SVG_ELEMENTS = 50_000
MAX_USE_NESTING = 32

# The rules a person judges for every logo (rules/design.yaml); code cannot see whether a mark is simple.
LOGO_JUDGE = ["simple-mark", "protect-logo-space", "show-in-real-use", "recognizable-without-name"]
LOGO_PERSON = "A person judges the mark at 16 px, in one colour, reversed, and in real uses before it is approved."

KIND_NEEDS = {
    "full-color": "the main version, in brand colours",
    "one-color": "one brand colour only, for stamps, embossing and single-colour print",
    "reversed": "light on a dark brand colour, for dark backgrounds",
}

_SVG_NS = "http://www.w3.org/2000/svg"
_XLINK_NS = "http://www.w3.org/1999/xlink"
# Elements whose painting code can read exactly. Anything else (animate, set, image, foreignObject, filter, fe*,
# switch, a, ...) is refused: it can change or hide colour in ways a static read cannot follow.
_ALLOWED = {"svg", "g", "defs", "symbol", "use", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon",
            "text", "tspan", "textpath", "lineargradient", "radialgradient", "stop", "clippath", "mask", "pattern",
            "marker", "title", "desc", "metadata", "style"}
_PAINT = ("fill", "stroke", "stop-color", "flood-color", "lighting-color")
_OPACITY = ("opacity", "fill-opacity", "stroke-opacity", "stop-opacity")
_EFFECTS = {"filter": "none", "mix-blend-mode": "normal"}  # property: the only value that changes nothing
_PROPS = set(_PAINT) | set(_OPACITY) | set(_EFFECTS)
_NOT_A_COLOR = {"none", "transparent"}
_UNPAINTED = {"mask", "clippath"}            # their content shapes other paint, it is never painted itself
_NOT_DIRECT = {"defs", "symbol"}             # their content is painted only through <use>
# Shapes painted with the inherited fill, which is black when nothing sets one.
_FILLED = {"path", "rect", "circle", "ellipse", "polygon", "polyline", "text", "tspan", "textpath"}
_RGB = re.compile(r"rgba?\(\s*([^)]*)\)", re.IGNORECASE)
_PROPERTY = re.compile(r"[A-Za-z-]+")
_IMPORTANT = re.compile(r"!\s*important$", re.IGNORECASE)
_SIMPLE_SELECTOR = re.compile(r"^([A-Za-z][\w-]*|\*)?((?:[.#][A-Za-z_][\w-]*)*)$")


class _Refused(Exception):
    """The SVG broke a safety bound; parsing stops at once."""


def _flat(value: str) -> str:
    return " ".join(value.split())


def _shown(value: str, most: int) -> str:
    """Text from a file, safe to quote in a finding: one line, no control or invisible characters, cut short."""
    return "".join(c if c.isprintable() else "?" for c in _flat(value))[:most]


# --- the brief ------------------------------------------------------------------------------------------------

def logo_brief(core: Core, rivals: list[Rival]) -> str:
    """A Markdown brief from the approved core for a designer or AI tool: name, positioning, voice, colours, art,
    rivals to stand apart from, required versions (REQUIRED_LOGO_KINDS), minimum size and clear space (FR-BB-07).
    Rival work is named as evidence to stand apart from, never as a template (BR-BB-04)."""
    lines = [f"# Logo brief: {_flat(core.name)}", "",
             f"Brand `{core.id}`, version {core.version}. Every value below is approved; use them exactly.", ""]

    lines += ["## What the brand stands for", ""]
    for key, item in core.strategy.items():
        lines.append(f"- **{key.capitalize()}:** {_flat(item.value)}")
    lines.append("")

    if core.voice:
        lines += ["## Voice", "", "The mark should feel like the brand sounds:", ""]
        lines += [f"- **{key}:** {_flat(item.value)}" for key, item in core.voice.items()]
        lines.append("")

    lines += ["## Colours", "", "Use only these values, written as hex. Every SVG fill and stroke is checked against "
              "this list.", "", "| Key | Role | Value | Why |", "|---|---|---|---|"]
    lines += [f"| {key} | {c.role} | {c.value} | {_flat(c.reason).replace('|', '/')} |" for key, c in core.colors.items()]
    lines.append("")

    if core.type:
        lines += ["## Type", ""]
        lines += [f"- **{key}:** {_flat(item.value)}" for key, item in core.type.items()]
        lines += ["", "A wordmark drawn from these fonts needs a licence that allows a logo; a person confirms it.", ""]

    if core.art:
        lines += ["## Art direction", ""]
        lines += [f"- **{key}:** {_flat(item.value)}" for key, item in core.art.items()]
        lines.append("")

    lines += _stand_apart(core, rivals)

    lines += ["## Versions to deliver", "", "Each one is required; the logo step is not done until all three exist.", ""]
    lines += [f"- **{kind}:** {KIND_NEEDS[kind]}" for kind in REQUIRED_LOGO_KINDS]
    lines += ["", "## Size and clear space", "",
              "- Give a **minimum size** in pixels below which the logo is never shown. It must still read at 16 px.",
              "- Give the **clear space** around the logo as a fraction of its height (for example 0.25), kept empty "
              "in every layout.", "",
              "## Files", "",
              "- SVG, with every colour as one of the hex values above, text turned into outlines, and no scripts, "
              "links or embedded images. PNG only where SVG is impossible.",
              "- A person adds each file with `brandos logo add` and the sizes with `brandos logo size`; `check_logo` "
              "then checks them.", "",
              "## How it will be judged", "",
              "- Code checks the colours, the three versions and the sizes.",
              "- Rules a person judges: " + ", ".join(f"`{r}`" for r in LOGO_JUDGE) + ". " + LOGO_PERSON, ""]
    return "\n".join(lines)


def _stand_apart(core: Core, rivals: list[Rival]) -> list[str]:
    lines = ["## Rivals to stand apart from", "",
             "Their work is evidence of what to avoid, never a template: do not reuse their names, colours, shapes "
             "or wording.", ""]
    named: set[str] = set()
    for r in rivals:
        named.add(r.name.casefold())
        about = f"- **{_flat(r.name)}**, lead colour {r.lead_color}"
        if r.positioning:
            about += f"; in their words: \"{_flat(r.positioning)}\""
        lines.append(about + (f"; {len(r.examples)} example(s) on file" if r.examples else ""))
    for c in core.competitors:
        if c.name.casefold() not in named:
            lines.append(f"- **{_flat(c.name)}**, lead colour {c.lead_color}")
    if len(lines) == 4:
        lines.append("- No rivals are recorded yet. Ask the person who the brand competes with.")
    return lines + [""]


# --- the check ------------------------------------------------------------------------------------------------

def file_type(data: bytes) -> str:
    """What the bytes are, by content, never by name."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data[:2] == b"\x1f\x8b":
        return "gzip"
    text = data[3:] if data.startswith(b"\xef\xbb\xbf") else data
    if text[:256].lstrip()[:1] == b"<":
        return "svg"  # confirmed by the parser: its root must be <svg>
    return "unknown"


def _color(raw: str) -> str | None:
    """A paint value as #RRGGBB; None for a value that paints nothing (none, transparent, a bare url(#g) whose
    gradient stops are read on their own). Raises ValueError for anything code cannot read with certainty: a name,
    hsl(), var(), currentColor, inherit, a translucent value, or a url() whose fallback is another url()."""
    value = raw.strip()
    low = value.lower()
    if low.startswith("url("):
        end = value.find(")")
        if end < 0:
            raise ValueError(value)
        value = value[end + 1:].strip()  # url(#g) #123456: the fallback colour can paint
        low = value.lower()
        if not value:
            return None
        if low.startswith("url("):
            raise ValueError(raw)  # a chain of url() fallbacks; refused instead of followed
    if low in _NOT_A_COLOR:
        return None
    if m := _RGB.fullmatch(value):
        parts = [p for p in re.split(r"[\s,/]+", m.group(1)) if p]
        if len(parts) not in (3, 4) or (len(parts) == 4 and parts[3] not in ("1", "1.0", "100%")):
            raise ValueError(value)
        channels = []
        for p in parts[:3]:
            number = float(p[:-1]) * 2.55 if p.endswith("%") else float(p)
            if not 0 <= number <= 255:
                raise ValueError(value)
            channels.append(round(number))
        return "#" + "".join(f"{c:02X}" for c in channels)
    if re.fullmatch(r"#[0-9a-fA-F]{8}", value) and value[7:].upper() == "FF":
        value = value[:7]
    elif re.fullmatch(r"#[0-9a-fA-F]{4}", value) and value[4].upper() == "F":
        value = value[:4]
    return normalize(value)  # raises ValueError for anything else


def _opaque(value: str) -> bool:
    """True only for full opacity written plainly (1, 1.0, 100%)."""
    v = value.strip()
    try:
        number = float(v[:-1]) / 100 if v.endswith("%") else float(v)
    except ValueError:
        return False
    return number >= 1


class _Node:
    __slots__ = ("name", "svg", "attrs", "foreign_attrs", "parent", "text")

    def __init__(self, name: str, svg: bool, parent: "_Node | None") -> None:
        self.name = name
        self.svg = svg
        self.attrs: dict[str, str] = {}
        self.foreign_attrs: list[tuple[str, str, str]] = []  # (namespace, name, value)
        self.parent = parent
        self.text: list[str] = []

    def href(self) -> str | None:
        if "href" in self.attrs:
            return self.attrs["href"]
        return next((v for ns, k, v in self.foreign_attrs if ns == _XLINK_NS and k == "href"), None)


class _Tree:
    """Builds the element tree under the safety bounds."""

    def __init__(self) -> None:
        self.nodes: list[_Node] = []
        self.root: _Node | None = None
        self._open: list[_Node] = []
        self.instructions: list[str] = []

    def start(self, tag: str, attrs: dict[str, str]) -> None:
        if len(self._open) >= MAX_SVG_DEPTH:
            raise _Refused(f"nests deeper than {MAX_SVG_DEPTH} elements")
        if len(self.nodes) >= MAX_SVG_ELEMENTS:
            raise _Refused(f"has more than {MAX_SVG_ELEMENTS} elements")
        ns, _, local = tag.rpartition(" ")
        node = _Node(local.lower(), ns == _SVG_NS, self._open[-1] if self._open else None)
        for key, value in attrs.items():
            kns, _, kname = key.rpartition(" ")
            if kns:
                node.foreign_attrs.append((kns, kname.lower(), value))
            else:
                node.attrs[kname.lower()] = value
        if node.parent is None:
            self.root = node
        self.nodes.append(node)
        self._open.append(node)

    def end(self, _tag: str) -> None:
        self._open.pop()

    def text(self, data: str) -> None:
        if self._open and self._open[-1].name == "style":
            self._open[-1].text.append(data)

    def instruction(self, target: str, _data: str) -> None:
        self.instructions.append(target)


def _refuse(*_args) -> None:
    raise _Refused("has a DOCTYPE or entity declaration; save it without one")


def _parse(data: bytes) -> tuple[_Tree | None, str | None]:
    if len(data) > MAX_SVG_BYTES:
        return None, f"is {len(data):,} bytes; an SVG logo must be under {MAX_SVG_BYTES:,} bytes to be checked"
    tree = _Tree()
    parser = expat.ParserCreate(namespace_separator=" ")
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    # No DOCTYPE means no entity can be declared, so neither expansion nor an external entity can happen.
    parser.StartDoctypeDeclHandler = _refuse
    parser.EntityDeclHandler = _refuse
    parser.ExternalEntityRefHandler = _refuse
    parser.StartElementHandler = tree.start
    parser.EndElementHandler = tree.end
    parser.CharacterDataHandler = tree.text
    parser.ProcessingInstructionHandler = tree.instruction
    try:
        parser.Parse(data, True)
    except _Refused as refused:
        return None, str(refused)
    except expat.ExpatError as err:
        return None, f"is not well-formed SVG ({expat.ErrorString(err.code)}, line {err.lineno})"
    if tree.root is None or not tree.root.svg or tree.root.name != "svg":
        return None, "is not an SVG file (its root element is not <svg> in the SVG namespace)"
    return tree, None


def _declarations(css: str, where: str, problems: list[str]) -> list[tuple[str, str]]:
    """'fill: #123456; stroke: none' as (property, value). Refuses what a plain read could misread: comments,
    escapes, at-rules, markup, custom properties and declarations without a property."""
    out = []
    for part in css.split(";"):
        part = part.strip()
        if not part:
            continue
        prop, colon, value = part.partition(":")  # string ops, not one regex: linear on hostile input
        prop = prop.strip()
        if not colon or not _PROPERTY.fullmatch(prop) or prop.startswith("--"):
            problems.append(f"the CSS declaration '{_shown(part, 40)}' in {where}")
            continue
        value = value.strip()
        if m := _IMPORTANT.search(value):
            value = value[:m.start()].rstrip()
        out.append((prop.lower(), value))
    return out


def _unsafe_css(css: str) -> str | None:
    for token, what in (("/*", "a CSS comment"), ("\\", "a CSS escape"), ("@", "a CSS at-rule"), ("<!--", "markup"),
                        ("-->", "markup")):
        if token in css:
            return what
    return None


def _rules(css: str) -> list[tuple[str, str]] | None:
    """'a, .b { fill: #fff } c { ... }' as (selectors, body) pairs; None for anything else (nested or unbalanced
    braces, text outside a rule). One pass with str.find, so hostile sheets cost linear time."""
    out = []
    i = 0
    while True:
        start = css.find("{", i)
        if start < 0:
            return out if not css[i:].strip() else None
        end = css.find("}", start)
        selectors, body = css[i:start], css[start + 1:end]
        if end < 0 or "}" in selectors or "{" in body:
            return None
        out.append((selectors, body))
        i = end + 1


class _Sheet:
    """Every <style> in the file, read as rules. Which elements a rule reaches is known only for simple selectors
    (type, .class, #id); a property any other selector sets is marked uncertain."""

    def __init__(self, css: str, problems: list[str]) -> None:
        self.declarations: list[tuple[str, str]] = []
        self.simple: dict[str, list[tuple[str | None, set[str], str | None]]] = {}
        self.uncertain: dict[str, str] = {}  # property: a selector that sets it and cannot be matched
        if not css.strip():
            return
        if what := _unsafe_css(css):
            problems.append(f"{what} in a <style> sheet")
            return
        rules = _rules(css)
        if rules is None:
            problems.append("a <style> sheet that is not plain rules")
            return
        for selectors, body in rules:
            decls = _declarations(body, "a <style> sheet", problems)
            self.declarations += decls
            for prop, _ in decls:
                for selector in selectors.split(","):
                    self._add(prop, selector.strip())

    def _add(self, prop: str, selector: str) -> None:
        m = _SIMPLE_SELECTOR.fullmatch(selector)
        if not selector or not m:
            self.uncertain.setdefault(prop, selector or "(empty)")
            return
        tag = None if m.group(1) in (None, "*") else m.group(1).lower()
        classes = set(re.findall(r"\.([\w-]+)", m.group(2)))
        ids = re.findall(r"#([\w-]+)", m.group(2))
        if len(ids) > 1:
            self.uncertain.setdefault(prop, selector)
            return
        self.simple.setdefault(prop, []).append((tag, classes, ids[0] if ids else None))

    def sets(self, node: _Node, prop: str) -> bool:
        classes = set(node.attrs.get("class", "").split())
        return any((tag is None or tag == node.name) and wanted <= classes and (ident is None or node.attrs.get("id") == ident)
                   for tag, wanted, ident in self.simple.get(prop, []))


class _Svg:
    """What one SVG paints: (property, raw value) pairs, plus every construct that cannot be checked."""

    def __init__(self, tree: _Tree) -> None:
        self.tree = tree
        self.paints: list[tuple[str, str]] = []
        self.problems: list[str] = [f"a processing instruction (<?{_shown(t, 40)}?>)" for t in tree.instructions]
        self.own: dict[int, dict[str, str]] = {}
        self.uses_of: dict[int, list[_Node]] = {}
        self._covered: dict[int, bool] = {}
        self._busy: set[int] = set()
        # Per node, computed once top-down (parents come first): inside <metadata>, and never painted (a mask or
        # clip path, or inside one). Walking ancestors per node would cost depth x elements.
        self.hidden: dict[int, bool] = {}
        self.unpainted: dict[int, bool] = {}
        for n in tree.nodes:
            up = n.parent
            self.hidden[id(n)] = up is not None and (self.hidden[id(up)] or (up.svg and up.name == "metadata"))
            self.unpainted[id(n)] = n.name in _UNPAINTED or (up is not None and self.unpainted[id(up)])
        styles = [n for n in tree.nodes if n.svg and n.name == "style"]  # a sheet anywhere applies everywhere
        self.sheet = _Sheet("".join("".join(n.text) for n in styles), self.problems)
        for prop, value in self.sheet.declarations:
            self._route(prop, value)
        self._read_elements()
        self._read_uses()
        self._read_defaults()

    def _route(self, prop: str, value: str) -> None:
        if prop in _PAINT:
            self.paints.append((prop, value))
        elif prop in _OPACITY and not _opaque(value):
            self.problems.append(f"{prop} {_shown(value, 20)} (a brand colour below full opacity is not a brand colour)")
        elif prop in _EFFECTS and value.strip().lower() != _EFFECTS[prop]:
            self.problems.append(f"{prop} {_shown(value, 30)}")

    def _read_elements(self) -> None:
        for node in self.tree.nodes:
            if self.hidden[id(node)]:
                continue  # metadata content is never rendered
            if not node.svg:
                self.problems.append(f"<{_shown(node.name, 40)}>, an element outside SVG")
                continue
            if node.name not in _ALLOWED:
                self.problems.append(f"<{_shown(node.name, 40)}>")
                continue
            for _ns, name, _value in node.foreign_attrs:
                if name in _PROPS or name == "style":
                    self.problems.append(f"a namespaced {name} attribute")
            decls = [(k, v) for k, v in node.attrs.items() if k in _PROPS]
            style = node.attrs.get("style", "")
            what = _unsafe_css(style) or ("CSS braces" if "{" in style or "}" in style else None)
            if what:
                self.problems.append(f"{what} in a style attribute")
            else:
                decls += _declarations(style, "a style attribute", self.problems)
            self.own[id(node)] = dict(decls)
            if not self.unpainted[id(node)]:
                for prop, value in decls:
                    self._route(prop, value)

    def _by_id(self) -> dict[str, _Node]:
        return {n.attrs["id"]: n for n in self.tree.nodes if "id" in n.attrs}

    def _read_uses(self) -> None:
        ids = self._by_id()
        for node in self.tree.nodes:
            ref = node.href() if node.svg else None
            if ref is None:
                continue
            if not ref.startswith("#"):
                self.problems.append(f"a link to another file ({_shown(ref, 40)})")
                continue
            if node.name != "use":
                continue
            target = ids.get(ref[1:])
            if target is None:
                self.problems.append(f"<use> of {_shown(ref, 40)}, which is not in the file")
            elif self.unpainted[id(target)]:
                self.problems.append("<use> of an element inside a mask or clipPath")
            else:
                self.uses_of.setdefault(id(target), []).append(node)

    def _sets(self, node: _Node, prop: str) -> bool:
        value = self.own.get(id(node), {}).get(prop)
        return (value is not None and value.strip().lower() != "inherit") or self.sheet.sets(node, prop)

    def _fill_covered(self, node: _Node, depth: int = 0) -> bool:
        """True when every rendering of the node (in place, and through each <use> of it or an ancestor) has a
        fill set on it or an ancestor. Walks up iteratively; recursion happens only through <use>, bounded."""
        if depth > MAX_USE_NESTING:
            raise _Refused(f"<use> elements nest more than {MAX_USE_NESTING} deep or refer to themselves")
        walked: list[_Node] = []
        w: _Node | None = node
        result = False
        while w is not None:
            if id(w) in self._covered:
                result = self._covered[id(w)]
                break
            walked.append(w)
            if self._sets(w, "fill"):
                result = True
                break
            uses = self.uses_of.get(id(w), [])
            if id(w) in self._busy:
                raise _Refused("<use> elements refer to themselves")
            self._busy.add(id(w))
            try:
                if not all(self._fill_covered(u, depth + 1) for u in uses):
                    break
            finally:
                self._busy.discard(id(w))
            if w.name in _NOT_DIRECT:
                result = True  # painted only through the uses just checked
                break
            w = w.parent
        for n in walked:
            self._covered[id(n)] = result
        return result

    def _read_defaults(self) -> None:
        fill_rule = self.sheet.uncertain.get("fill")
        stop_rule = self.sheet.uncertain.get("stop-color")
        for node in self.tree.nodes:
            if not node.svg or node.name not in _FILLED | {"stop"}:
                continue
            if self.unpainted[id(node)] or self.hidden[id(node)]:
                continue
            if node.name == "stop":
                if not self._sets(node, "stop-color"):  # stop-color is not inherited
                    self._default("stop-color", stop_rule)
            elif not self._fill_covered(node):
                self._default("fill", fill_rule)

    def _default(self, prop: str, rule: str | None) -> None:
        if rule:
            self.problems.append(f"a shape whose {prop} only the style rule '{_shown(rule, 40)}' may set (else black)")
        else:
            self.paints.append((f"{prop} (SVG default)", "#000000"))


def _read_svg(data: bytes) -> tuple[list[tuple[str, str]], list[str], str | None]:
    """(property, raw value) pairs the SVG paints, constructs that cannot be checked, or the reason the file
    cannot be read safely at all."""
    tree, problem = _parse(data)
    if problem:
        return [], [], problem
    try:
        svg = _Svg(tree)
    except _Refused as refused:
        return [], [str(refused)], None
    return svg.paints, list(dict.fromkeys(svg.problems)), None


def _nearest(core: Core, value: str) -> str:
    key, c = min(core.colors.items(), key=lambda kv: distance(kv[1].value, value))
    return f"{key} {c.value}"


def _error(message: str, rule: str = "use-approved-values") -> Finding:
    return Finding(severity="error", rule=rule, message=message)


def _check_svg(core: Core, v: LogoVersion, data: bytes) -> list[Finding]:
    paints, problems, unreadable = _read_svg(data)
    if unreadable:
        return [_error(f"{v.file} {unreadable}")]
    out = [_error(f"{v.file}: cannot be checked: {p}; export a plain SVG") for p in problems]
    brand = {c.value: key for key, c in core.colors.items()}
    reported: set[tuple[str, str]] = set()
    used: set[str] = set()
    for prop, raw in paints:
        try:
            value = _color(raw)
        except ValueError:
            if ("?", raw) not in reported:
                reported.add(("?", raw))
                out.append(_error(f"{v.file}: cannot be checked: {prop} '{_shown(raw, 60)}'; write brand colours as "
                                  "solid hex values and export a plain SVG"))
            continue
        if value is None:
            continue
        if value in brand:
            used.add(brand[value])
        elif (prop, value) not in reported:
            reported.add((prop, value))
            out.append(_error(f"{v.file}: {prop} {value} is not a brand colour (nearest is {_nearest(core, value)})"))
    listed = set(v.colors) | ({v.background} if v.background else set())
    if v.colors and (unlisted := used - listed):
        out.append(Finding(severity="warning", rule="use-approved-values",
                           message=f"{v.file} uses {', '.join(sorted(unlisted))}, which logo.yaml does not list for "
                                   f"version '{v.id}'"))
    if v.kind == "one-color" and len(used - ({v.background} if v.background else set())) > 1:
        out.append(Finding(severity="warning", rule="simple-mark",
                           message=f"{v.file} is the one-colour version but uses {len(used)} brand colours"))
    return out


def _check_svg_safely(core: Core, v: LogoVersion, data: bytes) -> list[Finding]:
    """check_logo returns a result for any bytes; an unexpected failure is an error, never a pass or a crash."""
    try:
        return _check_svg(core, v, data)
    except Exception as failure:  # noqa: BLE001 - fail closed on anything the reader did not foresee
        return [_error(f"{v.file}: cannot be checked: the file could not be read ({type(failure).__name__}); "
                       "export a plain SVG")]


def _check_version(core: Core, v: LogoVersion, files: dict[str, bytes], person: list[str]) -> list[Finding]:
    out: list[Finding] = []
    for key in [*v.colors, *([v.background] if v.background else [])]:
        if key not in core.colors:
            out.append(Finding(severity="error", rule="use-approved-values",
                               message=f"logo version '{v.id}' names colour '{key}', which the brand does not have"))
    data = files.get(v.file)
    if data is None:
        return out + [Finding(severity="error", rule="use-approved-values",
                              message=f"logo version '{v.id}': file {v.file} is missing from the logo folder")]
    named = v.file.rsplit(".", 1)[-1].lower()
    found = file_type(data)
    if found not in ("svg", "png"):
        what = {"jpg": "a JPEG", "gif": "a GIF", "webp": "a WebP", "gzip": "compressed (save SVG uncompressed)"}
        return out + [Finding(severity="error", rule="use-approved-values",
                              message=f"{v.file} is {what.get(found, 'not an image Brand OS can read')}; a logo file is SVG "
                                      "or PNG")]
    if found != named:
        out.append(Finding(severity="error", rule="use-approved-values",
                           message=f"{v.file} is named .{named} but holds {found.upper()}"))
    if found == "svg":
        out += _check_svg_safely(core, v, data)
    else:
        person.append(f"{v.file} is a PNG: code cannot read its colours, so a person checks it uses brand colours only.")
    return out


def check_logo(core: Core, logo: Logo | None, files: dict[str, bytes]) -> Check:
    """`files` maps each file name logo.yaml lists to its bytes, as Store.logo_files read them; a listed name absent
    from it is a missing file. Checks: every file is SVG or PNG by content; SVG fill and stroke colours are brand
    colours; every kind in REQUIRED_LOGO_KINDS has a version; min_size_px and clear_space are set (FR-BB-07)."""
    logo = logo or Logo(schema_version=1)
    person = [LOGO_PERSON]
    findings: list[Finding] = []
    for v in logo.versions:
        findings += _check_version(core, v, files, person)
    have = {v.kind for v in logo.versions}
    for kind in REQUIRED_LOGO_KINDS:
        if kind not in have:
            findings.append(Finding(severity="error", rule="simple-mark",
                                    message=f"no {kind} version ({KIND_NEEDS[kind]}); a person adds one with "
                                            "`brandos logo add`"))
    if logo.min_size_px is None:
        findings.append(Finding(severity="error", rule="simple-mark",
                                message="minimum size is not set; a person sets it with `brandos logo size`"))
    if logo.clear_space is None:
        findings.append(Finding(severity="error", rule="protect-logo-space",
                                message="clear space is not set; a person sets it with `brandos logo size`"))
    return Check(passed=not any(f.severity == "error" for f in findings), findings=findings, judge=list(LOGO_JUDGE),
                 person=person)
