"""The colour step (FR-BB-05). Lane C.

Palettes are drawn in OKLCh (OKLab in polar form) and measured with brandos.color, the same maths check_core uses.
Every palette is checked whole before it is returned: a palette that fails any check is dropped, and when fewer
than asked for survive, `blocked` names the constraint that stopped the rest (BR-BB-02).
"""
import math
import random
from collections import Counter
from itertools import combinations
from typing import NamedTuple

from ..checks import check_core
from ..color import CVD, contrast, distance, linear
from ..errors import BrandError
from ..models import AddItem, Change, Color, Config, Core, Pair, RemoveItem, ReplacePairs, SetValue
from .contracts import Palette, PaletteAnswers, PaletteCheck, PaletteColor, Palettes

# Hue families on the OKLCh hue circle, in degrees; pink wraps past 360. These are the words colors.yaml may offer
# for `hues` and `avoid_hues`.
HUE_FAMILIES: dict[str, tuple[float, float]] = {
    "red": (15, 40), "orange": (40, 75), "yellow": (75, 120), "green": (120, 165),
    "teal": (165, 200), "blue": (200, 270), "purple": (270, 320), "pink": (320, 375),
}
# Feel words (the art dialogue's personality words) that move the lead's lightness and chroma.
LOUD = {"bold", "playful", "expressive", "rebellious", "futuristic"}
QUIET = {"calm", "premium", "serious", "heritage", "minimal", "natural"}
WARM = {"warm", "human", "natural", "heritage"}

VISIONS = (None, *CVD)  # typical vision and the three CVD types, as check_core
ALERT_HUES = (27.0, 22.0, 33.0, 18.0, 38.0)  # alerts stay red by convention
# Support hue offsets from the lead: complementary, split complementary, triadic, then wider analogous.
HARMONIES = (180, 150, 210, 120, 240, 60, 300)
TRIES = 96           # lead candidates drawn before giving up
DISTINCT = 12.0      # palettes differ by at least this much in lead or support (OKLab x100)
STEP = 0.01          # lightness step when fitting a colour to a contrast floor
ROLES = {"lead": "lead", "support": "support", "ink": "neutral", "paper": "neutral", "alert": "functional"}

# Constraints counted while building, so a short result can say which one blocked it.
CONTRAST, CVD_NAME, RIVAL, COPY, HUES = "contrast", "cvd", "rival", "copy", "hues"
GREY = 0.02     # below this chroma a colour has no hue to judge
# check_core's rule ids -> the constraint a blocked line names
FINDING_CONSTRAINT = {"not-color-alone": CVD_NAME, "open-color-space": RIVAL, "readable-contrast": CONTRAST}
MARGIN = 6.0    # degrees kept clear of an avoided family, since fitting and 8-bit rounding move a hue slightly


def suggest_palettes(core: Core, answers: PaletteAnswers, config: Config, count: int = 3) -> Palettes:
    """Up to `count` palettes generated in OKLab, deterministic for the same inputs and seed. Every returned palette
    passes: each pair meets config's contrast floor for its use, signal colours stay config.thresholds.cvd_distance
    apart under all three CVD types, and the lead is at least rival_distance from every competitor's lead in
    core.competitors. A palette that fails is never returned; blocked names the constraint (FR-BB-05, BR-BB-02).
    No palette copies a rival's colour (BR-BB-04)."""
    if count < 1:
        raise BrandError("count must be at least 1")
    avoid = _arcs(answers.avoid_hues)
    lead_arcs = [arc for arc in (_arcs(answers.hues) or list(HUE_FAMILIES.values())) if not _inside(_mid(arc), avoid)]
    keep = answers.keep_lead
    if keep is not None and _lch(keep)[1] >= GREY and _inside(_lch(keep)[2], avoid):
        return Palettes(palettes=[], blocked=[f"The lead to keep, {keep}, is in a hue family listed in avoid_hues."])
    if keep is None and not lead_arcs:
        return Palettes(palettes=[], blocked=["Every hue family asked for is also in avoid_hues; no lead hue is left."])

    keys = _keys(core)
    style = _style(answers.feel)
    rng = random.Random(f"brandos-palettes|{answers.seed}")  # a str seed is hashed with sha512: stable everywhere
    if not answers.hues:  # no family asked for: the seed decides which families come first
        rng.shuffle(lead_arcs)
    built: list[Palette] = []
    failed: Counter[str] = Counter()
    hues = Hues(asked=_arcs(answers.hues) if keep is None else [], avoid=avoid)
    for attempt in range(TRIES):
        lead = keep or _lead(lead_arcs[attempt % len(lead_arcs)], style, rng)
        # a kept lead walks the harmonies in turn, so its palettes differ by their support
        harmony = HARMONIES[attempt % len(HARMONIES)] if keep else rng.choice(HARMONIES)
        support_hue = _support_hue(_lch(lead)[2], harmony, answers, avoid, rng)
        palette, problem = _build(core, config, keys, lead, support_hue, keep is not None, style, hues,
                                  f"palette-{len(built) + 1}")
        if palette is None:
            failed[problem] += 1
        elif all(_distinct(palette, other) for other in built):
            built.append(palette)
            if len(built) == count:
                break
    blocked = [] if len(built) == count else _blocked(failed, config, count, len(built))
    return Palettes(palettes=built, blocked=blocked)


def palette_changes(core: Core, palette: Palette) -> list[Change]:
    """The change list that makes the brand's colours exactly the palette: set kept keys, add new ones, remove the
    rest, replace pairs (FR-BB-05, FR-BB-09). Every set and add carries the colour's `why` as its reason, so no
    colour keeps a reason written for an old value; a colour whose value and reason already match makes no change,
    and neither does an unchanged pairs list. The one exception is a lead whose value is unchanged (keep_lead, or a
    drawn lead equal to the current one): the person chose to keep it, so it gets no change and needs no evidence.

    Sub-brand mode (core.extends set, the resolved view): only set and add. The pinned signature gives no way to see
    which keys the child's own record holds, and a child cannot remove a key only its parent holds (OQ-P0-08), so no
    key is removed; colours outside the palette stay, and suggest_palettes checks the palette with them in place.
    Pairs are replaced only when they differ from the resolved pairs (the child's own list, or the parent's).

    A removed key that patterns.yaml names makes the store refuse to approve the set (lane A), so a palette that drops
    such a key needs the person to edit the pattern first."""
    changes: list[Change] = []
    for c in palette.colors:
        old = core.colors.get(c.key)
        if old is None:
            changes.append(AddItem(op="add", path=f"colors.{c.key}",
                                   item=Color(value=c.value, role=c.role, status="flexible", reason=c.why)))
        elif old.role != c.role:  # a set keeps the item's role, so it cannot turn one role into another
            raise BrandError(f"colors.{c.key} is a {old.role} colour in the brand but {c.role} in the palette")
        elif c.role == "lead" and old.value == c.value:
            continue  # a kept lead (keep_lead) stays as the person approved it: value, reason and status
        elif old.value != c.value or old.reason != c.why:  # a kept value still takes the palette's reason (CR-9)
            changes.append(SetValue(op="set", path=f"colors.{c.key}", value=c.value, reason=c.why))
    kept = {c.key for c in palette.colors}
    if core.extends is None:
        changes += [RemoveItem(op="remove", path=f"colors.{key}") for key in core.colors if key not in kept]
    if palette.pairs != core.pairs:
        changes.append(ReplacePairs(op="replace", path="pairs", value=palette.pairs))
    return changes


# --- one palette -------------------------------------------------------------------------------------------

class Hues(NamedTuple):
    asked: list[tuple[float, float]]  # families the lead must sit in; empty for any (or for a kept lead)
    avoid: list[tuple[float, float]]  # families no lead or support may sit in


def _build(core: Core, config: Config, keys: dict[str, str], lead: str, support_hue: float, kept: bool,
           style: dict, hues: Hues, palette_id: str) -> tuple[Palette | None, str]:
    """A palette around one lead candidate, or None and the constraint that failed."""
    text = config.thresholds.contrast.text
    _, lead_c, lead_h = _lch(lead)
    paper = _fit(0.975, style["paper_c"], lead_h if style["paper_h"] is None else style["paper_h"],
                 lambda x: contrast(x, "#000000") >= text, up=True)
    ink = paper and _fit(0.22, 0.012, lead_h, lambda x: contrast(x, paper) >= text, up=False)
    if not ink:
        return None, CONTRAST
    if not kept:  # a drawn lead is darkened until it reads on paper both ways
        lead = _fit(_lch(lead)[0], lead_c, lead_h, lambda x: contrast(x, paper) >= text, up=False, low=0.15)
        if lead is None:
            return None, CONTRAST
    if contrast(lead, paper) >= text:
        lead_pairs = [("lead", "paper"), ("paper", "lead")]
    elif contrast(ink, lead) >= text:  # a kept light lead carries ink instead
        lead_pairs = [("ink", "lead")]
    else:
        return None, CONTRAST

    rivals = [r.lead_color for r in core.competitors]
    if any(lead == r or distance(lead, r) < config.thresholds.rival_distance for r in rivals):
        return None, RIVAL
    support = _fit(0.80, style["support_c"], support_hue, lambda x: contrast(ink, x) >= text, up=True)
    if support is None:
        return None, CONTRAST
    if not _hue_allowed(lead, hues.asked, hues.avoid) or not _hue_allowed(support, [], hues.avoid):
        return None, HUES
    others = _kept_signal(core, keys)
    alert = _alert(lead, support, paper, text, config.thresholds.cvd_distance, others)
    if alert is None:
        return None, CVD_NAME
    values = {"lead": lead, "support": support, "ink": ink, "paper": paper, "alert": alert}
    if any(v in rivals for v in values.values()):
        return None, COPY
    signal = [lead, support, alert]
    if any(_closest(a, b)[0] < config.thresholds.cvd_distance for a, b in combinations(signal, 2)) or any(
            _closest(a, b)[0] < config.thresholds.cvd_distance for a in signal for b in others):
        return None, CVD_NAME

    pairs = [("ink", "paper"), *lead_pairs, ("ink", "support"), ("alert", "paper")]
    palette = Palette(
        id=palette_id,
        colors=[PaletteColor(key=keys[r], value=values[r], role=ROLES[r], why=_why(r, values, core, kept)) for r in ROLES],
        pairs=[Pair(foreground=keys[f], background=keys[b], use="text") for f, b in pairs],
        checks=_checks(values, keys, pairs, core, config))
    if found := _core_findings(core, palette, config):  # the brand's own checker has the last word
        return None, FINDING_CONSTRAINT.get(found[0].rule, CONTRAST)
    return palette, ""


def _kept_signal(core: Core, keys: dict[str, str]) -> list[str]:
    """Non-neutral colours a sub-brand keeps beside the palette (palette_changes removes nothing there)."""
    if core.extends is None:
        return []
    slots = set(keys.values())
    return [c.value for k, c in core.colors.items() if k not in slots and c.role != "neutral"]


def _hue_allowed(value: str, asked: list[tuple[float, float]], avoid: list[tuple[float, float]]) -> bool:
    """The colour as it will be stored (after fitting and rounding) is in an asked family and out of the avoided."""
    _, chroma, hue = _lch(value)
    if chroma < GREY:
        return True
    return (not asked or _inside(hue, asked)) and not _inside(hue, avoid)


def _alert(lead: str, support: str, paper: str, text: float, cvd: float, others: list[str]) -> str | None:
    """A red alert that reads on paper and stays apart from lead, support and the kept signal colours under every
    vision."""
    for hue in ALERT_HUES:
        for step in range(40):
            alert = _hex(0.58 - step * STEP, 0.19, hue)
            if contrast(alert, paper) >= text and all(_closest(alert, other)[0] >= cvd for other in (lead, support, *others)):
                return alert
    return None


def _closest(a: str, b: str) -> tuple[float, str]:
    """The smallest distance between two colours over typical vision and the three CVD types, and where."""
    return min((distance(a, b, v), v or "typical vision") for v in VISIONS)


def _core_findings(core: Core, palette: Palette, config: Config) -> list:
    """check_core's findings on the brand with the palette applied, as palette_changes applies it: a sub-brand keeps
    the colours outside the palette."""
    colors = {c.key: Color(value=c.value, role=c.role, status="flexible", reason=c.why) for c in palette.colors}
    if core.extends is not None:
        colors = {**{k: c for k, c in core.colors.items() if k not in colors}, **colors}
    return check_core(core.model_copy(update={"colors": colors, "pairs": palette.pairs}), config)


def _checks(values: dict[str, str], keys: dict[str, str], pairs: list[tuple[str, str]], core: Core,
            config: Config) -> list[PaletteCheck]:
    limits = config.thresholds
    out = [PaletteCheck(rule="readable-contrast", subject=f"{keys[f]} on {keys[b]} (text)",
                        value=_down(contrast(values[f], values[b]), 2), limit=limits.contrast.text) for f, b in pairs]
    for a, b in combinations(("lead", "support", "alert"), 2):
        d, vision = _closest(values[a], values[b])
        out.append(PaletteCheck(rule="not-color-alone", subject=f"{keys[a]} and {keys[b]}, closest under {vision}",
                                value=_down(d, 1), limit=limits.cvd_distance))
    for rival in core.competitors:
        out.append(PaletteCheck(rule="open-color-space", subject=f"{keys['lead']} and {rival.name}'s lead {rival.lead_color}",
                                value=_down(distance(values["lead"], rival.lead_color), 1), limit=limits.rival_distance))
    return out


def _down(x: float, places: int) -> float:
    """Truncate, so a shown number never rounds up past its limit (as checks._contrast does)."""
    return math.floor(x * 10 ** places) / 10 ** places


def _why(role: str, values: dict[str, str], core: Core, kept: bool) -> str:
    v, paper = values[role], values["paper"]
    if role == "lead":
        head = "Kept as asked" if kept else f"Drawn at OKLCh hue {round(_lch(v)[2])}"
        if not core.competitors:
            return f"{head}; reads on paper at contrast {_down(contrast(v, paper), 1)}."
        near = min(core.competitors, key=lambda r: distance(v, r.lead_color))
        return f"{head}; {_down(distance(v, near.lead_color), 1)} from the nearest rival lead ({near.name})."
    if role == "support":
        return f"Light accent apart from the lead; ink reads on it at contrast {_down(contrast(values['ink'], v), 1)}."
    if role == "ink":
        return f"Near-black tinted toward the lead; reads on paper at contrast {_down(contrast(v, paper), 1)}."
    if role == "paper":
        return "Near-white background, lightly tinted so it is not a bare screen white."
    return f"Red kept for alerts by convention; reads on paper at contrast {_down(contrast(v, paper), 1)}."


# --- colour space ------------------------------------------------------------------------------------------

def _lch(value: str) -> tuple[float, float, float]:
    """OKLCh of a hex colour: lightness 0-1, chroma, hue in degrees."""
    l_, m_, s_ = (math.cbrt(x) for x in _lms(*linear(value)))
    lightness = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    b = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    return lightness, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360


def _lms(r: float, g: float, b: float) -> tuple[float, float, float]:
    return (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b,
            0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b,
            0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)


def _rgb(lightness: float, chroma: float, hue: float) -> tuple[float, float, float]:
    """Linear sRGB of an OKLCh colour (Ottosson's inverse of color._oklab), possibly outside 0-1."""
    a, b = chroma * math.cos(math.radians(hue)), chroma * math.sin(math.radians(hue))
    l_ = (lightness + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (lightness - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (lightness - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
            -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
            -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_)


def _hex(lightness: float, chroma: float, hue: float) -> str:
    """The sRGB hex of an OKLCh colour; chroma is reduced until it fits sRGB, keeping hue and lightness."""
    lightness = min(1.0, max(0.0, lightness))

    def fits(c: float) -> bool:
        return all(-1e-6 <= x <= 1 + 1e-6 for x in _rgb(lightness, c, hue))

    if not fits(chroma):
        lo, hi = 0.0, chroma
        for _ in range(30):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if fits(mid) else (lo, mid)
        chroma = lo

    def gamma(c: float) -> float:
        c = min(1.0, max(0.0, c))
        return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055

    return "#" + "".join(f"{round(gamma(x) * 255):02X}" for x in _rgb(lightness, chroma, hue))


def _fit(lightness: float, chroma: float, hue: float, ok, up: bool, low: float = 0.0) -> str | None:
    """The first colour from `lightness`, stepping lighter (up) or darker, that passes ok; None at the end."""
    while low <= lightness <= 1.0:
        candidate = _hex(lightness, chroma, hue)
        if ok(candidate):
            return candidate
        lightness = round(lightness + (STEP if up else -STEP), 4)
    return None


# --- answers -------------------------------------------------------------------------------------------------

def _arcs(names: list[str]) -> list[tuple[float, float]]:
    unknown = [n for n in names if n not in HUE_FAMILIES]
    if unknown:
        raise BrandError(f"unknown hue family: {', '.join(unknown)}; known: {', '.join(HUE_FAMILIES)}")
    return [HUE_FAMILIES[n] for n in dict.fromkeys(names)]


def _inside(hue: float, arcs: list[tuple[float, float]]) -> bool:
    return any(lo <= hue < hi or lo <= hue + 360 < hi for lo, hi in arcs)


def _mid(arc: tuple[float, float]) -> float:
    return ((arc[0] + arc[1]) / 2) % 360


def _style(feel: list[str]) -> dict:
    """Lightness and chroma ranges for the lead and support, and the paper's tint, from the feel words."""
    words = set(feel)
    loud, quiet = bool(words & LOUD), bool(words & QUIET)
    if loud and not quiet:
        lead_l, lead_c, support_c = (0.40, 0.52), (0.14, 0.20), 0.15
    elif quiet and not loud:
        lead_l, lead_c, support_c = (0.30, 0.44), (0.05, 0.10), 0.08
    else:
        lead_l, lead_c, support_c = (0.34, 0.50), (0.09, 0.15), 0.12
    warm = bool(words & WARM)
    return {"lead_l": lead_l, "lead_c": lead_c, "support_c": support_c,
            "paper_c": 0.014 if warm else 0.008, "paper_h": 85.0 if warm else None}


def _lead(arc: tuple[float, float], style: dict, rng: random.Random) -> str:
    hue = rng.uniform(arc[0] + 2, arc[1] - 2) % 360
    return _hex(rng.uniform(*style["lead_l"]), rng.uniform(*style["lead_c"]), hue)


def _support_hue(lead_hue: float, harmony: float, answers: PaletteAnswers, avoid: list[tuple[float, float]],
                 rng: random.Random) -> float:
    """Another asked-for family when there is one, else the harmony's hue from the lead; never an avoided one."""
    others = [HUE_FAMILIES[n] for n in dict.fromkeys(answers.hues)]
    others = [arc for arc in others if not _inside(lead_hue, [arc]) and not _inside(_mid(arc), avoid)]
    if others:
        arc = others[rng.randrange(len(others))]
        return rng.uniform(arc[0] + 2, arc[1] - 2) % 360
    start = harmony + rng.uniform(-8, 8)
    for turn in range(0, 360, 15):
        hue = (lead_hue + start + turn) % 360
        if not _inside(hue, [(lo - MARGIN, hi + MARGIN) for lo, hi in avoid]):
            return hue
    return lead_hue


def _keys(core: Core) -> dict[str, str]:
    """Palette slot -> colour key. Existing keys are reused by role (patterns name colours by key); a new key never
    takes a name the brand already uses for another role."""
    by_role: dict[str, list[str]] = {}
    for key, c in core.colors.items():
        by_role.setdefault(c.role, []).append(key)
    neutrals = sorted(by_role.get("neutral", []), key=lambda k: _lch(core.colors[k].value)[0])
    found: dict[str, str | None] = {"lead": None, "support": None, "ink": None, "paper": None, "alert": None}
    for slot, role in (("lead", "lead"), ("support", "support"), ("alert", "functional")):
        found[slot] = (by_role.get(role) or [None])[0]
    if len(neutrals) >= 2:
        found["ink"], found["paper"] = neutrals[0], neutrals[-1]
    elif neutrals:
        found["paper" if _lch(core.colors[neutrals[0]].value)[0] > 0.5 else "ink"] = neutrals[0]
    keys: dict[str, str] = {}
    for slot, key in found.items():
        if key is None:
            key, n = slot, 2
            while key in keys.values() or key in found.values() or (key in core.colors and core.colors[key].role != ROLES[slot]):
                key, n = f"{slot}-{n}", n + 1
        keys[slot] = key
    return keys


def _distinct(a: Palette, b: Palette) -> bool:
    def value(p: Palette, role: str) -> str:
        return next(c.value for c in p.colors if c.role == role)
    return max(distance(value(a, r), value(b, r)) for r in ("lead", "support")) >= DISTINCT


def _blocked(failed: Counter, config: Config, count: int, found: int) -> list[str]:
    t = config.thresholds
    say = {
        RIVAL: f"the lead must be at least {t.rival_distance} from every rival's lead (rival_distance in brandos.toml)",
        CONTRAST: f"every text pair must reach contrast {t.contrast.text}:1 (contrast.text in brandos.toml)",
        CVD_NAME: f"signal colours must stay {t.cvd_distance} apart under every colour vision (cvd_distance in brandos.toml)",
        COPY: "no colour may equal a rival's lead colour",
        HUES: "the lead and support must keep to the hue families asked for and out of avoid_hues",
    }
    head = f"Built {found} of {count} palettes after {TRIES} tries."
    if not failed:
        return [f"{head} The other candidates were too close to palettes already returned."]
    return [f"{head} Blocked by: {say[name]} ({n} candidates)." for name, n in failed.most_common()]
