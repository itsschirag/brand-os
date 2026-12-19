"""The builder's contract: what builder functions take and return, shared by every lane and every connector
(ADR-011). Integrator-owned and frozen; a lane that needs a change files a CR.

These shapes are results and inputs, never files: persisted shapes live in brandos.models (ADR-002).
"""
from typing import Annotated, Literal

from pydantic import Field, model_validator

from ..models import Finding, Hex, Line, Pair, Slug, Step, Strict, Text

StepStatus = Literal["not_started", "proposed", "approved"]

# Which core paths each step fills (FR-BB-01). An entry ending in "." is a section prefix. logo, patterns and book
# have none: a person writes their files (logo/, patterns.yaml) and the book is an output, so their status comes
# from those files, not from proposals.
STEP_PATHS: dict[str, tuple[str, ...]] = {
    "strategy": ("strategy.",),
    "rivals": ("competitors",),
    "name": ("name",),
    "voice": ("voice.",),
    "colors": ("colors.", "pairs"),
    "type": ("type.",),
    "art": ("art.",),
    "logo": (),
    "patterns": (),
    "book": (),
}

# The voice guide is stored as four voice items (FR-BB-04); list entries are joined with VOICE_SEPARATOR.
VOICE_KEYS = ("tone", "use", "avoid", "examples")
VOICE_SEPARATOR = " | "  # // OQ-BB-01 assumption

# Work only a person can do, returned with every name check and every type suggestion (BR-BB-03).
PERSON_NAME_CHECK = "Trademark, domain and language checks need a person."
PERSON_FONT_CHECK = "A person must confirm each font's licence at its source before use."


# --- steps (FR-BB-01) --------------------------------------------------------------------------------------

class StepState(Strict):
    step: Step
    status: StepStatus
    proposals: list[Slug] = []  # open proposals touching this step's paths
    note: Line | None = None


class Steps(Strict):
    """Every step in STEP_ORDER with its status, and the first step not yet approved (None when all are)."""
    steps: list[StepState]
    next: Step | None


# --- checks (FR-BB-02, FR-BB-04, FR-BB-07) -----------------------------------------------------------------

class Check(Strict):
    """A builder check. passed is False when any finding is an error. judge lists the ai and human rule ids someone
    must still judge; person lists work only a person can do."""
    passed: bool
    findings: list[Finding] = []
    judge: list[Slug] = []
    person: list[Line] = []


class StrategyDraft(Strict):
    """A draft strategy to check before it is proposed (FR-BB-02)."""
    audience: Text
    positioning: Text
    promise: Text
    proof: Text | None = None  # what makes the promise provable


class NameCheck(Strict):
    name: Line
    passed: bool
    findings: list[Finding] = []
    person: list[Line] = Field(min_length=1)  # always holds PERSON_NAME_CHECK (BR-BB-03)


class NameReport(Strict):
    names: list[NameCheck]


# Bounds that make every valid guide fit the four voice items (a SetValue value is Text, at most 4000 characters).
VOICE_WORD = Annotated[Line, Field(max_length=60)]       # a tone word, or a word to use or avoid
VOICE_EXAMPLE = Annotated[Line, Field(max_length=300)]   # one example line
VOICE_MAX_WORDS = 20                                     # most entries in tone, use and avoid
VOICE_MAX_TEXT = 4000                                    # most characters in one stored item (models.Text)


class VoiceGuide(Strict):
    """A voice guide (FR-BB-04). No entry may hold '|', so the stored items split back exactly; each list, joined
    with VOICE_SEPARATOR, fits one item (CR-7 Amendment 1)."""
    tone: list[VOICE_WORD] = Field(min_length=1, max_length=VOICE_MAX_WORDS)
    use: list[VOICE_WORD] = Field(default=[], max_length=VOICE_MAX_WORDS)
    avoid: list[VOICE_WORD] = Field(default=[], max_length=VOICE_MAX_WORDS)
    examples: list[VOICE_EXAMPLE] = Field(min_length=3, max_length=10)

    @model_validator(mode="after")
    def _splittable(self):
        if any("|" in entry for key in VOICE_KEYS for entry in getattr(self, key)):
            raise ValueError("voice entries cannot contain '|'")
        for key in VOICE_KEYS:
            if len(VOICE_SEPARATOR.join(getattr(self, key))) > VOICE_MAX_TEXT:
                raise ValueError(f"{key} joined is longer than {VOICE_MAX_TEXT} characters")
        return self


# --- colours (FR-BB-05) ------------------------------------------------------------------------------------

class PaletteAnswers(Strict):
    """Answers to builder/colors.yaml. Every field except seed is a question id there (golden test)."""
    feel: list[Slug] = []        # personality words, as in the art dialogue
    hues: list[Slug] = []        # hue families to prefer, such as green or blue
    avoid_hues: list[Slug] = []  # hue families to stay away from
    keep_lead: Hex | None = None  # keep this lead colour and build around it
    seed: int = 0                # the same inputs and seed give the same palettes


class PaletteColor(Strict):
    key: Slug
    value: Hex
    role: Literal["lead", "support", "neutral", "functional"]
    why: Line  # why it was placed


class PaletteCheck(Strict):
    """One check a returned palette passed, with its numbers, such as contrast of ink on paper 12.1 >= 4.5."""
    rule: Slug
    subject: Line
    value: float
    limit: float


class Palette(Strict):
    """A palette in the sample's shape (lead, support, two neutrals, functional alert; // OQ-BB-02 assumption)."""
    id: Slug
    colors: list[PaletteColor] = Field(min_length=1)
    pairs: list[Pair] = Field(min_length=1)
    checks: list[PaletteCheck]


class Palettes(Strict):
    """Only palettes that pass every check (BR-BB-02). blocked names the constraint that stopped the rest."""
    palettes: list[Palette]
    blocked: list[Line] = []


# --- type (FR-BB-06) ---------------------------------------------------------------------------------------

class TypeAnswers(Strict):
    """Answers to builder/type.yaml. Every field is a question id there (golden test)."""
    feel: list[Slug] = []
    scripts: list[Slug] = ["latin"]
    avoid: list[Slug] = []  # font categories to leave out


class FontNote(Strict):
    family: Line
    license: Line          # the SPDX id
    license_source: Line   # where it was read
    checked: Line          # when


class TypePair(Strict):
    display: Line
    body: Line
    why: list[Line] = Field(min_length=1)
    licenses: list[FontNote] = Field(min_length=1)


class TypeSuggestions(Strict):
    pairs: list[TypePair]
    person: list[Line] = Field(min_length=1)  # always holds PERSON_FONT_CHECK (BR-BB-03)
