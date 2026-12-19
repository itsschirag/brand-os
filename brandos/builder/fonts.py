"""The type step (FR-BB-06). Lane C. The catalogue is program data read by Store.fonts."""
import re
from typing import get_args

from ..errors import BrandError
from ..models import AddItem, Change, Core, Font, FontCatalog, FontCategory, Item, SetValue
from .contracts import PERSON_FONT_CHECK, FontNote, TypeAnswers, TypePair, TypeSuggestions

BODY = ("sans", "serif")  # categories that stay readable in running text
# Categories used for headings only when their voice tags meet the brand's feel; they are too strong to be a default.
NICHE = ("mono", "script", "handwriting", "display")
MOST = 4
# The feel words an answer may use: the art dialogue's feel options (art/dialogue.yaml; a test keeps them equal).
FEEL_WORDS = ("premium", "playful", "warm", "serious", "technical", "bold", "calm", "heritage", "futuristic",
              "rebellious", "natural", "minimal", "expressive", "human")
# Writing systems an answer may ask for (fonts.yaml `scripts` use the same words; a test keeps them inside).
SCRIPTS = ("latin", "cyrillic", "greek", "arabic", "hebrew", "armenian", "georgian", "devanagari", "bengali",
           "gujarati", "gurmukhi", "kannada", "malayalam", "tamil", "telugu", "oriya", "sinhala", "thai", "lao", "khmer",
           "myanmar", "tibetan", "ethiopic", "chinese", "japanese", "korean")


def suggest_type(core: Core, answers: TypeAnswers, catalog: FontCatalog) -> TypeSuggestions:
    """2 to 4 display/body pairs from the catalogue that cover the answers' scripts and fit the voice, each with
    reasons and a licence note per family; always PERSON_FONT_CHECK (FR-BB-06, BR-BB-03). Fewer when the catalogue
    cannot make more; none from an empty catalogue."""
    _known("font category", answers.avoid, get_args(FontCategory))
    _known("script", answers.scripts, SCRIPTS)
    _known("feel word", answers.feel, FEEL_WORDS)
    feel = set(answers.feel) or _feel_from_voice(core, catalog)
    usable = [f for f in catalog.fonts if f.category not in answers.avoid and set(answers.scripts) <= set(f.scripts)]
    candidates = []
    for d_i, display in enumerate(usable):
        if display.category in NICHE and not feel & set(display.voice):
            continue
        for b_i, body in enumerate(usable):
            if body is display or body.category not in BODY:
                continue
            score = 2 * len(feel & set(display.voice)) + len(feel & set(body.voice)) + (display.category != body.category)
            candidates.append((-score, d_i, b_i, display, body))
    pairs: list[TypePair] = []
    displays: set[str] = set()
    bodies: dict[str, int] = {}
    for _, _, _, display, body in sorted(candidates, key=lambda c: c[:3]):
        if display.family in displays or bodies.get(body.family, 0) >= 2:  # keep the options apart
            continue
        displays.add(display.family)
        bodies[body.family] = bodies.get(body.family, 0) + 1
        pairs.append(_pair(display, body, feel, answers.scripts))
        if len(pairs) == MOST:
            break
    if not pairs:  # one family covers the scripts: it can carry headings and text alone
        pairs = [_pair(f, f, feel, answers.scripts) for f in usable if f.category in BODY][:MOST]
    return TypeSuggestions(pairs=pairs, person=[PERSON_FONT_CHECK])


def type_changes(core: Core, pair: TypePair) -> list[Change]:
    """The change list that records the pair as type.display and type.body (FR-BB-06, FR-BB-09). A key the brand
    lacks is added; a value it already holds makes no change."""
    changes: list[Change] = []
    for key, family in (("display", pair.display), ("body", pair.body)):
        old = core.type.get(key)
        if old is None:
            changes.append(AddItem(op="add", path=f"type.{key}",
                                   item=Item(value=family, status="flexible", reason=pair.why[0])))
        elif old.value != family:
            changes.append(SetValue(op="set", path=f"type.{key}", value=family))
    return changes


def _known(what: str, given: list[str], allowed: tuple[str, ...]) -> None:
    """An answer outside the vocabulary would match nothing and give a silent empty result: refuse it instead."""
    unknown = sorted(set(given) - set(allowed))
    if unknown:
        raise BrandError(f"unknown {what}: {', '.join(unknown)}; allowed: {', '.join(allowed)}")


def _feel_from_voice(core: Core, catalog: FontCatalog) -> set[str]:
    """With no feel given, the catalogue's voice tags that the brand's tone item names (the agent should confirm)."""
    tone = core.voice.get("tone")
    if tone is None:
        return set()
    words = set(re.findall(r"[a-z]+", tone.value.casefold()))
    return words & {tag for f in catalog.fonts for tag in f.voice}


def _pair(display: Font, body: Font, feel: set[str], scripts: list[str]) -> TypePair:
    why = []
    if display is body:
        why.append(f"One {body.category} family for headings and text, set apart by weight and size.")
    elif display.category != body.category:
        why.append(f"A {display.category} display over a {body.category} body: the change of form sets headings apart from text.")
    else:
        why.append(f"Two {body.category} families: headings and text share one plain form, kept apart by weight and size.")
    shared = sorted(feel & (set(display.voice) | set(body.voice)))
    if shared:
        why.append(f"Fits the feel asked for: {', '.join(shared)}.")
    if scripts:
        why.append(f"{'It covers' if display is body else 'Both cover'} {', '.join(scripts)}.")
    notes = [FontNote(family=f.family, license=f.license, license_source=f.license_source, checked=f.checked)
             for f in ([display] if display is body else [display, body])]
    return TypePair(display=display.family, body=body.family, why=why, licenses=notes)
