"""The voice step (FR-BB-04). Lane B."""
import re
import unicodedata

from pydantic import ValidationError

from ..models import AddItem, Change, Core, Finding, Item, RemoveItem, SetValue
from .contracts import VOICE_KEYS, VOICE_SEPARATOR, Check, VoiceGuide
from .names import LOOK_ALIKES

PLAIN_WORDS = "plain-words"
STEADY_VOICE = "steady-voice"
JUDGE = (PLAIN_WORDS, STEADY_VOICE)

MAX_LINE_WORDS = 24  # every example line is under 25 words (FR-BB-04)

# Text is compared after _fold (see there). One apostrophe; the hyphen family (hyphen, non-breaking hyphen, figure
# dash, en dash, minus sign, small and fullwidth hyphen-minus) all become '-'.
_SAME_CHARS = str.maketrans({"\u2019": "'", "\u2018": "'", "\u02bc": "'", "\u2032": "'", "`": "'",
                             **dict.fromkeys("\u2010\u2011\u2012\u2013\u2212\ufe63\uff0d", "-")})
_INVISIBLE = dict.fromkeys(map(ord, "\u00ad\u200b\u200c\u200d\u2060\ufeff"))
_BETWEEN = r"[\s\-]+"           # hyphens and runs of whitespace are the same between the words of a phrase
_WORD_BREAK = r"[\s/\u2014]+"   # whitespace, slash and em dash split the words of a line

# Why each voice item exists, for items the brand does not hold yet.
REASONS = {
    "tone": "How the brand sounds",
    "use": "Words the brand uses",
    "avoid": "Words the brand stays away from",
    "examples": "Lines that show the voice",
}


def check_voice(guide: VoiceGuide) -> Check:
    """No example line contains an avoid word; every line is under 25 words; returns plain-words and steady-voice
    to judge (FR-BB-04).

    An avoid word matches as a whole word or phrase after _fold (any case and accents, Cyrillic, Greek and
    small-capital look-alikes read as Latin, curly or straight apostrophes, soft hyphens and zero-width characters
    ignored), with any hyphen or dash of the hyphen family and whitespace runs equal between its words. Exact
    words only: plurals and other forms are not matched, so list each form to avoid. A word counts when it holds a
    letter or digit; whitespace, '/' and the em dash split words. A word both to use and to avoid is an error too,
    since the guide then contradicts itself."""
    findings = []
    avoid = [(word, phrase) for word in guide.avoid if (phrase := _phrase(word))]
    for n, line in enumerate(guide.examples, 1):
        if (words := count_words(line)) > MAX_LINE_WORDS:
            findings.append(_error(PLAIN_WORDS, f"Example {n} has {words} words. Keep each line under 25."))
        folded = _fold(line)
        for word, phrase in avoid:
            if re.search(rf"(?<!\w){phrase}(?!\w)", folded):
                findings.append(_error(STEADY_VOICE, f"Example {n} uses '{word.strip()}', which the guide says to avoid."))
    avoided = {_same(w) for w in guide.avoid} - {""}
    for word in guide.use:
        if _same(word) in avoided:
            findings.append(_error(STEADY_VOICE, f"'{word.strip()}' is both a word to use and a word to avoid. Keep one."))
    return Check(passed=not any(f.severity == "error" for f in findings), findings=findings, judge=list(JUDGE))


def count_words(line: str) -> int:
    """Words in a line: pieces between whitespace, '/' and em dashes that hold a letter or digit."""
    return sum(any(ch.isalnum() for ch in piece) for piece in re.split(_WORD_BREAK, _fold(line)))


def _fold(text: str) -> str:
    """NFKC, look-alike letters read as Latin, casefold, accents and other combining marks stripped (so 'İ' folds to
    'i'), one apostrophe and one hyphen, and no soft hyphens or zero-width characters."""
    folded = unicodedata.normalize("NFKC", text).translate(LOOK_ALIKES).casefold()
    plain = "".join(ch for ch in unicodedata.normalize("NFD", folded) if not unicodedata.combining(ch))
    return plain.translate(_SAME_CHARS).translate(_INVISIBLE)


def _same(word: str) -> str:
    """A use or avoid entry as compared with the other list: folded, stripped, its words joined by one space."""
    return " ".join(p for p in re.split(_BETWEEN, _fold(word)) if p)


def _phrase(word: str) -> str:
    """The regex for an avoid entry: its folded words with hyphens or whitespace between; empty for no words."""
    return _BETWEEN.join(re.escape(part) for part in _same(word).split(" ") if part)


def voice_changes(core: Core, guide: VoiceGuide) -> list[Change]:
    """The change list storing the guide as voice.tone, voice.use, voice.avoid and voice.examples, each list joined
    with VOICE_SEPARATOR: set where the key exists, add where it does not (FR-BB-04, FR-BB-09). An item already
    holding the value is left out; an empty list (use or avoid) removes the item the brand holds, since an item
    cannot be empty, so the guide reads back exactly. // OQ-BB-01 assumption

    On a sub-brand (core.extends set) an empty list changes nothing: a sub-brand cannot clear a list it inherits,
    since removing a parent-only key is refused (OQ-P0-08), so ask a person to change the parent. voice_guide then
    reads back the inherited list (CEO decision D2, lane B audit)."""
    changes: list[Change] = []
    lists = guide.model_dump()
    for key in VOICE_KEYS:
        path, value = f"voice.{key}", VOICE_SEPARATOR.join(lists[key])
        held = core.voice.get(key)
        if not value:
            if held is not None and core.extends is None:
                changes.append(RemoveItem(op="remove", path=path))
        elif held is None:
            changes.append(AddItem(op="add", path=path, item=Item(value=value, status="flexible", reason=REASONS[key])))
        elif held.value != value:
            changes.append(SetValue(op="set", path=path, value=value))
    return changes


def voice_guide(core: Core) -> VoiceGuide | None:
    """The guide read back from the four voice items, or None when the brand does not hold a guide: tone or
    examples is missing, or the stored items do not make a valid guide (such as fewer than three examples). use
    and avoid read as empty when absent, matching voice_changes (FR-BB-04)."""
    if "tone" not in core.voice or "examples" not in core.voice:
        return None
    lists = {key: core.voice[key].value.split(VOICE_SEPARATOR) if key in core.voice else [] for key in VOICE_KEYS}
    try:
        return VoiceGuide.model_validate(lists)
    except ValidationError:
        return None


def _error(rule: str, message: str) -> Finding:
    return Finding(severity="error", rule=rule, message=message)
