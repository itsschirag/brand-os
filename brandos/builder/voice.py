"""The voice step (FR-BB-04). Lane B."""
import re

from pydantic import ValidationError

from ..models import AddItem, Change, Core, Finding, Item, RemoveItem, SetValue
from .contracts import VOICE_KEYS, VOICE_SEPARATOR, Check, VoiceGuide

PLAIN_WORDS = "plain-words"
STEADY_VOICE = "steady-voice"
JUDGE = (PLAIN_WORDS, STEADY_VOICE)

MAX_LINE_WORDS = 24  # every example line is under 25 words (FR-BB-04)

# Why each voice item exists, for items the brand does not hold yet.
REASONS = {
    "tone": "How the brand sounds",
    "use": "Words the brand uses",
    "avoid": "Words the brand stays away from",
    "examples": "Lines that show the voice",
}


def check_voice(guide: VoiceGuide) -> Check:
    """No example line contains an avoid word; every line is under 25 words; returns plain-words and steady-voice
    to judge (FR-BB-04). An avoid word matches as a whole word or phrase in any case; a word both to use and to
    avoid is also an error, since the guide then contradicts itself."""
    findings = []
    for n, line in enumerate(guide.examples, 1):
        if (words := len(line.split())) > MAX_LINE_WORDS:
            findings.append(_error(PLAIN_WORDS, f"Example {n} has {words} words. Keep each line under 25."))
        for word in guide.avoid:
            if _has_word(line, word):
                findings.append(_error(STEADY_VOICE, f"Example {n} uses '{word}', which the guide says to avoid."))
    avoided = {w.casefold() for w in guide.avoid}
    for word in guide.use:
        if word.casefold() in avoided:
            findings.append(_error(STEADY_VOICE, f"'{word}' is both a word to use and a word to avoid. Keep one."))
    return Check(passed=not any(f.severity == "error" for f in findings), findings=findings, judge=list(JUDGE))


def _has_word(line: str, word: str) -> bool:
    """True when word (or phrase) appears in line on its own, not inside a longer word; any case."""
    phrase = r"\s+".join(re.escape(part) for part in word.split())
    return re.search(rf"(?<!\w){phrase}(?!\w)", line, re.IGNORECASE) is not None


def voice_changes(core: Core, guide: VoiceGuide) -> list[Change]:
    """The change list storing the guide as voice.tone, voice.use, voice.avoid and voice.examples, each list joined
    with VOICE_SEPARATOR: set where the key exists, add where it does not (FR-BB-04, FR-BB-09). An item already
    holding the value is left out; an empty list (use or avoid) removes the item the brand holds, since an item
    cannot be empty, so the guide reads back exactly. // OQ-BB-01 assumption"""
    changes: list[Change] = []
    lists = guide.model_dump()
    for key in VOICE_KEYS:
        path, value = f"voice.{key}", VOICE_SEPARATOR.join(lists[key])
        held = core.voice.get(key)
        if not value:
            if held is not None:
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
