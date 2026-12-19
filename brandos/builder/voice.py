"""The voice step (FR-BB-04). Lane B."""
from ..models import Change, Core
from .contracts import Check, VoiceGuide


def check_voice(guide: VoiceGuide) -> Check:
    """No example line contains an avoid word; every line is under 25 words; returns plain-words and steady-voice
    to judge (FR-BB-04)."""
    raise NotImplementedError("lane B: FR-BB-04")


def voice_changes(core: Core, guide: VoiceGuide) -> list[Change]:
    """The change list storing the guide as voice.tone, voice.use, voice.avoid and voice.examples, each list joined
    with VOICE_SEPARATOR: set where the key exists, add where it does not (FR-BB-04, FR-BB-09). // OQ-BB-01 assumption"""
    raise NotImplementedError("lane B: FR-BB-04")


def voice_guide(core: Core) -> VoiceGuide | None:
    """The guide read back from the four voice items, or None when the brand does not hold all of them (FR-BB-04)."""
    raise NotImplementedError("lane B: FR-BB-04")
