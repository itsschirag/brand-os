"""Checks that code can decide. Taste and strategy are left to people."""
from itertools import combinations

from .color import CVD, contrast, distance, normalize
from .models import Core, DesignPair, Finding, Pattern

MIN_CONTRAST = {"text": 4.5, "large_text": 3.0, "ui": 3.0}  # WCAG 2.2 AA
# House heuristics on the 0-100 OKLab scale. Tune them against real brands.
MIN_COMPETITOR_DISTANCE = 10.0
MIN_CVD_DISTANCE = 8.0


def _contrast(fg: str, bg: str, use: str, label: str) -> list[Finding]:
    ratio, need = contrast(fg, bg), MIN_CONTRAST[use]
    if ratio >= need:
        return []
    shown = int(ratio * 100) / 100  # truncate, so 4.499 never reads as 4.5
    return [Finding(severity="error", rule="readable-contrast", message=f"{label}: contrast {shown:.2f}:1, needs {need}:1 for {use}")]


def check_core(core: Core) -> list[Finding]:
    """Check a brand's own palette."""
    out: list[Finding] = []
    for p in core.pairs:
        fg, bg = core.colors[p.foreground].value, core.colors[p.background].value
        out += _contrast(fg, bg, p.use, f"{p.foreground} on {p.background}")

    signal = {k: c.value for k, c in core.colors.items() if c.role != "neutral"}
    for (a, x), (b, y) in combinations(signal.items(), 2):
        for vision in (None, *CVD):
            d = distance(x, y, vision)
            if d < MIN_CVD_DISTANCE:
                out.append(Finding(severity="warning", rule="not-color-alone",
                    message=f"{a} and {b} look alike with {vision or 'typical vision'} (distance {d:.1f}); add a label, icon or shape"))

    lead = next(c.value for c in core.colors.values() if c.role == "lead")
    for rival in core.competitors:
        d = distance(lead, rival.lead_color)
        if d < MIN_COMPETITOR_DISTANCE:
            out.append(Finding(severity="warning", rule="open-color-space",
                message=f"lead color is close to {rival.name}'s {rival.lead_color} (distance {d:.1f})"))
    return out


def check_design(core: Core, retired: dict[str, str], colors: list[str], pairs: list[DesignPair], fonts: list[str]) -> list[Finding]:
    """Compare values found in a piece of work with the approved Core."""
    out: list[Finding] = []
    approved = {c.value: k for k, c in core.colors.items()}
    used = dict.fromkeys([normalize(c) for c in colors] + [v for p in pairs for v in (p.foreground, p.background)])
    for value in used:
        if value in approved:
            continue
        if value in retired:
            name = retired[value]
            out.append(Finding(severity="error", rule="use-approved-values",
                message=f"{value} is a retired '{name}' color; use {core.colors[name].value}"))
        else:
            near = min(core.colors, key=lambda k: distance(value, core.colors[k].value))
            out.append(Finding(severity="warning", rule="use-approved-values",
                message=f"{value} is not in the brand; nearest is '{near}' {core.colors[near].value}"))
    for p in pairs:
        out += _contrast(p.foreground, p.background, p.use, f"{p.foreground} on {p.background}")
    allowed = {i.value.casefold() for i in core.type.values()}
    for font in dict.fromkeys(fonts):
        if font.strip().casefold() not in allowed:
            out.append(Finding(severity="warning", rule="use-approved-values", message=f"font '{font}' is not in the brand"))
    return out


def check_pattern(core: Core, pattern: Pattern, colors: list[str], pairs: list[DesignPair], fonts: list[str],
                  size: str | None = None) -> list[Finding]:
    """Flag brand values that the pattern does not use. Values outside the brand are left to check_design."""
    out: list[Finding] = []
    keys = {c.value: k for k, c in core.colors.items()}
    used = dict.fromkeys([normalize(c) for c in colors] + [v for p in pairs for v in (p.foreground, p.background)])
    for value in used:
        if (key := keys.get(value)) and key not in pattern.colors:
            out.append(Finding(severity="warning", rule="follow-the-pattern",
                message=f"'{key}' {value} is a brand color but not one '{pattern.id}' uses ({', '.join(pattern.colors)})"))
    font_keys = {t.value.casefold(): k for k, t in core.type.items()}
    for font in dict.fromkeys(fonts):
        if (key := font_keys.get(font.strip().casefold())) and key not in pattern.fonts:
            out.append(Finding(severity="warning", rule="follow-the-pattern",
                message=f"font '{font}' is in the brand but not one '{pattern.id}' uses ({', '.join(pattern.fonts)})"))
    if size and pattern.sizes and size.replace(" ", "").lower() not in pattern.sizes:
        out.append(Finding(severity="warning", rule="follow-the-pattern",
            message=f"size {size} is not one of '{pattern.id}' sizes ({', '.join(pattern.sizes)})"))
    return out
