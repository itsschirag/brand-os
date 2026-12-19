"""The logo step (FR-BB-07). Lane D. Logo files change only through a person (ADR-009); the store reads them.

check_logo reads SVG with xml.parsers.expat (the only XML parser the builder allow-table permits, ADR-011) and
treats every file as hostile: a size cap before parsing, no DOCTYPE at all (so no entity expansion and no external
entity can exist), and caps on nesting depth and element count while parsing.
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

# The rules a person judges for every logo (rules/design.yaml); code cannot see whether a mark is simple.
LOGO_JUDGE = ["simple-mark", "protect-logo-space", "show-in-real-use", "recognizable-without-name"]
LOGO_PERSON = "A person judges the mark at 16 px, in one colour, reversed, and in real uses before it is approved."

KIND_NEEDS = {
    "full-color": "the main version, in brand colours",
    "one-color": "one brand colour only, for stamps, embossing and single-colour print",
    "reversed": "light on a dark brand colour, for dark backgrounds",
}

# Paint properties whose value is a colour. Inside <mask> and <clipPath> colours are not painted, so they are skipped.
_PAINT = ("fill", "stroke", "stop-color", "color", "flood-color", "lighting-color")
_NOT_A_COLOR = {"none", "transparent", "currentcolor", "inherit", "initial", "unset", "revert", "context-fill",
                "context-stroke"}
_UNPAINTED = {"mask", "clippath"}
# Shapes that paint with the inherited fill, which is black when nothing sets one.
_FILLED = {"path", "rect", "circle", "ellipse", "polygon", "polyline", "text", "tspan", "textpath"}
_DECLARATION = re.compile(r"(?<![\w-])(" + "|".join(_PAINT) + r")\s*:\s*([^;}{]+)", re.IGNORECASE)
_RGB = re.compile(r"rgba?\(\s*([^)]*)\)", re.IGNORECASE)
_SVG_NS = "http://www.w3.org/2000/svg"


class _Refused(Exception):
    """The SVG broke a safety bound; parsing stops at once."""


def _flat(value: str) -> str:
    return " ".join(value.split())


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
    """A paint value as #RRGGBB; None for a value that paints nothing of its own (none, currentColor, url(#g)).
    Raises ValueError for a colour code cannot read, such as a name, hsl() or a translucent value."""
    value = raw.replace("!important", "").strip()
    low = value.lower()
    if low.startswith("url(") and ")" in low:
        fallback = value[value.index(")") + 1:].strip()  # url(#g) #123456: the fallback colour can paint
        return _color(fallback) if fallback else None    # the gradient's own stop-colors are read separately
    if not low or low in _NOT_A_COLOR:
        return None
    if m := _RGB.fullmatch(value):
        parts = [p for p in re.split(r"[\s,/]+", m.group(1)) if p]
        if len(parts) == 4 and parts[3] not in ("1", "1.0", "100%"):
            raise ValueError(value)
        if len(parts) not in (3, 4):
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


class _SvgReader:
    """Collects (property, raw value) for every painted colour, with the SVG's default black fill where a shape
    inherits no fill and no style sheet could set one."""

    def __init__(self) -> None:
        self.paints: list[tuple[str, str]] = []
        self.depth = 0
        self.elements = 0
        self.root: str | None = None
        self.sheets: list[str] = []
        self._fill: list[bool] = []       # per open element: a fill is set here or above
        self._unpainted: list[bool] = []  # per open element: inside <mask> or <clipPath>
        self._names: list[str] = []
        self._implicit_black = False

    def start(self, tag: str, attrs: dict[str, str]) -> None:
        self.depth += 1
        self.elements += 1
        if self.depth > MAX_SVG_DEPTH:
            raise _Refused(f"nests deeper than {MAX_SVG_DEPTH} elements")
        if self.elements > MAX_SVG_ELEMENTS:
            raise _Refused(f"has more than {MAX_SVG_ELEMENTS} elements")
        ns, _, local = tag.rpartition(" ")
        name = local.lower()
        if self.root is None:
            self.root = name if ns in ("", _SVG_NS) else f"{ns} {name}"
        unpainted = name in _UNPAINTED or (bool(self._unpainted) and self._unpainted[-1])
        found = [(k.rpartition(" ")[2].lower(), v) for k, v in attrs.items() if k.rpartition(" ")[2].lower() in _PAINT]
        style = next((v for k, v in attrs.items() if k.rpartition(" ")[2].lower() == "style"), "")
        found += [(m.group(1).lower(), m.group(2)) for m in _DECLARATION.finditer(style)]
        if not unpainted:
            self.paints += found
        has_fill = any(prop == "fill" for prop, _ in found) or (bool(self._fill) and self._fill[-1])
        if name in _FILLED and not has_fill and not unpainted:
            self._implicit_black = True
        self._fill.append(has_fill)
        self._unpainted.append(unpainted)
        self._names.append(name)

    def end(self, tag: str) -> None:
        self.depth -= 1
        self._fill.pop()
        self._unpainted.pop()
        self._names.pop()

    def text(self, data: str) -> None:
        if self._names and self._names[-1] == "style" and not self._unpainted[-1]:
            self.sheets.append(data)

    def finish(self) -> None:
        sheet = "".join(self.sheets)
        self.paints += [(m.group(1).lower(), m.group(2)) for m in _DECLARATION.finditer(sheet)]
        if self._implicit_black and not sheet.strip():
            self.paints.append(("fill (SVG default)", "#000000"))


def _refuse(*_args) -> None:
    raise _Refused("has a DOCTYPE or entity declaration; save it without one")


def _read_svg(data: bytes) -> tuple[list[tuple[str, str]], str | None]:
    """(property, raw value) pairs painted by the SVG, or the reason it cannot be read safely."""
    if len(data) > MAX_SVG_BYTES:
        return [], f"is {len(data):,} bytes; an SVG logo must be under {MAX_SVG_BYTES:,} bytes to be checked"
    reader = _SvgReader()
    parser = expat.ParserCreate(namespace_separator=" ")
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    # No DOCTYPE means no entity can be declared, so neither expansion nor an external entity can happen.
    parser.StartDoctypeDeclHandler = _refuse
    parser.EntityDeclHandler = _refuse
    parser.ExternalEntityRefHandler = _refuse
    parser.StartElementHandler = reader.start
    parser.EndElementHandler = reader.end
    parser.CharacterDataHandler = reader.text
    try:
        parser.Parse(data, True)
    except _Refused as refused:
        return [], str(refused)
    except expat.ExpatError as err:
        return [], f"is not well-formed SVG ({expat.ErrorString(err.code)}, line {err.lineno})"
    if reader.root != "svg":
        return [], "is not an SVG file (its root element is not <svg>)"
    reader.finish()
    return reader.paints, None


def _nearest(core: Core, value: str) -> str:
    key, c = min(core.colors.items(), key=lambda kv: distance(kv[1].value, value))
    return f"{key} {c.value}"


def _check_svg(core: Core, v: LogoVersion, data: bytes) -> list[Finding]:
    paints, problem = _read_svg(data)
    if problem:
        return [Finding(severity="error", rule="use-approved-values", message=f"{v.file} {problem}")]
    brand = {c.value: key for key, c in core.colors.items()}
    out: list[Finding] = []
    reported: set[tuple[str, str]] = set()
    used: set[str] = set()
    for prop, raw in paints:
        try:
            value = _color(raw)
        except ValueError:
            if ("?", raw) not in reported:
                reported.add(("?", raw))
                out.append(Finding(severity="error", rule="use-approved-values",
                                   message=f"{v.file}: {prop} '{_flat(raw)[:60]}' cannot be checked; write brand colours "
                                           "as solid hex values"))
            continue
        if value is None:
            continue
        if value in brand:
            used.add(brand[value])
        elif (prop, value) not in reported:
            reported.add((prop, value))
            out.append(Finding(severity="error", rule="use-approved-values",
                               message=f"{v.file}: {prop} {value} is not a brand colour (nearest is {_nearest(core, value)})"))
    listed = set(v.colors) | ({v.background} if v.background else set())
    if v.colors and (unlisted := used - listed):
        out.append(Finding(severity="warning", rule="use-approved-values",
                           message=f"{v.file} uses {', '.join(sorted(unlisted))}, which logo.yaml does not list for "
                                   f"version '{v.id}'"))
    if v.kind == "one-color" and len(used - ({v.background} if v.background else set())) > 1:
        out.append(Finding(severity="warning", rule="simple-mark",
                           message=f"{v.file} is the one-colour version but uses {len(used)} brand colours"))
    return out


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
        out += _check_svg(core, v, data)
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
