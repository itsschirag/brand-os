"""Starter patterns (FR-BB-08). Lane D. Shown to a person, who writes them with `brandos patterns start`."""
from ..color import contrast
from ..errors import BrandError
from ..models import Core, Pair, Pattern, Patterns

STARTER_VERSION = "0.1"
STARTER_REASON = "Starter draft built from the approved core; change it to fit the brand's real work before relying on it"


def _keys(core: Core, role: str) -> list[str]:
    return [k for k, c in core.colors.items() if c.role == role]


def _text_pairs(core: Core) -> list[Pair]:
    """Approved text pairs, most readable first, so a draft leads with the pair that reads best."""
    pairs = [p for p in core.pairs if p.use == "text"]
    return sorted(pairs, key=lambda p: -contrast(core.colors[p.foreground].value, core.colors[p.background].value))


MOST_PAIRS = 8  # pairs named in one must line


def _with(palette: list[str], pairs: list[Pair]) -> list[str]:
    """The palette plus every colour the pairs name, in order, once: a pattern names only colours it lists."""
    keys = [*palette, *(k for p in pairs for k in (p.foreground, p.background))]
    return list(dict.fromkeys(keys))


def _named(pairs: list[Pair], most: int = MOST_PAIRS) -> str:
    """'ink on paper, paper on lead', cut after `most` pairs so a must line stays short."""
    named = ", ".join(f"{p.foreground} on {p.background}" for p in pairs[:most])
    return named + (f" and {len(pairs) - most} more in core.yaml" if len(pairs) > most else "")


def _fonts(core: Core) -> tuple[list[str], str, str]:
    """The type keys a pattern names, and which key sets headlines and which sets body text."""
    if not core.type:
        raise BrandError("the brand has no type yet; finish the type step before starting patterns")
    keys = list(core.type)
    display = "display" if "display" in core.type else keys[0]
    body = "body" if "body" in core.type else keys[-1]
    return keys, display, body


def starter_patterns(core: Core) -> Patterns:
    """Draft patterns for a social post, a website hero and a business card, built from the approved core's colour
    and type keys (FR-BB-08). Valid against the core, so Store.start_patterns accepts it unchanged.

    Only keys the core holds are named, so the draft fits any palette. Functional colours stay out unless a must
    line has to name one (the brand's only text pair uses it): every colour a line names is in the pattern's
    colours. Every rule id named is a rule in rules/ (tests/test_builder_book.py checks them)."""
    lead = _keys(core, "lead")[0]
    supports, neutrals = _keys(core, "support"), _keys(core, "neutral")
    palette = [lead, *supports, *neutrals]
    fonts, display, body = _fonts(core)
    every = _text_pairs(core)
    text = [p for p in every if p.foreground in palette and p.background in palette] or every  # brand pairs first
    readable = (f"Text uses approved pairs only: {_named(text)}" if text
                else "The brand has no approved text pair yet; add one before setting any text")
    named = text[:MOST_PAIRS]
    on_lead = [p for p in every if p.background == lead][:1]
    accent = f"{supports[0]} as one small highlight, never as the main background" if supports else \
        f"{lead} as the one accent colour"

    social = Pattern(
        id="social-post", name="Social post", engine="advertising", tasks=["announcement", "how-to"],
        channels=["instagram", "linkedin"], sizes=["1080x1080", "1080x1350"], status="experimental",
        reason=STARTER_REASON, colors=_with(palette, named), fonts=fonts,
        must=[f"One message per post, with the headline set in {display} type",
              "The wordmark sits in the same corner on every post",
              readable],
        free=["Photograph or illustration, within the art direction",
              f"{lead} or {neutrals[0] if neutrals else lead} as the main background",
              accent],
        avoid=["More than one message or call to action in one post",
               "Colours, fonts or effects that are not in the brand"],
        rules=["one-lead-message", "one-focal-point", "repeat-with-variety", "ads-show-brand"])

    button = (f"One main button, in {lead} with {on_lead[0].foreground} text" if on_lead
              else f"One main button, in {lead}; approve a text pair on {lead} for its label first")
    hero = Pattern(
        id="website-hero", name="Website hero", engine="ui", tasks=["home-page", "landing-page"], channels=["web"],
        sizes=["1440x800", "390x700"], status="experimental", reason=STARTER_REASON,
        colors=_with(palette, named + on_lead), fonts=fonts,
        must=[f"The headline says what the brand offers, in {display} type",
              f"The promise sits under the headline, in {body} type",
              button,
              readable],
        free=["The image, and how it is cropped at each size",
              "Headline wording, within the voice"],
        avoid=["A second button that competes with the main one",
               "Text set over a busy part of the image"],
        rules=["headline-tells-offer", "one-main-button", "leave-quiet-space", "never-hide-for-style"])

    card = Pattern(
        id="business-card", name="Business card", engine="brand", tasks=["business-card"], channels=["print"],
        sizes=["1050x600"], status="experimental", reason=STARTER_REASON, colors=_with(palette, named), fonts=fonts,
        must=["The logo keeps its clear space and is never shown below its minimum size",
              f"Name and contact details in {body} type, large enough to read at arm's length",
              readable],
        free=[f"Which side carries {lead}", "Portrait or landscape"],
        avoid=["More than two type sizes on one side", "Colours outside the brand's print values"],
        rules=["protect-logo-space", "type-readable", "check-print-files"])

    return Patterns(schema_version=1, version=STARTER_VERSION, patterns=[social, hero, card])
